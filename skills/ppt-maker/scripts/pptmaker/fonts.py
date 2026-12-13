"""Find the installed font (and point size) that best reproduces a piece of text in an image."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = [
    "/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "/Library/Fonts",
    "~/Library/Fonts", "/Applications/Microsoft PowerPoint.app/Contents/Resources/DFonts",
    "C:/Windows/Fonts", "~/AppData/Local/Microsoft/Windows/Fonts",
    "/usr/share/fonts", "/usr/local/share/fonts", "~/.fonts", "~/.local/share/fonts",
]
# Fonts every PowerPoint user is likely to have: preferred when they match almost as well.
SAFE = {"Arial", "Calibri", "Cambria", "Georgia", "Times New Roman", "Verdana", "Tahoma", "Trebuchet MS",
        "Segoe UI", "Century Gothic", "Garamond", "Gill Sans MT", "Franklin Gothic", "Arial Black",
        "Impact", "Consolas", "Courier New", "Palatino Linotype", "Book Antiqua", "Aptos", "Helvetica"}


def font_files():
    seen = set()
    for d in FONT_DIRS:
        p = Path(os.path.expanduser(d))
        if not p.is_dir():
            continue
        for f in p.rglob("*"):
            if f.suffix.lower() in (".ttf", ".otf", ".ttc") and f.name not in seen:
                seen.add(f.name)
                yield f


def ink_mask(img):
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    corners = np.array([a[0, 0], a[0, -1], a[-1, 0], a[-1, -1]])
    bgc = np.median(corners, axis=0)
    m = np.abs(a - bgc).max(-1) > 60
    ys, xs = np.nonzero(m)
    if len(ys) == 0:
        return None, None
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1], a[m].mean(0)


def render_mask(font_path, index, text, target_h):
    """Render text so its ink height equals target_h; return mask and the pixel size used."""
    size = max(8, int(target_h * 1.3))
    for _ in range(3):
        try:
            f = ImageFont.truetype(str(font_path), size, index=index)
            box = f.getbbox(text)
        except Exception:       # broken / symbol / colour-emoji fonts
            return None, None, None
        w, h = box[2] - box[0] + 8, box[3] - box[1] + 8
        if w <= 0 or h <= 0 or w > 20000:
            return None, None, None
        im = Image.new("L", (w, h), 0)
        try:
            ImageDraw.Draw(im).text((4 - box[0], 4 - box[1]), text, font=f, fill=255)
        except Exception:
            return None, None, None
        a = np.asarray(im) > 128
        ys, xs = np.nonzero(a)
        if len(ys) == 0:
            return None, None, None
        ih = ys.max() - ys.min() + 1
        if abs(ih - target_h) <= 1:
            break
        size = max(6, int(round(size * target_h / ih)))
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], size, f.getname()


def iou(a, b):
    h = max(a.shape[0], b.shape[0])
    w = max(a.shape[1], b.shape[1])
    A = np.zeros((h, w), bool)
    B = np.zeros((h, w), bool)
    A[:a.shape[0], :a.shape[1]] = a
    B[:b.shape[0], :b.shape[1]] = b
    union = (A | B).sum()
    return (A & B).sum() / union if union else 0


def match_font(image, text, box=None, slide_h_in=7.5, top=8):
    im = Image.open(image)
    if box:   # x y w h in % of the image
        W, H = im.size
        x, y, w, h = box
        im = im.crop((int(W * x / 100), int(H * y / 100), int(W * (x + w) / 100), int(H * (y + h) / 100)))
        full_h = H
    else:
        full_h = None
    mask, color = ink_mask(im)
    if mask is None:
        print("ERROR no text found in the image/crop")
        return 1
    th = mask.shape[0]
    results = []
    for f in font_files():
        n = 4 if f.suffix.lower() == ".ttc" else 1
        for idx in range(n):
            m, px, name = render_mask(f, idx, text, th)
            if m is None:
                continue
            # quick reject on width before the expensive IoU
            if not 0.7 < m.shape[1] / mask.shape[1] < 1.4:
                continue
            results.append((iou(mask, m), name[0], name[1], px, str(f)))
    if not results:
        print("No installed font comes close. Pick by eye.")
        return 0
    results.sort(reverse=True)
    uniq, seen = [], set()
    for r in results:
        if (r[1], r[2]) not in seen:
            seen.add((r[1], r[2]))
            uniq.append(r)
    best = uniq[0][0]
    print(f"text: {text!r}   ink colour #{'%02X%02X%02X' % tuple(int(v) for v in color[:3])}   ink height {th}px")
    for score, fam, style, px, path in uniq[:top]:
        pt = f"{px / full_h * slide_h_in * 72:.1f} pt" if full_h else f"{px}px"
        safe = "  [safe]" if fam in SAFE else ""
        print(f"  {score:.3f}  {fam} {style}  size {pt}{safe}")
    safe_close = [r for r in uniq if r[1] in SAFE and r[0] >= best - 0.03]
    if safe_close and safe_close[0] is not uniq[0]:
        print(f"Suggestion: '{safe_close[0][1]}' is almost as close and installed on most PCs.")
    print("Use family + bold (style contains Bold) + size in frame.json title/elements, then frame-test again.")
    return 0


def family_index():
    """{family name: [font files]} for installed fonts, cached in PPT_MAKER_HOME."""
    import json
    home = Path(os.environ.get("PPT_MAKER_HOME", Path.home() / ".ppt-maker"))
    cache = home / "font-index.json"
    try:
        data = json.loads(cache.read_text())
        if data.get("platform") == sys.platform:
            return data["families"]
    except Exception:
        pass
    fam = {}
    for f in font_files():
        n = 4 if f.suffix.lower() == ".ttc" else 1
        for idx in range(n):
            try:
                name = ImageFont.truetype(str(f), 12, index=idx).getname()[0]
            except Exception:
                break
            fam.setdefault(name, [])
            if str(f) not in fam[name]:
                fam[name].append(str(f))
    try:
        home.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"platform": sys.platform, "families": fam}))
    except Exception:
        pass
    return fam


def files_for(families):
    idx = family_index()
    out, missing = [], []
    for name in families:
        hits = idx.get(name) or [p for k, v in idx.items() if k.lower() == name.lower() for p in v]
        if hits:
            out.extend(hits)
        else:
            missing.append(name)
    return out, missing
