"""Slide designs on photographs: one or more reference images (screenshots of a cover, a section
slide, a content slide...) with logos, panels and text over a photo or texture.

What it finds:
  * screenshot borders (dark viewer frames) -> trimmed; every image is normalised to 1920x1080
  * brand chrome: logos / logo text in the top and bottom bands, cut out WITH transparency from the
    image where the background behind them is smoothest, then located in every other image; all
    slides use one position per logo (uniform), measured to the pixel
  * panels: large flat rounded cards (colour, corner radius, drop shadow)
  * text: lines grouped into slots (kicker / title / subtitle / meta) with box, alignment, colour,
    estimated size and line spacing
  * plates: each image with its text and logos painted out, used as that variant's background

Output folder:
  frame.json            default (content slides) + one variant per image
  ref_<name>.png        normalised references (use these for frame-test / compare)
  plate_<name>.png      backgrounds
  logos/logoN.png       transparent logos (also usable on their own)
  annotated_<name>.png  what was found
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .analyze import dominant, label, hexc, _cd, _lum, _mix

NORM_W, NORM_H = 1920, 1080
SLIDE_W, SLIDE_H = 13.333, 7.5


def pct(v, total):
    return round(100.0 * float(v) / total, 3)


# --------------------------------------------------------------------------- loading
def trim(A):
    """Remove dark, uniform screenshot borders (PDF viewer / window frames) and their anti-aliased edge."""
    F = A.astype(np.float32)
    lum = F.mean(-1)

    def run(lum_lines, col_lines):
        k, n = 0, len(lum_lines)
        while k < n * 0.03 and lum_lines[k].mean() < 75 and lum_lines[k].std() < 20:
            k += 1
        if k:
            for _ in range(2):        # the anti-aliased line between frame and slide
                if k + 2 < n and np.abs(col_lines[k] - col_lines[k + 2]).max(-1).mean() > 10:
                    k += 1
        return k
    t, b = run(lum, F), run(lum[::-1], F[::-1])
    l, r = run(lum.T, F.transpose(1, 0, 2)), run(lum.T[::-1], F.transpose(1, 0, 2)[::-1])
    H, W = lum.shape
    return A[t:H - b, l:W - r], (int(l), int(t), int(r), int(b))


def load(path):
    im = Image.open(path).convert("RGB")
    A, cut = trim(np.asarray(im))
    h, w = A.shape[:2]
    aspect = w / h
    if abs(aspect - 16 / 9) / (16 / 9) < 0.015:
        size = (NORM_W, NORM_H)
    elif abs(aspect - 4 / 3) / (4 / 3) < 0.015:
        size = (1440, 1080)
    else:
        size = (NORM_W, int(round(NORM_W / aspect)))
    return np.asarray(Image.fromarray(A).resize(size, Image.LANCZOS)), cut, (w, h)


def blur(A, r):
    return np.asarray(Image.fromarray(A).filter(ImageFilter.GaussianBlur(r))).astype(np.float32)


def median_bg(A, k=4, size=11):
    """Background estimate that ignores thin things (text strokes): median filter on a smaller copy."""
    h, w = A.shape[:2]
    small = Image.fromarray(A).resize((max(1, w // k), max(1, h // k)), Image.BILINEAR)
    med = small.filter(ImageFilter.MedianFilter(size))
    return np.asarray(med.resize((w, h), Image.BILINEAR)).astype(np.float32)


def ring_model(A, box, pad=16, inner=3, exclude=None):
    """Smooth (quadratic) model of the background around a box, fitted on a ring outside it.
    exclude: full-size bool mask of pixels that must not be used (other logos / text)."""
    H, W = A.shape[:2]
    x0, y0, x1, y1 = box
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    sub = A[Y0:Y1, X0:X1].astype(np.float64)
    yy, xx = np.mgrid[Y0:Y1, X0:X1]
    ring = np.ones(sub.shape[:2], bool)
    ring[max(0, y0 - inner - Y0):max(0, y1 + inner - Y0), max(0, x0 - inner - X0):max(0, x1 + inner - X0)] = False
    if exclude is not None:
        ring &= ~exclude[Y0:Y1, X0:X1]
    if ring.sum() < 30:
        return (X0, Y0, X1, Y1), sub, np.repeat(sub.mean((0, 1))[None, None], 1, 0) + 0 * sub, 99.0
    u = (xx - X0) / max(1, X1 - X0)
    v = (yy - Y0) / max(1, Y1 - Y0)
    F = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], -1)
    keep = ring.copy()
    c = None
    for _ in range(4):
        c = np.linalg.lstsq(F[keep], sub[keep], rcond=None)[0]
        res = np.abs(sub - F @ c).max(-1)
        thr = max(6.0, float(np.percentile(res[ring], 80)) * 1.5)
        keep = ring & (res <= thr)
        if keep.sum() < 30:
            keep = ring
            break
    model = F @ c
    return (X0, Y0, X1, Y1), sub, model, float(np.std((sub - model)[keep]))


def group_boxes(boxes, gap_x, gap_y):
    g = [list(b) for b in boxes]
    changed = True
    while changed:
        changed = False
        out = []
        for b in g:
            for o in out:
                if b[0] <= o[2] + gap_x and o[0] <= b[2] + gap_x and b[1] <= o[3] + gap_y and o[1] <= b[3] + gap_y:
                    o[:] = [min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])]
                    changed = True
                    break
            else:
                out.append(b)
        g = out
    return g


def inpaint(P, mask, box, exclude=None):
    """Fill mask pixels inside box: smooth model if the surroundings are smooth, else diffusion."""
    H, W = P.shape[:2]
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if x1 <= x0 or y1 <= y0:
        return
    (X0, Y0, X1, Y1), sub, model, std = ring_model(P, (x0, y0, x1, y1), pad=10, inner=1,
                                                   exclude=exclude if exclude is not None else mask)
    m = mask[Y0:Y1, X0:X1]
    if std < 4.0:
        sub[m] = model[m]
    else:
        known = ~m
        if known.sum() == 0:
            return
        sub[m] = sub[known].mean(0)
        for _ in range(400):
            up = np.roll(sub, 1, 0)
            dn = np.roll(sub, -1, 0)
            lf = np.roll(sub, 1, 1)
            rt = np.roll(sub, -1, 1)
            avg = (up + dn + lf + rt) / 4
            sub[m] = avg[m]
    P[Y0:Y1, X0:X1] = sub


# --------------------------------------------------------------------------- chrome (logos)
def find_chrome(A):
    """Logo groups in the top / bottom bands. Things that continue into the slide are not logos."""
    H, W = A.shape[:2]
    d = np.abs(A.astype(np.float32) - blur(A, 20)).max(-1)
    found = []
    for y_from, y_to in ((0, int(H * 0.2)), (int(H * 0.86), H)):
        m = d[y_from:y_to] > 35
        s = 2
        boxes = [(xs.min() * s, ys.min() * s + y_from, xs.max() * s + s, ys.max() * s + s + y_from)
                 for ys, xs in label(m[::s, ::s]) if len(ys) >= 3]
        for b in group_boxes(boxes, W * 0.008, H * 0.012):
            inner_edge_touch = (b[3] >= y_to - 3) if y_from == 0 else (b[1] <= y_from + 3)
            if inner_edge_touch or (b[2] - b[0]) > W * 0.45 or (b[2] - b[0]) * (b[3] - b[1]) < W * H * 0.0004:
                continue
            found.append(b)
    return found


def smoothness(A, box):
    _, _, _, std = ring_model(A, box)
    return std


def matte(A, box):
    """Cut a logo with transparency, using a smooth model of the background around it."""
    (X0, Y0, X1, Y1), sub, model, std = ring_model(A, box)
    d = np.abs(sub - model).max(-1)
    if std < 6:
        a = np.clip((d - 8) / 32.0, 0, 1)
    else:                                  # busy background: hard mask of what differs clearly
        a = (d > 40).astype(np.float64)
    ys, xs = np.nonzero(a > 0.35)
    if len(ys) == 0:
        return None
    F = np.clip(model + (sub - model) / np.maximum(a, 1e-3)[..., None], 0, 255)
    x0, y0 = max(0, xs.min() - 2), max(0, ys.min() - 2)
    x1, y1 = min(sub.shape[1], xs.max() + 3), min(sub.shape[0], ys.max() + 3)
    rgba = np.dstack([F, a * 255]).astype(np.uint8)[y0:y1, x0:x1]
    return (X0 + x0, Y0 + y0, X0 + x1, Y0 + y1), rgba, std


def split_logos(box, rgba, W):
    """A logo group (several logos side by side) -> one item per logo."""
    a = rgba[..., 3] > 90
    s = 2
    comps = [(xs.min() * s, ys.min() * s, xs.max() * s + s, ys.max() * s + s) for ys, xs in label(a[::s, ::s])
             if len(ys) >= 2]
    items = []
    for g in group_boxes(comps, W * 0.0035, W * 0.003):
        x0, y0, x1, y1 = max(0, g[0] - 2), max(0, g[1] - 2), min(rgba.shape[1], g[2] + 2), min(rgba.shape[0], g[3] + 2)
        if (x1 - x0) * (y1 - y0) < 150:
            continue
        items.append(((box[0] + x0, box[1] + y0, box[0] + x1, box[1] + y1), rgba[y0:y1, x0:x1].copy()))
    return items or [(box, rgba)]


def locate(A, rgba, x0, y0, search=30, scales=(0.96, 0.97, 0.98, 0.99, 1.0, 1.01, 1.02, 1.03, 1.04, 1.05)):
    """Best position (and scale) of a logo near (x0, y0): compares its opaque pixels.
    Returns dx, dy, mean residual, scale."""
    H, W = A.shape[:2]
    Af = A.astype(np.float32)
    best = (999.0, 0, 0, 1.0)
    for sc in scales:
        if sc == 1.0:
            R = rgba
        else:
            h0, w0 = rgba.shape[:2]
            R = np.asarray(Image.fromarray(rgba).resize((max(1, round(w0 * sc)), max(1, round(h0 * sc))), Image.LANCZOS))
        a = R[..., 3] > 230
        if a.sum() < 20:
            continue
        F = R[..., :3].astype(np.float32)[a]
        h, w = R.shape[:2]

        def cost(dx, dy, step=1):
            X, Y = x0 + dx, y0 + dy
            if X < 0 or Y < 0 or X + w > W or Y + h > H:
                return 999.0
            if step == 1:
                return float(np.abs(Af[Y:Y + h, X:X + w][a] - F).mean())
            aa = a[::step, ::step]
            return float(np.abs(Af[Y:Y + h:step, X:X + w:step][aa] - R[::step, ::step, :3][aa]).mean())
        b = (cost(0, 0, 2), 0, 0)
        for dy in range(-search, search + 1, 2):
            for dx in range(-search, search + 1, 2):
                c = cost(dx, dy, 2)
                if c < b[0]:
                    b = (c, dx, dy)
        _, bx, by = b
        b = (cost(bx, by), bx, by)
        for dy in range(by - 2, by + 3):
            for dx in range(bx - 2, bx + 3):
                c = cost(dx, dy)
                if c < b[0]:
                    b = (c, dx, dy)
        if b[0] < best[0]:
            far = [cost(b[1] + ox, b[2] + oy) for ox, oy in ((14, 0), (-14, 0), (0, 10), (0, -10))]
            far = [f for f in far if f < 999]
            best = (b[0], b[1], b[2], sc, b[0] / max(1e-3, float(np.mean(far))) if far else 1.0)
    if len(best) == 4:
        best = best + (1.0,)
    locate.distinct = best[4]          # best / cost a little off: small = a sharp, real match
    return best[1], best[2], best[0], best[3]


# --------------------------------------------------------------------------- panels
def find_panels(A, exclude=()):
    H, W = A.shape[:2]
    s = 3
    S = A[::s, ::s].astype(np.int16)
    flat = (np.abs(S[1:-1, 1:-1] - S[2:, 1:-1]).max(-1) < 5) & (np.abs(S[1:-1, 1:-1] - S[1:-1, 2:]).max(-1) < 5)
    px = S[1:-1, 1:-1][flat]
    panels = []
    if len(px) == 0:
        return panels
    q = (px >> 3).astype(np.int32)
    keys = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    vals, counts = np.unique(keys, return_counts=True)
    for k in vals[np.argsort(-counts)][:6]:
        if counts[vals == k][0] < S.shape[0] * S.shape[1] * 0.02:
            break
        color = np.median(px[keys == k], 0)
        m = np.abs(S - color).max(-1) <= 10
        for ys, xs in label(m):
            if len(ys) < S.shape[0] * S.shape[1] * 0.025:
                continue
            x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
            touches = (x0 <= 1) + (y0 <= 1) + (x1 >= S.shape[1] - 1) + (y1 >= S.shape[0] - 1)
            if touches >= 2:
                continue
            # filled area from per-row extents (text inside makes holes, corners are rounded)
            filled = 0
            for yy in range(y0, y1):
                row = xs[ys == yy]
                if len(row):
                    filled += row.max() - row.min() + 1
            fill = filled / float((x1 - x0) * (y1 - y0))
            if fill < 0.85:
                continue
            box = [int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s)]
            box = _refine_panel(A, box, color)
            if not _has_edges(A, box, color):
                continue
            if any(_overlap(box, e) > 0.5 for e in exclude) or any(_overlap(box, p["box"]) > 0.5 for p in panels):
                continue
            panels.append(_panel_props(A, box, color))
    return panels


def _has_edges(A, box, color):
    """A real panel stands out from what is around it on at least three sides."""
    H, W = A.shape[:2]
    x0, y0, x1, y1 = box
    o = 10
    cy, cx = slice(y0 + (y1 - y0) // 4, y1 - (y1 - y0) // 4), slice(x0 + (x1 - x0) // 4, x1 - (x1 - x0) // 4)
    sides = []
    for region in (A[cy, max(0, x0 - o - 6):max(0, x0 - o)], A[cy, min(W, x1 + o):min(W, x1 + o + 6)],
                   A[max(0, y0 - o - 6):max(0, y0 - o), cx], A[min(H, y1 + o):min(H, y1 + o + 6), cx]):
        if region.size == 0:
            sides.append(False)
            continue
        dd = np.abs(region.reshape(-1, 3).astype(np.int16) - np.asarray(color, dtype=np.int16)).max(-1)
        sides.append(float(np.median(dd)) > 22)
    return sum(sides) >= 3


def _overlap(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    return ix * iy / area


def _refine_panel(A, box, color):
    H, W = A.shape[:2]
    x0, y0, x1, y1 = box
    m = np.abs(A.astype(np.int16) - color).max(-1) <= 12
    cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
    # walk outwards along the middle row / column while the panel colour continues
    def edge(line, start, step, lim):
        i = start
        miss = 0
        last = start
        while 0 <= i < lim:
            if line[i]:
                last, miss = i, 0
            else:
                miss += 1
                if miss > 25:          # text inside the panel: allow gaps
                    break
            i += step
        return last
    # use rows a bit away from text: sample several and take the extreme
    xs0 = [edge(m[r], cx, -1, W) for r in np.linspace(y0 + (y1 - y0) * 0.3, y1 - (y1 - y0) * 0.3, 7).astype(int)]
    xs1 = [edge(m[r], cx, 1, W) for r in np.linspace(y0 + (y1 - y0) * 0.3, y1 - (y1 - y0) * 0.3, 7).astype(int)]
    ys0 = [edge(m[:, c], cy, -1, H) for c in np.linspace(x0 + (x1 - x0) * 0.3, x1 - (x1 - x0) * 0.3, 7).astype(int)]
    ys1 = [edge(m[:, c], cy, 1, H) for c in np.linspace(x0 + (x1 - x0) * 0.3, x1 - (x1 - x0) * 0.3, 7).astype(int)]
    return [int(min(xs0)), int(min(ys0)), int(max(xs1)) + 1, int(max(ys1)) + 1]


def _panel_props(A, box, color):
    x0, y0, x1, y1 = box
    m = np.abs(A.astype(np.int16) - color).max(-1) <= 14
    # corner radius: how far down the left edge the panel colour starts
    col = m[y0:y0 + (y1 - y0) // 2, x0 + 1]
    r_px = int(np.argmax(col)) if col.any() else 0
    row = m[y0 + 1, x0:x0 + (x1 - x0) // 2]
    r2 = int(np.argmax(row)) if row.any() else 0
    r_px = max(r_px, r2)
    # drop shadow: darkening just below the bottom edge compared with further away
    H = A.shape[0]
    xs = slice(x0 + (x1 - x0) // 4, x1 - (x1 - x0) // 4)
    lum = A[:, xs].astype(np.float32).mean(-1).mean(-1)
    shadow = None
    if y1 + 40 < H:
        prof = lum[y1:y1 + 40]
        base = float(np.median(lum[y1 + 25:y1 + 40]))
        dark = base - prof[:20]
        if dark.max() > 6:
            n = int((dark > 3).sum())
            shadow = {"color": "000000", "alpha": int(min(60, 100 * dark.max() / max(base, 1) * 1.6)),
                      "blur_pt": round(n * SLIDE_H * 72 / H * 1.6, 1),
                      "dist_pt": round(n * SLIDE_H * 72 / H * 0.5, 1), "dir": 90}
    return {"box": [int(x0), int(y0), int(x1), int(y1)], "color": hexc(color), "radius_px": r_px, "shadow": shadow}


# --------------------------------------------------------------------------- text
def text_lines(A, region, bg=None, exclude=()):
    """Text lines inside region. bg: flat colour behind the text (panel) or None (photo)."""
    H, W = A.shape[:2]
    x0, y0, x1, y1 = [int(v) for v in region]
    sub = A[y0:y1, x0:x1]
    if bg is not None:
        mask = np.abs(sub.astype(np.int16) - np.array(bg, dtype=np.int16)).max(-1) > 45
    else:
        mask = np.abs(sub.astype(np.float32) - median_bg(sub)).max(-1) > 60
    for e in exclude:
        ex0, ey0, ex1, ey1 = e
        mask[max(0, ey0 - y0):max(0, ey1 - y0), max(0, ex0 - x0):max(0, ex1 - x0)] = False
    # underlines: long, thin horizontal runs. Take them out (they glue letters together), remember them
    unders = []
    thin = max(3, int(H * 0.014))
    longrun = int(W * 0.06)
    rows = np.nonzero(mask.sum(1) > longrun)[0]
    for yy in rows:
        r = mask[yy].astype(np.int8)
        d = np.diff(np.concatenate([[0], r, [0]]))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        for a_, b_ in zip(starts, ends):
            if b_ - a_ < longrun:
                continue
            # thin: the run is not there a few rows above and below
            above = mask[max(0, yy - thin), a_:b_].mean() if yy - thin >= 0 else 0
            below = mask[min(mask.shape[0] - 1, yy + thin), a_:b_].mean()
            if above < 0.6 or below < 0.6:
                unders.append((yy, a_, b_))
    if unders:
        um = np.zeros_like(mask)
        for yy, a_, b_ in unders:
            um[yy, a_:b_] = True
        # rows of one underline belong together; drop only bands that are thin
        band_rows = np.nonzero(um.any(1))[0]
        groups_, cur = [], [band_rows[0]] if len(band_rows) else []
        for yy in band_rows[1:]:
            if yy - cur[-1] <= 1:
                cur.append(yy)
            else:
                groups_.append(cur)
                cur = [yy]
        if cur:
            groups_.append(cur)
        unders = []
        for g in groups_:
            if len(g) <= thin:
                cols = um[g].any(0)
                xs_ = np.nonzero(cols)[0]
                mask[g[0]:g[-1] + 1, xs_.min():xs_.max() + 1] &= ~um[g[0]:g[-1] + 1, xs_.min():xs_.max() + 1]
                mask[g[0]:g[-1] + 1][:, cols] = False
                unders.append((g[0] + y0, g[-1] + y0, xs_.min() + x0, xs_.max() + x0))
    s = 2
    comps = []
    for ys, xs in label(mask[::s, ::s]):
        if len(ys) < 3:
            continue
        b = [int(xs.min() * s + x0), int(ys.min() * s + y0), int(xs.max() * s + s + x0), int(ys.max() * s + s + y0)]
        if (b[3] - b[1]) > H * 0.16 or (b[2] - b[0]) > W * 0.7:
            continue
        px = sub[ys * s, xs * s]
        dom = dominant(px)
        share = float((np.abs(px.astype(np.int16) - dom.astype(np.int16)).max(-1) <= 50).mean())
        comps.append({"box": b, "ink": dom, "share": share, "n": len(ys)})
    lines = _lines_from(comps, W)
    out = []
    for L in lines:
        b = L["box"]
        h, w = b[3] - b[1], b[2] - b[0]
        parts = L["parts"]
        bigp = [p for p in parts if p.get("big")]
        if len(bigp) < 2 or w < 1.5 * h or h < H * 0.012:
            continue
        hs = np.array([p["box"][3] - p["box"][1] for p in bigp], dtype=float)
        if h > H * 0.15:
            continue
        if bg is None:                      # text on a photo: letters of similar height, solid ink, contrast
            if (len(bigp) < 3 and w < 5 * h) or hs.std() / hs.mean() > 0.35:
                continue
            inks_ = np.array([p["ink"] for p in bigp], dtype=float)
            if np.abs(inks_ - np.median(inks_, 0)).max() > 60:
                continue
            (_, _, _, _), ring_sub, ring_model_, ring_std = ring_model(A, b, pad=10, inner=2)
            if ring_std > 14:               # designers put text on calm areas; busy = part of the photo
                continue
            ink0 = np.median(np.array([p["ink"] for p in bigp]), 0)
            if np.abs(ring_model_.reshape(-1, 3).mean(0) - ink0).max() < 70:
                continue
        inks = np.array([p["ink"] for p in bigp if p["share"] > 0.45] or [p["ink"] for p in bigp] or [parts[0]["ink"]])
        ink = np.median(inks, 0)
        if np.mean([p["share"] for p in parts]) < 0.45:
            continue
        # an underline: a wide, thin part at the bottom
        body = [p for p in parts if not ((p["box"][2] - p["box"][0]) > 0.5 * w and (p["box"][3] - p["box"][1]) < 0.2 * h)]
        under = len(body) < len(parts) or any(
            ub[0] >= b[3] - 0.1 * h and ub[0] <= b[3] + 0.5 * h and min(ub[3], b[2]) - max(ub[2], b[0]) > 0.5 * w
            for ub in unders)
        body = [p for p in body if p.get("big")] or body
        if body:
            b = [min(p["box"][0] for p in body), min(p["box"][1] for p in body),
                 max(p["box"][2] for p in body), max(p["box"][3] for p in body)]
        out.append({"box": [int(v) for v in b], "ink": hexc(ink), "underline": under,
                    "h": int(b[3] - b[1])})
    # second pass: lines that are vertically stacked inside one merged box were already separate
    return sorted(out, key=lambda l: l["box"][1])


def _lines_from(comps, W):
    """Union letters that share a text line (pairwise, so boxes never snowball), then attach the
    small marks (dots, hyphens, commas, underlines) to the line they belong to."""
    if not comps:
        return []
    hs = np.array([c["box"][3] - c["box"][1] for c in comps], dtype=float)
    for c in comps:
        h = c["box"][3] - c["box"][1]
        # "big" = a letter: at least half as tall as the letters around it on the same row band
        near = [d for d in comps if min(d["box"][3], c["box"][3]) - max(d["box"][1], c["box"][1]) > 0]
        ref = np.median([d["box"][3] - d["box"][1] for d in near]) if near else h
        c["big"] = h >= 0.55 * ref and not ((c["box"][2] - c["box"][0]) > 6 * h and h < 0.3 * ref)
    big = [c for c in comps if c["big"]]
    parent = list(range(len(big)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, a in enumerate(big):
        ah = a["box"][3] - a["box"][1]
        for j in range(i + 1, len(big)):
            b = big[j]
            bh = b["box"][3] - b["box"][1]
            vov = min(a["box"][3], b["box"][3]) - max(a["box"][1], b["box"][1])
            if vov < 0.5 * min(ah, bh) or max(ah, bh) > 1.9 * min(ah, bh):
                continue
            gap = max(a["box"][0], b["box"][0]) - min(a["box"][2], b["box"][2])
            if gap < max(1.7 * max(ah, bh), W * 0.006):
                parent[find(i)] = find(j)
    groups = {}
    for i, c in enumerate(big):
        groups.setdefault(find(i), []).append(c)
    lines = []
    for g in groups.values():
        lines.append({"box": [min(c["box"][0] for c in g), min(c["box"][1] for c in g),
                              max(c["box"][2] for c in g), max(c["box"][3] for c in g)], "parts": list(g)})
    for c in comps:
        if c["big"]:
            continue
        cb = c["box"]
        best = None
        for L in lines:
            lb = L["box"]
            lh = lb[3] - lb[1]
            if cb[0] >= lb[0] - lh and cb[2] <= lb[2] + lh and cb[1] >= lb[1] - 0.6 * lh and cb[3] <= lb[3] + 0.6 * lh:
                d = abs((cb[1] + cb[3]) / 2 - (lb[1] + lb[3]) / 2)
                if best is None or d < best[0]:
                    best = (d, L)
        if best:
            L = best[1]
            L["parts"].append(c)
            L["box"] = [min(L["box"][0], cb[0]), min(L["box"][1], cb[1]), max(L["box"][2], cb[2]), max(L["box"][3], cb[3])]
    return lines


def blocks_of(lines, container):
    """Consecutive lines with the same size and alignment form one block."""
    cx0, _, cx1, _ = container
    blocks = []
    for L in lines:
        b = L["box"]
        cen = (b[0] + b[2]) / 2
        if blocks:
            B = blocks[-1]
            P = B["lines"][-1]
            pb = P["box"]
            same_h = abs(L["h"] - P["h"]) <= 0.18 * max(L["h"], P["h"])
            close = b[1] - pb[3] < 1.0 * max(L["h"], P["h"])
            same_left = abs(b[0] - pb[0]) < (cx1 - cx0) * 0.015
            same_center = abs(cen - (pb[0] + pb[2]) / 2) < (cx1 - cx0) * 0.015
            if same_h and close and (same_left or same_center) and L["ink"] == P["ink"] or \
                    (same_h and close and (same_left or same_center) and _cd(L["ink"], P["ink"]) < 40):
                B["lines"].append(L)
                continue
        blocks.append({"lines": [L]})
    if len(blocks) > 1:
        cens_all = np.array([(B_["lines"][0]["box"][0] + B_["lines"][0]["box"][2]) / 2 for B_ in blocks])
        lefts_all = np.array([B_["lines"][0]["box"][0] for B_ in blocks])
        group_align = "center" if cens_all.std() < lefts_all.std() else "left"
        group_center = float(np.median(cens_all))
    else:
        group_align, group_center = None, None
    for B in blocks:
        ls = B["lines"]
        B["box"] = [min(l["box"][0] for l in ls), min(l["box"][1] for l in ls),
                    max(l["box"][2] for l in ls), max(l["box"][3] for l in ls)]
        B["h"] = int(np.median([l["h"] for l in ls]))
        B["pitch"] = float(np.median(np.diff([l["box"][1] for l in ls]))) if len(ls) > 1 else None
        lefts = [l["box"][0] for l in ls]
        cens = [(l["box"][0] + l["box"][2]) / 2 for l in ls]
        mid = (cx0 + cx1) / 2
        centered = (len(ls) > 1 and np.ptp(cens) < (cx1 - cx0) * 0.02 and np.ptp(lefts) > (cx1 - cx0) * 0.02) or \
            abs(np.mean(cens) - mid) < (cx1 - cx0) * 0.03
        B["align"] = group_align or ("center" if centered else "left")
        B["center"] = group_center if group_align == "center" else float(np.mean(cens))
        B["ink"] = ls[0]["ink"]
        B["underline"] = any(l["underline"] for l in ls)
    return blocks


def slot(B, container, H, W, right_limit=None):
    cx0, cy0, cx1, cy1 = container
    x0, y0, x1, y1 = B["box"]
    h = B["h"]
    n = len(B["lines"])
    size_px = h / 0.72                              # cap height of capitals ~ 0.72 em
    size_pt = size_px / H * SLIDE_H * 72
    pitch = B["pitch"] or size_px * 1.2
    if B["align"] == "center":
        cen = B.get("center") or (x0 + x1) / 2
        half = min(cen - cx0, cx1 - cen) - W * 0.01
        bx0, bx1 = cen - half, cen + half
    else:
        bx0 = x0 - W * 0.004
        lim = right_limit or cx1
        bx1 = max(x1 + (x1 - x0) * 0.08, min(lim, x0 + (x1 - x0) * 1.3))
    top = y0 - 0.26 * size_px - H * 0.004
    bh = (n - 1) * pitch + size_px * 1.25 + H * 0.01
    st = {"x": pct(bx0, W), "y": pct(top, H), "w": pct(bx1 - bx0, W), "h": pct(bh, H),
          "size_pt": round(size_pt, 1), "color": B["ink"], "bold": True, "align": B["align"], "anchor": "top",
          "lines": n, "line_pitch_pt": round(pitch / H * SLIDE_H * 72, 2) if n > 1 else None,
          "sample_text_box": [pct(x0, W), pct(y0, H), pct(x1 - x0, W), pct(y1 - y0, H)]}
    flags = [l["underline"] for l in B["lines"]]
    if all(flags):
        st["underline"] = True
    elif flags and flags[-1]:
        st["underline"] = "last"
    return st


# --------------------------------------------------------------------------- the set
class Ref:
    def __init__(self, path, name):
        self.path, self.name = Path(path), name
        self.A, self.cut, self.orig = load(path)
        self.H, self.W = self.A.shape[:2]


def _contrast(a, b):
    def rl(h):
        out = []
        for v in _rgb(h):
            v = v / 255
            out.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
        return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]
    la, lb = rl(a), rl(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _readable(c, bg, ratio=3.0):
    dark_bg = _lum(bg) < 0.5
    for _ in range(20):
        if _contrast(c, bg) >= ratio:
            break
        c = _mix(c, "FFFFFF" if dark_bg else "000000", 0.12)
    return c


def palette(refs, panels, title_ink):
    pix = []
    for r in refs:
        a = r.A[::6, ::6].reshape(-1, 3).astype(np.float32)
        mx, mn = a.max(1), a.min(1)
        sat = (mx - mn) / np.maximum(mx, 1)
        pix.append(a[(sat > 0.45) & (mx > 60)])
    pix = np.concatenate(pix) if pix else np.zeros((0, 3))
    cols = []
    if len(pix):
        q = (pix.astype(np.int32) >> 4)
        keys = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
        vals, counts = np.unique(keys, return_counts=True)
        for k in vals[np.argsort(-counts)]:
            c = hexc(np.median(pix[keys == k], 0))
            if all(_cd(c, o) > 60 for o in cols):
                cols.append(c)
            if len(cols) >= 3:
                break
    bg = panels[0]["color"] if panels else "FFFFFF"
    text = title_ink if title_ink and _cd(title_ink, bg) > 90 else ("111111" if _lum(bg) > 0.5 else "F5F5F5")
    primary = cols[0] if cols else "1F4E79"
    if _lum(primary) > 0.75:
        primary = _mix(primary, "000000", 0.35)
    accent = cols[1] if len(cols) > 1 else primary
    accent2 = cols[2] if len(cols) > 2 else accent
    # colours used for numbers, bars and headers must read on the slide background (contrast >= 3:1)
    primary, accent, accent2 = (_readable(c, bg) for c in (primary, accent, accent2))
    return {"bg": bg, "text": text, "primary": primary, "accent": accent, "accent2": accent2,
            "muted": _mix(text, bg, 0.4), "surface": _mix(primary, bg, 0.9),
            "hero_bg": primary, "hero_text": "FFFFFF" if _lum(primary) < 0.45 else "111111"}


def analyze_set(images, out, names=None):
    out = Path(out)
    (out / "logos").mkdir(parents=True, exist_ok=True)
    names = list(names or [])
    default_names = ["hero", "section"] + [f"v{i}" for i in range(3, 20)]
    refs = []
    for i, p in enumerate(images):
        nm = names[i] if i < len(names) else (default_names[i] if len(images) > 1 else "hero")
        refs.append(Ref(p, nm))
    W, H = refs[0].W, refs[0].H
    for r in refs:
        if (r.W, r.H) != (W, H):
            raise SystemExit(f"ERROR {r.path.name} has a different shape ({r.W}x{r.H}) from {refs[0].path.name}")
        Image.fromarray(r.A).save(out / f"ref_{r.name}.png")
        print(f"{r.path.name}: trimmed screenshot border l{r.cut[0]} t{r.cut[1]} r{r.cut[2]} b{r.cut[3]} px "
              f"-> {r.orig[0]}x{r.orig[1]} -> normalised {W}x{H}  (variant '{r.name}')")

    # ---- logos: detect in every image, cut from the one with the smoothest background behind them
    cands = []
    for r in refs:
        for b in find_chrome(r.A):
            cands.append((smoothness(r.A, b), r, b))
    logos = []
    for std, r, b in sorted(cands, key=lambda c: c[0]):
        if any(_overlap(b, L["src_box"]) > 0.3 or _overlap(L["src_box"], b) > 0.3 for L in logos):
            continue
        m = matte(r.A, b)
        if not m:
            continue
        box, rgba, std = m
        for sbox, srgba in split_logos(box, rgba, W):
            logos.append({"src_box": list(sbox), "rgba": srgba, "from": r.name, "std": std, "group": list(box)})
    for n, L in enumerate(sorted(logos, key=lambda L: (L["src_box"][1] > H / 2, L["src_box"][0])), 1):
        L["id"] = f"logo{n}"
        Image.fromarray(L["rgba"]).save(out / "logos" / f"{L['id']}.png")
        x0, y0 = L["src_box"][:2]
        L["pos"] = {}
        for r in refs:
            dx, dy, res, sc = locate(r.A, L["rgba"], x0, y0)
            if res < 30 and locate.distinct < 0.6:
                L["pos"][r.name] = (x0 + dx, y0 + dy, res, sc)
        keep = (len(L["pos"]) >= 2 and L["std"] < 6.5) if len(refs) > 1 else (L["std"] < 4 or L["src_box"][0] < W * 0.25
                                                           or L["src_box"][2] > W * 0.75)
        L["keep"] = keep
        if not keep:
            continue
        xs = sorted(p[0] for p in L["pos"].values())
        ys = sorted(p[1] for p in L["pos"].values())
        # one position for every slide: where it is in the image it was cut from (full size, cleanest)
        L["x"], L["y"] = L["pos"][L["from"]][:2] if L["from"] in L["pos"] else (xs[len(xs) // 2], ys[len(ys) // 2])
    dropped = [L for L in logos if not L.get("keep")]
    logos = [L for L in logos if L.get("keep")]
    for n, L in enumerate(logos, 1):          # renumber the kept ones
        old = out / "logos" / f"{L['id']}.png"
        L["id"] = f"logo{n}"
        Image.fromarray(L["rgba"]).save(out / "logos" / f"{L['id']}.png")
    for f in (out / "logos").glob("logo*.png"):
        if f.stem not in {L["id"] for L in logos}:
            f.unlink()
    if dropped:
        print(f"ignored {len(dropped)} band region(s) that appear in only one image (part of that photo, not a logo)")
    for L in logos:
        h, w = L["rgba"].shape[:2]
        offs = ", ".join(f"{k}: {p[0] - L['x']:+d},{p[1] - L['y']:+d}px"
                         + (f" at {p[3]:.0%} size" if p[3] != 1.0 else "") for k, p in L["pos"].items())
        print(f"{L['id']}: {w}x{h}px at x{pct(L['x'], W)}% y{pct(L['y'], H)}%  (cut from '{L['from']}', background "
              f"smoothness {L['std']:.1f}); offset in each image: {offs}")
    chrome_bottom = max([L["y"] + L["rgba"].shape[0] for L in logos if L["y"] < H / 2] or [0])
    chrome_top_of_bottom = min([L["y"] for L in logos if L["y"] > H / 2] or [H])

    logo_elements = [{"type": "image", "id": L["id"], "role": "logo", "src": f"logos/{L['id']}.png",
                      "x": pct(L["x"], W), "y": pct(L["y"], H), "w": pct(L["rgba"].shape[1], W),
                      "h": pct(L["rgba"].shape[0], H)} for L in logos]

    # ---- per image: panels, text slots, plate
    variants = {}
    all_panels = []
    for r in refs:
        logo_boxes = []
        for L in logos:
            if r.name in L["pos"]:
                px, py, _, sc = L["pos"][r.name]
                logo_boxes.append([px, py, px + round(L["rgba"].shape[1] * sc), py + round(L["rgba"].shape[0] * sc)])
        panels = find_panels(r.A, exclude=logo_boxes)
        lines = []
        for p in panels:
            x0, y0, x1, y1 = p["box"]
            ins = max(p["radius_px"] // 2, 6)
            for l in text_lines(r.A, (x0 + ins, y0 + ins, x1 - ins, y1 - ins), bg=_rgb(p["color"])):
                l["panel"] = p
                lines.append(l)
        free_ex = logo_boxes + [[p["box"][0] - int(W * 0.03), p["box"][1] - int(H * 0.05), p["box"][2] + int(W * 0.03),
                                 p["box"][3] + int(H * 0.06)] for p in panels]
        for l in text_lines(r.A, (0, chrome_bottom, W, chrome_top_of_bottom), bg=None, exclude=free_ex):
            l["panel"] = None
            lines.append(l)
        lines.sort(key=lambda l: l["box"][1])
        # one container per panel / the free area
        slots = {}
        groups = {}
        for l in lines:
            groups.setdefault(id(l["panel"]) if l["panel"] else 0, []).append(l)
        best = None
        for key, ls in groups.items():
            p = ls[0]["panel"]
            cont = p["box"] if p else (0, chrome_bottom, W, chrome_top_of_bottom)
            bl = blocks_of(ls, cont)
            if not bl:
                continue
            ti = max(range(len(bl)), key=lambda i: bl[i]["h"])
            if best is None or bl[ti]["h"] > best[0]:
                best = (bl[ti]["h"], bl, ti, cont, p)
        if best:
            _, bl, ti, cont, p = best
            # text on the photo must not run into the picture on the right: stop at the first busy column
            right_limit = None
            if not p:
                right_limit = _clear_until(r.A, bl[ti]["box"])
            slots["title"] = slot(bl[ti], cont, H, W, right_limit)
            above = bl[:ti]
            below = bl[ti + 1:]
            if above:
                slots["kicker"] = slot(above[-1], cont, H, W, right_limit)
            for name, B in zip(("subtitle", "meta"), below):
                slots[name] = slot(B, cont, H, W, right_limit)
        # plate: text and logos painted out
        P = r.A.astype(np.float64).copy()
        # 1. logos (one mask for all, so no logo is used as "background" for another)
        lm = np.zeros((H, W), bool)
        lboxes = []
        for L in logos:
            if r.name not in L["pos"]:
                continue
            px, py, _, sc = L["pos"][r.name]
            R = L["rgba"] if sc == 1.0 else np.asarray(Image.fromarray(L["rgba"]).resize(
                (round(L["rgba"].shape[1] * sc), round(L["rgba"].shape[0] * sc)), Image.LANCZOS))
            h, w = R.shape[:2]
            if r.name == L["from"]:
                # the exact cut-out: only its own pixels need painting out
                a = np.asarray(Image.fromarray(((R[..., 3] > 8) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) > 0
                hh, ww = max(0, min(h, H - py)), max(0, min(w, W - px))
                lm[py:py + hh, px:px + ww] |= a[:hh, :ww]
            else:
                # the same logo drawn a little differently in this image: paint out its whole box
                lm[max(0, py - 5):min(H, py + h + 5), max(0, px - 5):min(W, px + w + 5)] = True
            lboxes.append([px - 5, py - 5, px + w + 5, py + h + 5])
        text_m = np.zeros((H, W), bool)
        for l in lines:
            if l["panel"]:
                continue
            x0, y0, x1, y1 = l["box"]
            pad = max(4, l["h"] // 6)
            bx = (max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad + (l["h"] // 3 if l["underline"] else 0))
            sub = r.A[bx[1]:bx[3], bx[0]:bx[2]]
            mm = np.abs(sub.astype(np.float32) - np.array(_rgb(l["ink"]))).max(-1) < 110
            mm = np.asarray(Image.fromarray((mm * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
            text_m[bx[1]:bx[3], bx[0]:bx[2]] |= mm
            l["_bx"] = bx
        busy = lm | text_m
        for b in group_boxes(lboxes, 12, 12):
            inpaint(P, lm, (b[0] - 4, b[1] - 4, b[2] + 4, b[3] + 4), exclude=busy)
        # 2. free text on the photo
        for l in lines:
            if not l["panel"]:
                inpaint(P, text_m, l["_bx"], exclude=busy)
        # 3. panels: everything drawn on a flat panel is content -> panel colour (smooth model of the panel)
        for p in panels:
            x0, y0, x1, y1 = p["box"]
            ins = max(p["radius_px"] // 2, 8)
            ix0, iy0, ix1, iy1 = x0 + ins, y0 + ins, x1 - ins, y1 - ins
            sub = P[iy0:iy1, ix0:ix1]
            col = np.array(_rgb(p["color"]), dtype=np.float64)
            on = np.abs(sub - col).max(-1) <= 6
            yy, xx = np.mgrid[0:sub.shape[0], 0:sub.shape[1]]
            u, v = xx / max(1, sub.shape[1]), yy / max(1, sub.shape[0])
            Fm = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], -1)
            c = np.linalg.lstsq(Fm[on], sub[on], rcond=None)[0] if on.sum() > 50 else None
            model = Fm @ c if c is not None else np.broadcast_to(col, sub.shape)
            off = np.asarray(Image.fromarray(((~on) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
            sub[off] = model[off]
            P[iy0:iy1, ix0:ix1] = sub
        plate = P.clip(0, 255).astype(np.uint8)
        Image.fromarray(plate).save(out / f"plate_{r.name}.png")
        els = []
        for k, p in enumerate(panels, 1):
            all_panels.append((r, p))
        els += [dict(e) for e in logo_elements]
        variants[r.name] = {"reference": f"ref_{r.name}.png", "background": {"image": f"plate_{r.name}.png"},
                            "elements": els, "slots": slots, "panels": [_panel_el(p, W, H, f"panel{k}")
                                                                        for k, p in enumerate(panels, 1)]}
        if "title" in slots:
            variants[r.name]["title"] = {k: v for k, v in slots["title"].items()}
        _annotate(r, logos, panels, lines, slots, out / f"annotated_{r.name}.png")
        print(f"'{r.name}': {len(panels)} panel(s), {len(lines)} text line(s); slots: "
              + ", ".join(f"{k} ({v['lines']} line{'s' if v['lines'] > 1 else ''}, ~{v['size_pt']}pt, {v['align']}, "
                          f"#{v['color']}{', underlined' if v.get('underline') else ''})" for k, v in slots.items()))

    # ---- default (content slides): no content example given -> grow the design's panel into a card
    title_ink = next((v["slots"]["title"]["color"] for v in variants.values() if "title" in v["slots"]), None)
    pal = palette(refs, [p for _, p in all_panels], title_ink)
    default = _derive_default(refs, variants, all_panels, logo_elements, chrome_bottom, chrome_top_of_bottom, W, H)
    frame = {"reference": default.pop("reference", None) or f"ref_{refs[0].name}.png",
             "size": {"width_in": SLIDE_W, "height_in": round(SLIDE_W * H / W, 3)},
             "colors": pal, "fonts": {}, **default,
             "variants": {k: v for k, v in variants.items()},
             "logos": [{"id": L["id"], "src": f"logos/{L['id']}.png", "x": pct(L["x"], W), "y": pct(L["y"], H),
                        "w": pct(L["rgba"].shape[1], W), "h": pct(L["rgba"].shape[0], H),
                        "found_in": {k: [pct(p[0], W), pct(p[1], H)] for k, p in L["pos"].items()}} for L in logos],
             "_analysis": {"mode": "photo", "images": {r.name: str(r.path.resolve()) for r in refs},
                           "chrome_px": [int(chrome_bottom), int(chrome_top_of_bottom)]}}
    for v in frame["variants"].values():           # panels from the image are part of the plate already
        v.pop("panels", None)
    (out / "frame.json").write_text(json.dumps(frame, indent=2), encoding="utf-8")
    print(f"\nwrote {out / 'frame.json'}, ref_*.png, plate_*.png, logos/, annotated_*.png")
    print("NEXT: look at annotated_*.png; set fonts with match-font for every slot (kicker/title/subtitle/meta);"
          " then frame-test each variant with --text SLOT=\"sample\" ... --fix.")
    return frame


def _clear_until(A, box):
    """First column right of the text where the background stops being smooth (a photo starts)."""
    H, W = A.shape[:2]
    x0, y0, x1, y1 = box
    band = A[max(0, y0 - 20):min(H, y1 + 20)].astype(np.float32)
    g = np.abs(np.diff(band, axis=1)).max(-1).mean(0)
    for x in range(x1 + 10, W - 1):
        if g[min(len(g) - 1, x)] > 6:
            return x - W * 0.02
    return W * 0.95


def _panel_el(p, W, H, id_):
    x0, y0, x1, y1 = p["box"]
    el = {"type": "rounded" if p["radius_px"] > 2 else "rect", "id": id_, "x": pct(x0, W), "y": pct(y0, H),
          "w": pct(x1 - x0, W), "h": pct(y1 - y0, H), "color": p["color"],
          "radius": round(100 * p["radius_px"] / max(1, min(x1 - x0, y1 - y0)), 2), "radius_px": p["radius_px"]}
    if p.get("shadow"):
        el["shadow"] = p["shadow"]
    return el


def _derive_default(refs, variants, all_panels, logo_elements, chrome_bottom, chrome_bottom_edge, W, H):
    """Content slides. With a panel in the design: the same card, grown to fill the slide below the logos,
    over the same photo. Without one: the first image's plate."""
    if all_panels:
        r, p = max(all_panels, key=lambda rp: (rp[1]["box"][2] - rp[1]["box"][0]) * (rp[1]["box"][3] - rp[1]["box"][1]))
        mx = int(W * 0.03)
        top = int(chrome_bottom + H * 0.025) if chrome_bottom else int(H * 0.05)
        bottom = int(min(chrome_bottom_edge, H) - H * 0.035)
        x0, x1 = mx, W - mx
        if p["box"][0] < x0 or p["box"][2] > x1 or p["box"][1] < top or p["box"][3] > bottom:
            pass          # the original card is not fully covered: still fine, it is part of the photo
        card = _panel_el({"box": [x0, top, x1, bottom], "color": p["color"], "radius_px": p["radius_px"],
                          "shadow": p.get("shadow")}, W, H, "card")
        src_title = (variants[r.name]["slots"].get("title") or {})
        pad_x, pad_y = W * 0.03, H * 0.035
        title = {"x": pct(x0 + pad_x, W), "y": pct(top + pad_y, H), "w": pct(x1 - x0 - 2 * pad_x, W),
                 "h": pct(H * 0.1, H), "size_pt": 30, "color": src_title.get("color", "111111"), "bold": True,
                 "align": "left", "anchor": "middle"}
        content = {"x": pct(x0 + pad_x, W), "y": pct(top + pad_y + H * 0.125, H), "w": pct(x1 - x0 - 2 * pad_x, W),
                   "h": pct(bottom - top - 2 * pad_y - H * 0.125, H)}
        return {"reference": None, "derived": f"card grown from the panel in '{r.name}' (no content-slide example)",
                "background": {"image": f"plate_{r.name}.png"}, "elements": [card] + [dict(e) for e in logo_elements],
                "title": title, "content": content}
    r = refs[0]
    v = variants[r.name]
    return {"reference": f"ref_{r.name}.png", "background": dict(v["background"]),
            "elements": [dict(e) for e in logo_elements],
            "title": v.get("title") or {"x": 5, "y": pct(chrome_bottom + H * 0.03, H), "w": 90, "h": 12, "size_pt": 30},
            "content": {"x": 5, "y": pct(chrome_bottom + H * 0.18, H), "w": 90,
                        "h": pct(chrome_bottom_edge - chrome_bottom - H * 0.22, H)}}


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _annotate(r, logos, panels, lines, slots, path):
    im = Image.fromarray(r.A).convert("RGB")
    d = ImageDraw.Draw(im)
    W, H = r.W, r.H
    for L in logos:
        if r.name in L["pos"]:
            x, y, _, sc = L["pos"][r.name]
            h, w = round(L["rgba"].shape[0] * sc), round(L["rgba"].shape[1] * sc)
            d.rectangle((x, y, x + w, y + h), outline=(0, 120, 255), width=3)
            d.text((x + 3, y + h + 2), L["id"], fill=(0, 120, 255))
    for p in panels:
        d.rectangle(p["box"], outline=(0, 200, 0), width=3)
    for l in lines:
        d.rectangle(l["box"], outline=(255, 60, 0), width=2)
    for name, s in slots.items():
        bx = (s["x"] * W / 100, s["y"] * H / 100, (s["x"] + s["w"]) * W / 100, (s["y"] + s["h"]) * H / 100)
        for k in range(0, int(bx[2] - bx[0]), 14):
            d.line((bx[0] + k, bx[1], bx[0] + k + 7, bx[1]), fill=(255, 200, 0), width=2)
            d.line((bx[0] + k, bx[3], bx[0] + k + 7, bx[3]), fill=(255, 200, 0), width=2)
        d.text((bx[0] + 4, bx[1] + 3), name.upper(), fill=(200, 140, 0))
    im.save(path)
