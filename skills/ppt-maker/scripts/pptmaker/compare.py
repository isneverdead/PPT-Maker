"""Pixel comparison between a reference image and rendered slides."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .render import NO_LO, to_pdf
from .extract import find_soffice

MATCH = 40        # max per-channel difference that still counts as a match (anti-aliasing, JPEG)


def render_slides(pptx, width_px):
    import pymupdf
    with tempfile.TemporaryDirectory() as tmp:
        pdf = to_pdf(pptx, tmp)
        if not pdf:
            return None
        from .render import substitutions
        subs = substitutions(pptx, pdf)
        render_slides.substituted = [w for w, _ in subs]
        for want, used in subs:
            print(f"WARN  font '{want}' is not installed for the renderer (it used: {used}). PowerPoint on a PC "
                  f"with '{want}' will look right, but text in this comparison is not reliable. "
                  f"Install the font or pick an installed one (ppt match-font).")
        doc = pymupdf.open(str(pdf))
        out = []
        for page in doc:
            zoom = width_px / page.rect.width
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            out.append(np.asarray(im))
        doc.close()
        return out


def diff_map(ref, got):
    """Per-pixel difference, forgiving 1-pixel shifts at edges."""
    h = min(ref.shape[0], got.shape[0])
    w = min(ref.shape[1], got.shape[1])
    ref, got = ref[:h, :w].astype(np.int16), got[:h, :w].astype(np.int16)
    best = None
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            g = np.roll(np.roll(got, dy, axis=0), dx, axis=1)
            d = np.abs(ref - g).max(axis=-1)
            best = d if best is None else np.minimum(best, d)
    return best


def score(ref, got, ignore_pct_boxes=()):
    d = diff_map(ref, got)
    h, w = d.shape
    valid = np.ones_like(d, dtype=bool)
    for b in ignore_pct_boxes:
        x0, y0 = int(b["x"] * w / 100), int(b["y"] * h / 100)
        x1, y1 = int((b["x"] + b["w"]) * w / 100), int((b["y"] + b["h"]) * h / 100)
        valid[max(0, y0):y1, max(0, x0):x1] = False
    ok = (d <= MATCH) & valid
    total = max(1, int(valid.sum()))
    s = ok.sum() / total
    # worst cells on a 20 x 12 grid
    cells = []
    gy, gx = 12, 20
    for r in range(gy):
        for c in range(gx):
            ys, ye = r * h // gy, (r + 1) * h // gy
            xs, xe = c * w // gx, (c + 1) * w // gx
            v = valid[ys:ye, xs:xe]
            if v.sum() < 0.3 * v.size:
                continue
            bad = ((d[ys:ye, xs:xe] > MATCH) & v).sum() / max(1, v.sum())
            if bad > 0.02:
                cells.append((bad, xs, ys, xe, ye))
    cells.sort(reverse=True)
    return s, d, valid, cells[:8]


def report(ref, got, ignore, out_dir, name, ignored="title/content/sample areas"):
    s, d, valid, cells = score(ref, got, ignore)
    h, w = d.shape
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # heat map: grey render, red where different, ignored areas dimmed blue
    base = np.asarray(Image.fromarray(got[:h, :w]).convert("L").convert("RGB")).astype(np.float32) * 0.6 + 90
    bad = (d > MATCH) & valid
    base[bad] = [255, 0, 0]
    base[~valid] = base[~valid] * 0.5 + np.array([0, 0, 120])
    heat = Image.fromarray(base.clip(0, 255).astype(np.uint8))
    side = Image.new("RGB", (w * 3 + 40, h + 40), "white")
    dr = ImageDraw.Draw(side)
    for k, (im, label) in enumerate(((Image.fromarray(ref[:h, :w]), "reference"),
                                     (Image.fromarray(got[:h, :w]), "rendered"), (heat, "difference"))):
        side.paste(im, (k * (w + 20), 30))
        dr.text((k * (w + 20) + 4, 8), label, fill="black")
    p = out_dir / f"{name}-compare.png"
    side.save(p)
    print(f"{name}: match {s:.1%} of compared pixels (ignored: {ignored})")
    for bad_frac, xs, ys, xe, ye in cells:
        rc = ref[(ys + ye) // 2, (xs + xe) // 2]
        gc = got[min(got.shape[0] - 1, (ys + ye) // 2), min(got.shape[1] - 1, (xs + xe) // 2)]
        print(f"  differs {bad_frac:.0%} in area x{100 * xs / w:.1f}-{100 * xe / w:.1f}% y{100 * ys / h:.1f}-{100 * ye / h:.1f}%"
              f"  (reference #{'%02X%02X%02X' % tuple(rc[:3])} vs rendered #{'%02X%02X%02X' % tuple(gc[:3])})")
    print(f"  image: {p}")
    return s


def measure_shift(ref, got, box_pct, max_shift=80):
    """How far (px) the rendered content in a box sits from the reference.
    Exhaustive search (coarse at half resolution, then fine): robust for text with repeating letters."""
    h, w = min(ref.shape[0], got.shape[0]), min(ref.shape[1], got.shape[1])
    x0, y0 = int(box_pct["x"] * w / 100), int(box_pct["y"] * h / 100)
    x1, y1 = int((box_pct["x"] + box_pct["w"]) * w / 100), int((box_pct["y"] + box_pct["h"]) * h / 100)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    R = ref[:h, :w].astype(np.float32).mean(-1)
    G = got[:h, :w].astype(np.float32).mean(-1)

    def cost(dx, dy, step=1):
        # compare reference box with the render shifted back by (dx, dy)
        ys, ye, xs, xe = y0 + dy, y1 + dy, x0 + dx, x1 + dx
        if ys < 0 or xs < 0 or ye > h or xe > w:
            return np.inf
        return float(np.abs(R[y0:y1:step, x0:x1:step] - G[ys:ye:step, xs:xe:step]).mean())

    best = (cost(0, 0, 2), 0, 0)
    for dy in range(-max_shift, max_shift + 1, 2):
        for dx in range(-max_shift, max_shift + 1, 2):
            c = cost(dx, dy, 2)
            if c < best[0]:
                best = (c, dx, dy)
    _, bx, by = best
    best = (cost(bx, by), bx, by)
    for dy in range(by - 2, by + 3):
        for dx in range(bx - 2, bx + 3):
            c = cost(dx, dy)
            if c < best[0]:
                best = (c, dx, dy)
    return best[1], best[2]       # positive = rendered is right/below the reference


def ignore_boxes(frame, variant="default", with_title=False, tested_slots=()):
    v = (frame.get("variants") or {}).get(variant) or frame
    boxes = []
    if v.get("slots"):
        for name, st in v["slots"].items():
            if name not in tested_slots:
                boxes.append(st)
        if variant != "default":
            return boxes
    for k in (("content",) if with_title else ("title", "content")):
        if v.get(k) or frame.get(k):
            boxes.append(v.get(k) or frame.get(k))
    for el in v.get("elements", frame.get("elements", [])):
        if el.get("type") == "crop" and el.get("keep") is False:
            if with_title and el.get("role") == "sample-title":
                continue
            boxes.append(el)
    return boxes


def frame_test(frame_path, ref=None, out=None, variant="default", sample_title=None, fix=False, texts=None):
    """Build one slide with only the frame, render it and compare with the reference image.
    texts: {slot: sample text} for variants with text slots (kicker/title/subtitle/meta)."""
    from .build import build
    frame_path = Path(frame_path).resolve()
    frame = json.loads(frame_path.read_text(encoding="utf-8"))
    vdef = (frame.get("variants") or {}).get(variant) or {}
    ref = ref or vdef.get("reference") or (frame.get("reference") if variant == "default" else None)
    if ref and not Path(ref).is_absolute():
        ref = str(frame_path.parent / ref)
    out = Path(out) if out else frame_path.parent / f"test-{variant}"
    out.mkdir(parents=True, exist_ok=True)
    texts = dict(texts or {})
    if sample_title and vdef.get("slots"):
        texts.setdefault("title", sample_title)
    layout = "section" if variant == "section" else "title" if variant == "hero" else "bullets"
    if vdef.get("slots") and variant not in ("hero", "section"):
        layout = "title"
    slide = {"layout": layout, "title": sample_title or "", "bullets": []}
    if vdef.get("slots"):
        slide["_slots"] = texts
    if variant != "default":
        slide["variant"] = variant
    spec = {"frame": str(frame_path), "slides": [slide]}
    spec_p = out / "frame-test.spec.json"
    spec_p.write_text(json.dumps(spec), encoding="utf-8")
    pptx = out / "frame-test.pptx"
    rc = build(spec_p, pptx)
    if rc:
        return rc
    if not find_soffice():
        print(NO_LO)
        return 2
    if not ref:
        print("No reference image: rendered only.")
    ref_img = np.asarray(Image.open(ref).convert("RGB")) if ref else None
    width = ref_img.shape[1] if ref_img is not None else 1600
    pages = render_slides(pptx, width)
    if not pages:
        print("ERROR LibreOffice could not render the test slide.")
        return 2
    Image.fromarray(pages[0]).save(out / "frame-test.png")
    if ref_img is None:
        print(f"rendered: {out / 'frame-test.png'}")
        return 0
    if vdef.get("slots"):
        s = report(ref_img, pages[0], ignore_boxes(frame, variant, tested_slots=texts.keys()), out, f"frame-{variant}",
                   "untested text slots" if set(texts) != set(vdef["slots"]) else "nothing")
        H, W = ref_img.shape[:2]
        moved = False
        for name in texts:
            st = vdef["slots"].get(name)
            if not st:
                print(f"  slot '{name}' is not in this variant (has: {', '.join(vdef['slots'])})")
                continue
            dx, dy = measure_shift(ref_img, pages[0], st, max_shift=60)
            print(f"  {name}: rendered text is {dx:+d}px horizontally, {dy:+d}px vertically from the reference")
            font = st.get("font")
            if font and font in getattr(render_slides, "substituted", []):
                print(f"  {name}: font '{font}' was substituted by the renderer: not moving it")
                continue
            if (dx or dy) and fix:
                st["x"] = round(st["x"] - 100 * dx / W, 3)
                st["y"] = round(st["y"] - 100 * dy / H, 3)
                moved = True
        if moved:
            if "title" in vdef and "title" in vdef["slots"]:
                vdef["title"] = dict(vdef["slots"]["title"])
            frame_path.write_text(json.dumps(frame, indent=2), encoding="utf-8")
            print(f"fixed: slots moved in {frame_path}. Run frame-test again to confirm.")
        elif not fix and texts:
            print("add --fix to move the slots by those amounts")
        verdict = ("excellent" if s >= 0.985 else "good" if s >= 0.96 else "needs work")
        print(f"verdict: {verdict} (aim for ≥ 98.5% on flat designs, ≥ 96% on photographic/gradient ones)")
        return 0
    s = report(ref_img, pages[0], ignore_boxes(frame, variant, with_title=bool(sample_title)), out,
               f"frame-{variant}", "content/sample areas" if sample_title else "title/content/sample areas")
    if sample_title:
        v = (frame.get("variants") or {}).get(variant) or frame
        tbox = v.get("title") or frame.get("title")
        dx, dy = measure_shift(ref_img, pages[0], tbox)
        H, W = ref_img.shape[:2]
        print(f"title offset: rendered text is {dx:+d}px horizontally, {dy:+d}px vertically from the reference")
        tfont = (tbox or {}).get("font")
        if tfont and tfont in getattr(render_slides, "substituted", []):
            print("title font was substituted by the renderer: not moving the title.")
            fix = False
        if (dx or dy) and fix:
            tbox["x"] = round(tbox["x"] - 100 * dx / W, 3)
            tbox["y"] = round(tbox["y"] - 100 * dy / H, 3)
            frame_path.write_text(json.dumps(frame, indent=2), encoding="utf-8")
            print(f"fixed: title moved to x={tbox['x']} y={tbox['y']} in {frame_path}. Run frame-test again to confirm.")
        elif dx or dy:
            print("add --fix to move the title box by that amount")
    verdict = ("excellent" if s >= 0.985 else "good" if s >= 0.96 else "needs work")
    print(f"verdict: {verdict} (aim for ≥ 98.5% on flat designs, ≥ 96% on photographic/gradient ones)")
    return 0


def compare_deck(pptx, ref, slide=1, frame=None, out=None):
    ref_img = np.asarray(Image.open(ref).convert("RGB"))
    pages = render_slides(pptx, ref_img.shape[1])
    if not pages:
        print(NO_LO if not find_soffice() else "ERROR LibreOffice could not render the deck.")
        return 2
    if slide > len(pages):
        print(f"ERROR deck has {len(pages)} slides")
        return 1
    ign = ignore_boxes(json.loads(Path(frame).read_text())) if frame else []
    report(ref_img, pages[slide - 1], ign, out or Path(pptx).with_suffix(""), f"slide{slide:02d}")
    return 0
