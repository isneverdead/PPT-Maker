"""Measure a slide design from an image and write a draft frame.json.

Finds the background, solid bands/blocks, thin rules, borders, ellipses, and
"complex" regions (logos, decorative text, illustrations), guesses which text is
sample content (the title, body text) and where the title and content areas are.
Everything is measured on the full-resolution image, so positions are exact.

Outputs in the output folder:
  frame.json        vector frame (shapes + crops), editable in PowerPoint
  frame.plate.json  raster frame: the image itself minus sample content as background
  plate.png         the reference with sample content painted out
  crops/*.png       complex decorations cut from the reference
  annotated.png     the reference with every detection boxed and numbered
"""
from __future__ import annotations

import json
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

TOL = 30          # colour distance that still counts as "the same colour"
MASK_TOL = 14     # difference from the background that counts as "something is drawn here"
SMALL_W = 640     # width used for connected-component labelling


def hexc(rgb):
    return "%02X%02X%02X" % tuple(int(round(v)) for v in rgb[:3])


def dist(a, c):
    return np.abs(a.astype(np.int16) - np.asarray(c, dtype=np.int16)).max(axis=-1)


def dominant(pixels):
    """Most common colour (quantised), returned as the median of its members."""
    if len(pixels) == 0:
        return np.array([255, 255, 255])
    q = (pixels >> 3).astype(np.int32)
    keys = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    vals, counts = np.unique(keys, return_counts=True)
    k = vals[counts.argmax()]
    members = pixels[keys == k]
    return np.median(members, axis=0)


def label(mask):
    """8-connected components of a boolean array. Returns list of (ys, xs)."""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    comps = []
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys, xs):
        if seen[y0, x0]:
            continue
        q = deque([(y0, x0)])
        seen[y0, x0] = True
        cy, cx = [], []
        while q:
            y, x = q.popleft()
            cy.append(y)
            cx.append(x)
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < 0 or ny >= h:
                    continue
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))
        comps.append((np.array(cy), np.array(cx)))
    return comps


def refine_rect(A, box, color):
    """Exact pixel edges of a solid block of `color` around an approximate full-res box."""
    H, W = A.shape[:2]
    x0, y0, x1, y1 = box
    pad = 6
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    sub = dist(A[Y0:Y1, X0:X1], color) <= TOL
    if not sub.any():
        return box
    rows = sub.mean(axis=1) > 0.5
    cols = sub.mean(axis=0) > 0.5
    if not rows.any() or not cols.any():
        return box
    ry = np.nonzero(rows)[0]
    rx = np.nonzero(cols)[0]
    return (X0 + rx[0], Y0 + ry[0], X0 + rx[-1] + 1, Y0 + ry[-1] + 1)


def pct(v, total):
    return round(100.0 * v / total, 3)


class Analyzer:
    def __init__(self, path):
        self.path = Path(path)
        im = Image.open(self.path).convert("RGB")
        self.A = np.asarray(im)
        self.H, self.W = self.A.shape[:2]
        self.scale = min(1.0, SMALL_W / self.W)
        sw, sh = max(1, int(self.W * self.scale)), max(1, int(self.H * self.scale))
        self.S = np.asarray(im.resize((sw, sh), Image.NEAREST))
        self.elements, self.groups = [], []

    def up(self, v):
        return int(round(v / self.scale))

    # ---------------------------------------------------------------- run
    def _fit_background(self):
        """Fit background colour as a plane over the slide (flat or linear gradient), ignoring outliers."""
        S = self.S
        h, w = S.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w]
        X = np.stack([np.ones(h * w), (xx / w).ravel(), (yy / h).ravel()], 1)
        P = S.reshape(-1, 3).astype(np.float64)
        dom = dominant(S.reshape(-1, 3))
        keep = np.abs(P - dom).max(1) <= 40
        coef = np.vstack([dom, np.zeros(3), np.zeros(3)])
        for _ in range(5):
            if keep.sum() < 50:
                break
            coef = np.linalg.lstsq(X[keep], P[keep], rcond=None)[0]
            res = np.abs(P - X @ coef).max(1)
            keep = res <= 18
        span = np.abs(coef[1]) + np.abs(coef[2])
        if span.max() < 10:                       # flat: use the exact dominant colour
            coef = np.vstack([dom, np.zeros(3), np.zeros(3)])
            self.gradient = False
        else:
            self.gradient = True
        self.coef = coef
        model = (X @ coef).reshape(h, w, 3)
        self.bg_share = float((np.abs(S - model).max(-1) <= MASK_TOL).mean())
        self.bg = coef[0] + coef[1] * 0.5 + coef[2] * 0.5      # colour at the centre
        return model

    def bg_at(self, x, y):
        c = self.coef
        return c[0] + c[1] * (x / self.W) + c[2] * (y / self.H)

    def run(self):
        S = self.S
        model = self._fit_background()
        mask = np.abs(S.astype(np.float64) - model).max(-1) > MASK_TOL
        sh, sw = S.shape[:2]
        min_area = max(3, int(sw * sh * 0.00002))
        self._complex = []
        for ys, xs in label(mask):
            if len(ys) >= min_area:
                self._classify(ys, xs, S, 0, 0, 1 / self.scale)
        self.groups = self._group(self._complex)
        self._roles()
        return self

    def _classify(self, ys, xs, img, ox, oy, step, nested=False):
        """Decide what one connected component is. Coordinates: img pixels * step + offset = full res."""
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        bw, bh = x1 - x0, y1 - y0
        area = len(ys)
        fill = area / float(bw * bh)
        px = img[ys, xs]
        dom = dominant(px)
        dom_share = float((dist(px, dom) <= TOL).mean())
        full = (int(ox + x0 * step), int(oy + y0 * step), int(ox + x1 * step), int(oy + y1 * step))
        fw, fh = full[2] - full[0], full[3] - full[1]
        W, H = self.W, self.H
        big = fw * fh >= W * H * 0.0015
        thin = min(fw, fh) <= max(4, 0.012 * H) and (fw >= 0.05 * W or fh >= 0.05 * H)
        if not nested and fw > 0.8 * W and fh > 0.8 * H and fill < 0.25:
            self._border(ys, xs, full, dom)
        elif thin and dom_share > 0.8 and fill > 0.7:
            self._solid(full, dom, thin=True)
        elif fill >= 0.88 and dom_share >= 0.7 and big:
            self._solid(full, dom)
            self._overlay(full, dom)
        elif 0.7 <= fill <= 0.84 and dom_share >= 0.85 and 0.6 < fw / max(fh, 1) < 1.7 and big:
            self._ellipse(full, dom)
        else:
            self._complex.append(full)

    def _overlay(self, full, color):
        """Things drawn on top of a solid block: rules, logos, text on a header band."""
        x0, y0, x1, y1 = full
        step = max(1, int(round(1 / self.scale)))
        sub = self.A[y0:y1:step, x0:x1:step]
        m = dist(sub, color) > MASK_TOL
        # ignore the block's own anti-aliased outline
        if m.shape[0] > 4 and m.shape[1] > 4:
            m[0, :] = m[-1, :] = False
            m[:, 0] = m[:, -1] = False
        for ys, xs in label(m):
            if len(ys) >= 3:
                self._classify(ys, xs, sub, x0, y0, step, nested=True)

    def _solid(self, full, color, thin=False, children=None):
        x0, y0, x1, y1 = refine_rect(self.A, full, color)
        self.elements.append({
            "type": "rect", "x": pct(x0, self.W), "y": pct(y0, self.H), "w": pct(x1 - x0, self.W),
            "h": pct(y1 - y0, self.H), "color": hexc(color), "_px": [int(x0), int(y0), int(x1), int(y1)],
            "_kind": "rule" if thin else "block",
        })

    def _ellipse(self, full, color):
        x0, y0, x1, y1 = full
        self.elements.append({"type": "ellipse", "x": pct(x0, self.W), "y": pct(y0, self.H),
                              "w": pct(x1 - x0, self.W), "h": pct(y1 - y0, self.H), "color": hexc(color),
                              "_px": [x0, y0, x1, y1], "_kind": "ellipse"})

    def _border(self, ys, xs, full, color):
        x0, y0, x1, y1 = full
        # thickness: measure on the full image in the middle of the left edge
        row = self.A[(y0 + y1) // 2, x0:min(self.W, x0 + 60)]
        t = int((dist(row, color) <= TOL).sum()) or 1
        lw_pt = t / self.W * 13.333 * 72     # px -> pt on a 13.333 in wide slide (fixed later by size)
        self.elements.append({"type": "border", "inset_x": pct(x0, self.W), "inset_y": pct(y0, self.H),
                              "width_pt": round(lw_pt, 2), "color": hexc(color), "_px": [x0, y0, x1, y1],
                              "_kind": "border", "_thick_px": t})

    def _group(self, boxes):
        """Merge nearby boxes (letters into words and lines)."""
        groups = [list(b) + [1] for b in boxes]
        changed = True
        while changed:
            changed = False
            out = []
            for g in groups:
                for o in out:
                    hmax = max(g[3] - g[1], o[3] - o[1])
                    hmin = min(g[3] - g[1], o[3] - o[1])
                    gx = max(self.W * 0.008, 0.6 * hmax)
                    gy = 0.35 * hmin
                    hov = min(g[2], o[2]) - max(g[0], o[0])     # horizontal overlap (negative = gap)
                    vov = min(g[3], o[3]) - max(g[1], o[1])     # vertical overlap
                    if (vov > 0.3 * hmin and hov > -gx) or (hov > 0 and vov > -gy):
                        o[0], o[1] = min(o[0], g[0]), min(o[1], g[1])
                        o[2], o[3] = max(o[2], g[2]), max(o[3], g[3])
                        o[4] += g[4]
                        changed = True
                        break
                else:
                    out.append(list(g))
            groups = out
        res = []
        for x0, y0, x1, y1, n in groups:
            if (x1 - x0) * (y1 - y0) < self.W * self.H * 0.00001:
                continue
            region = self.A[y0:y1, x0:x1].reshape(-1, 3)
            local_bg = self._color_under(x0, y0, x1, y1)
            if local_bg is None:
                local_bg = self.bg_at((x0 + x1) / 2, (y0 + y1) / 2)
            ink = region[dist(region, local_bg) > TOL]
            res.append({"box": [int(x0), int(y0), int(x1), int(y1)], "parts": int(n),
                        "ink": hexc(dominant(ink)) if len(ink) else hexc(local_bg),
                        "on": hexc(local_bg)})
        return res

    def _color_under(self, x0, y0, x1, y1):
        for e in self.elements:
            if e["_kind"] == "block":
                a = e["_px"]
                if a[0] <= x0 and a[1] <= y0 and a[2] >= x1 and a[3] >= y1:
                    return np.array([int(e["color"][i:i + 2], 16) for i in (0, 2, 4)])
        return None

    # -------------------------------------------------------------- roles
    def _roles(self):
        W, H = self.W, self.H
        blocks = [e for e in self.elements if e["_kind"] in ("block", "rule", "ellipse")]
        # decoration bands: blocks touching the top / bottom part of the slide
        top_edge = max([e["_px"][3] for e in blocks if e["_px"][1] < H * 0.08 and e["_px"][3] < H * 0.4] or [0])
        bot_edge = min([e["_px"][1] for e in blocks if e["_px"][3] > H * 0.92 and e["_px"][1] > H * 0.6] or [H])
        left_edge = max([e["_px"][2] for e in blocks if e["_px"][0] < W * 0.05 and e["_px"][2] < W * 0.3
                         and (e["_px"][3] - e["_px"][1]) > H * 0.5] or [0])
        right_edge = min([e["_px"][0] for e in blocks if e["_px"][2] > W * 0.95 and e["_px"][0] > W * 0.7
                          and (e["_px"][3] - e["_px"][1]) > H * 0.5] or [W])
        for b in [e for e in self.elements if e["_kind"] == "border"]:
            t = b["_thick_px"]
            top_edge = max(top_edge, b["_px"][1] + t)
            bot_edge = min(bot_edge, b["_px"][3] - t)
            left_edge = max(left_edge, b["_px"][0] + t)
            right_edge = min(right_edge, b["_px"][2] - t)
        self.edges = (left_edge, top_edge, right_edge, bot_edge)

        # page numbers: small groups near the top/bottom edge
        for g in self.groups:
            x0, y0, x1, y1 = g["box"]
            g["role"], g["keep"] = "decor", True
            if (x1 - x0) < W * 0.035 and (y1 - y0) < H * 0.05 and (y0 > H * 0.86 or y1 < H * 0.14):
                g["role"], g["keep"] = "page-number", False
        # the title: the tallest text-like line in the top part of the slide
        cands = [g for g in self.groups if g["role"] == "decor" and g["box"][1] < H * 0.45
                 and (g["box"][2] - g["box"][0]) >= 2.5 * (g["box"][3] - g["box"][1])
                 and (g["box"][3] - g["box"][1]) >= H * 0.025]
        title = max(cands, key=lambda g: ((g["box"][3] - g["box"][1]), g["box"][2] - g["box"][0])) if cands else None
        def text_like(g):
            x0, y0, x1, y1 = g["box"]
            return g["parts"] >= 3 and (y1 - y0) < H * 0.15
        texts = [g for g in self.groups if g is not title and text_like(g) and self._inside_free(g["box"])]
        for g in self.groups:
            if g is title or g["role"] != "decor" or not self._inside_free(g["box"]):
                continue
            x0, y0, x1, y1 = g["box"]
            small = max(x1 - x0, y1 - y0) < W * 0.03
            beside_text = any(abs(t["box"][0] - x1) < W * 0.05 and min(t["box"][3], y1) > max(t["box"][1], y0)
                              for t in texts)
            if g in texts or (small and beside_text):
                g["role"], g["keep"] = "sample-content", False
        if title:
            title["role"], title["keep"] = "sample-title", False
            title["band"] = None
            for e in self.elements:
                a_ = e["_px"]
                if e["_kind"] == "block" and a_[0] <= title["box"][0] and a_[1] <= title["box"][1] \
                        and a_[2] >= title["box"][2] and a_[3] >= title["box"][3]:
                    title["band"] = a_
        self.title_group = title

    def _inside_free(self, box):
        l, t, r, b = self.edges
        x0, y0, x1, y1 = box
        return x0 >= l and x1 <= r and y0 >= t and y1 <= b

    # ------------------------------------------------------------ outputs
    def frame(self, slide_w_in=None):
        W, H = self.W, self.H
        aspect = W / H
        sw = slide_w_in or (13.333 if aspect > 1.5 else 10.0 if aspect > 1.2 else 7.5 * aspect)
        shh = sw / aspect
        l, t, r, b = self.edges
        title_style = {}
        tg = self.title_group
        margin_x = max(l + W * 0.04, W * 0.05)
        if tg:
            x0, y0, x1, y1 = tg["box"]
            gh = y1 - y0
            size_pt = gh / H * shh * 72 / 0.8
            band = tg.get("band")
            center = abs((x0 + x1) / 2 - W / 2) < W * 0.03 and x0 > W * 0.15
            if band:
                # title lives inside a header band: use the band's height, stop before other decoration in it
                right = band[2] - (x0 - band[0])
                for g in self.groups:
                    gb = g["box"]
                    if g is not tg and g["keep"] and gb[0] > x1 and gb[1] >= band[1] and gb[3] <= band[3]:
                        right = min(right, gb[0] - W * 0.015)
                tx, ty, tw_, th = (x0 - 2, band[1], right - x0, band[3] - band[1])
                content_top = band[3] + H * 0.05
                margin_x = x0
            else:
                margin_x = x0 if x0 > l else margin_x
                ty = max(t, y0 - gh * 0.35)
                th = gh * 1.7
                tx = W * 0.08 if center else margin_x
                tw_ = W * 0.84 if center else (r - margin_x) - (margin_x - l)
                content_top = ty + th + H * 0.03
            title = {"x": pct(tx, W), "y": pct(ty, H), "w": pct(tw_, W), "h": pct(th, H),
                     "size_pt": round(size_pt, 1), "color": tg["ink"], "bold": True,
                     "align": "center" if center else "left", "anchor": "middle",
                     "sample_text_box": [pct(x0, W), pct(y0, H), pct(x1 - x0, W), pct(gh, H)]}
            if band:
                title["on_band"] = True
        else:
            ty = t + H * 0.04
            th = H * 0.12
            title = {"x": pct(margin_x, W), "y": pct(ty, H), "w": pct(r - l - 2 * (margin_x - l), W),
                     "h": pct(th, H), "size_pt": 30, "align": "left", "anchor": "middle"}
            content_top = ty + th + H * 0.03
        content_bottom = b - H * 0.04
        cx0, cx1 = margin_x, r - (margin_x - l)
        # small decorations kept inside the free area (a logo, a badge) are obstacles: stop above them
        for g in self.groups:
            gx0, gy0, gx1, gy1 = g["box"]
            if g["keep"] and self._inside_free(g["box"]) and (gx1 - gx0) * (gy1 - gy0) < W * H * 0.05 \
                    and gy0 > (content_top + content_bottom) / 2 and gx1 > cx0 and gx0 < cx1:
                content_bottom = min(content_bottom, gy0 - H * 0.03)
        content = {"x": pct(margin_x, W), "y": pct(content_top, H),
                   "w": pct(cx1 - cx0, W), "h": pct(content_bottom - content_top, H)}

        elements = []
        for n, e in enumerate(self.elements, 1):
            el = {k: v for k, v in e.items() if not k.startswith("_")}
            el["id"] = f"e{n}"
            if el["type"] == "border":
                el["width_pt"] = round(e["_thick_px"] / W * sw * 72, 2)
            elements.append(el)
        crops = []
        for n, g in enumerate(self.groups, 1):
            x0, y0, x1, y1 = g["box"]
            p = 2
            x0, y0, x1, y1 = max(0, x0 - p), max(0, y0 - p), min(W, x1 + p), min(H, y1 + p)
            crops.append({"type": "crop", "id": f"g{n}", "role": g["role"], "keep": g["keep"],
                          "src": f"crops/g{n}.png", "x": pct(x0, W), "y": pct(y0, H),
                          "w": pct(x1 - x0, W), "h": pct(y1 - y0, H), "ink": g["ink"]})
        for g in self.groups:
            if g["role"] == "page-number":
                x0, y0, x1, y1 = g["box"]
                right = (x0 + x1) / 2 > W / 2
                bw = W * 0.08
                elements.append({"type": "slide_number", "id": "num", "x": pct(x1 - bw if right else x0, W),
                                 "y": pct(y0 - (y1 - y0) * 0.4, H), "w": pct(bw, W), "h": pct((y1 - y0) * 1.8, H),
                                 "size_pt": round((y1 - y0) / H * shh * 72 / 0.72, 1), "color": g["ink"],
                                 "align": "right" if right else "left", "anchor": "middle"})
        palette = self.palette(None if title.get("on_band") else title.get("color"))
        return {
            "reference": str(self.path.resolve()),
            "size": {"width_in": round(sw, 3), "height_in": round(shh, 3)},
            "colors": palette,
            "background": self._bg_spec(sw, shh),
            "elements": elements + crops,
            "title": title,
            "content": content,
            "_analysis": {
                "image_px": [W, H], "background_share": round(self.bg_share, 3),
                "free_area_px": [int(v) for v in self.edges],
                "hint": ("Background is a photo/texture (no colour model fits): use frame.plate.json."
                         if self.bg_share < 0.5 else
                         "Gradient background: frame.json draws it as a gradient; compare with frame.plate.json."
                         if self.gradient else "Flat background: frame.json (vector) should match well."),
            },
        }

    def _bg_spec(self, sw, shh):
        if not self.gradient:
            return {"color": hexc(self.bg)}
        import math
        c = self.coef
        lum = np.array([0.2126, 0.7152, 0.0722])
        gx, gy = float(c[1] @ lum) / sw, float(c[2] @ lum) / shh     # change per inch
        ang = math.degrees(math.atan2(gy, gx)) % 360                 # clockwise from left->right
        corners = [(0, 0), (1, 0), (0, 1), (1, 1)]
        proj = [(cx * sw * math.cos(math.radians(ang)) + cy * shh * math.sin(math.radians(ang)), cx, cy) for cx, cy in corners]
        lo, hi = min(proj), max(proj)
        start = c[0] + c[1] * lo[1] + c[2] * lo[2]
        end = c[0] + c[1] * hi[1] + c[2] * hi[2]
        return {"gradient": {"angle": round(ang, 2), "stops": [[hexc(start.clip(0, 255)), 0], [hexc(end.clip(0, 255)), 100]]},
                "color": hexc(self.bg.clip(0, 255))}

    def palette(self, title_color=None):
        bg = self.bg.clip(0, 255)
        blocks = sorted([e for e in self.elements if e["_kind"] in ("block", "ellipse", "border", "rule")],
                        key=lambda e: -(e["_px"][2] - e["_px"][0]) * (e["_px"][3] - e["_px"][1]))
        cols = []
        for e in blocks:
            c = e["color"]
            if all(_cd(c, o) > 40 for o in cols) and _cd(c, hexc(bg)) > 40:
                cols.append(c)
        body_ink = [g["ink"] for g in sorted(self.groups, key=lambda g: -(g["box"][2] - g["box"][0]))
                    if g["role"] == "sample-content" and _cd(g["ink"], hexc(bg)) > 90]
        fallback = "111111" if _lum(hexc(bg)) > 0.5 else "F5F5F5"
        text = title_color or (body_ink[0] if body_ink else fallback)
        if _cd(text, hexc(bg)) < 90:          # never pick a text colour that vanishes on the background
            text = fallback
        primary = cols[0] if cols else text
        accent = cols[1] if len(cols) > 1 else primary
        accent2 = cols[2] if len(cols) > 2 else accent
        bgh = hexc(bg)
        return {"bg": bgh, "text": text, "primary": primary, "accent": accent, "accent2": accent2,
                "muted": _mix(text, bgh, 0.45), "surface": _mix(primary, bgh, 0.92),
                "hero_bg": primary, "hero_text": "FFFFFF" if _lum(primary) < 0.45 else "111111"}

    def write(self, out, prefix=""):
        out = Path(out)
        (out / "crops").mkdir(parents=True, exist_ok=True)
        fr = self.frame()
        if prefix:
            for el in fr["elements"]:
                if el["type"] == "crop":
                    el["src"] = el["src"].replace("crops/", f"crops/{prefix}_")
        im = Image.fromarray(self.A)
        for el in fr["elements"]:
            if el["type"] == "crop":
                x0, y0 = round(el["x"] * self.W / 100), round(el["y"] * self.H / 100)
                x1, y1 = x0 + round(el["w"] * self.W / 100), y0 + round(el["h"] * self.H / 100)
                im.crop((x0, y0, x1, y1)).save(out / el["src"])
        plate = self.plate([g["box"] for g in self.groups if not g["keep"]])
        Image.fromarray(plate).save(out / f"{prefix + '_' if prefix else ''}plate.png")
        if prefix:
            self.annotate(fr, out / f"{prefix}_annotated.png")
            return fr
        (out / "frame.json").write_text(json.dumps(fr, indent=2), encoding="utf-8")
        plate_fr = {k: v for k, v in fr.items() if k not in ("elements",)}
        plate_fr["background"] = {"image": "plate.png"}
        plate_fr["elements"] = []
        (out / "frame.plate.json").write_text(json.dumps(plate_fr, indent=2), encoding="utf-8")
        self.annotate(fr, out / "annotated.png")
        return fr

    def plate(self, boxes):
        """Paint out sample content by interpolating each row between the pixels left and right of it."""
        P = self.A.astype(np.float32).copy()
        for x0, y0, x1, y1 in boxes:
            p = 3
            x0, y0, x1, y1 = max(1, x0 - p), max(0, y0 - p), min(self.W - 1, x1 + p), min(self.H, y1 + p)
            left = P[y0:y1, x0 - 1][:, None, :]
            right = P[y0:y1, min(self.W - 1, x1)][:, None, :]
            t = np.linspace(0, 1, x1 - x0, dtype=np.float32)[None, :, None]
            P[y0:y1, x0:x1] = left * (1 - t) + right * t
        return P.clip(0, 255).astype(np.uint8)

    def annotate(self, fr, path):
        im = Image.fromarray(self.A).convert("RGB")
        d = ImageDraw.Draw(im)
        W, H = self.W, self.H
        lw = max(2, W // 640)

        def box(e):
            return (e["x"] * W / 100, e["y"] * H / 100, (e["x"] + e["w"]) * W / 100, (e["y"] + e["h"]) * H / 100)
        for el in fr["elements"]:
            if el["type"] == "border":
                c = (255, 0, 255)
                bx = (el["inset_x"] * W / 100, el["inset_y"] * H / 100, W - el["inset_x"] * W / 100, H - el["inset_y"] * H / 100)
            else:
                bx = box(el)
                c = (0, 200, 0) if el["type"] != "crop" else ((0, 120, 255) if el.get("keep") else (255, 60, 0))
            d.rectangle(bx, outline=c, width=lw)
            d.text((bx[0] + 3, bx[1] + 2), el["id"], fill=c)
        for name, c in (("title", (255, 200, 0)), ("content", (160, 0, 255))):
            bx = box(fr[name])
            for k in range(0, int(bx[2] - bx[0]), 14):        # dashed
                d.line((bx[0] + k, bx[1], bx[0] + k + 7, bx[1]), fill=c, width=lw)
                d.line((bx[0] + k, bx[3], bx[0] + k + 7, bx[3]), fill=c, width=lw)
            d.line((bx[0], bx[1], bx[0], bx[3]), fill=c, width=lw)
            d.line((bx[2], bx[1], bx[2], bx[3]), fill=c, width=lw)
            d.text((bx[0] + 4, bx[3] - 14), name.upper(), fill=c)
        im.save(path)


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _cd(a, b):
    return max(abs(x - y) for x, y in zip(_rgb(a), _rgb(b)))


def _lum(h):
    r, g, b = (v / 255 for v in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _mix(a, b, t):
    return "%02X%02X%02X" % tuple(int(x * (1 - t) + y * t) for x, y in zip(_rgb(a), _rgb(b)))


def analyze(image, out=None, variant=None, into=None):
    a = Analyzer(image).run()
    if variant:
        if not into:
            raise SystemExit("ERROR --variant needs --into <existing frame.json>")
        target = Path(into)
        main = json.loads(target.read_text(encoding="utf-8"))
        fr = a.write(target.parent, prefix=variant)
        v = {k: fr[k] for k in ("background", "elements", "title", "content", "colors")}
        v["reference"] = fr["reference"]
        main.setdefault("variants", {})[variant] = v
        target.write_text(json.dumps(main, indent=2), encoding="utf-8")
        print(f"added variant '{variant}' to {target} (title/section/closing slides use 'hero' automatically;"
              f" other names are chosen per slide with \"variant\": \"{variant}\")")
        print(f"check {target.parent / (variant + '_annotated.png')}, then: ppt frame-test {target} --variant {variant}")
        return 0
    fr = a.write(out)
    out = Path(out)
    print(f"image: {a.W}x{a.H}px -> slide {fr['size']['width_in']} x {fr['size']['height_in']} in")
    print(f"background: #{fr['background']['color']} ({fr['_analysis']['background_share']:.0%} of the image)")
    print(f"shapes: {sum(1 for e in fr['elements'] if e['type'] != 'crop')}, "
          f"regions: {sum(1 for e in fr['elements'] if e['type'] == 'crop')} "
          f"({sum(1 for e in fr['elements'] if e['type'] == 'crop' and e['keep'])} kept as decoration)")
    for e in fr["elements"]:
        if e["type"] == "crop":
            print(f"  {e['id']:4} {e['role']:15} keep={str(e['keep']).lower():5} at x{e['x']:.1f} y{e['y']:.1f} "
                  f"w{e['w']:.1f} h{e['h']:.1f}  ink #{e['ink']}")
    print(f"title box: {fr['title']}")
    print(f"content box: {fr['content']}")
    print(fr["_analysis"]["hint"])
    print(f"\nwrote {out/'frame.json'}, {out/'frame.plate.json'}, {out/'plate.png'}, {out/'annotated.png'}, {out/'crops'}/")
    print("NEXT: look at annotated.png, fix roles/keep/fonts in frame.json, then run frame-test.")
    return 0
