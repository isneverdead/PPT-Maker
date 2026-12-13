"""Measure text with the real font files, so layouts can be sized before they are drawn.

PowerPoint wraps words greedily at the box width; we do the same here with the glyph widths of the
installed font. Line height is set exactly on every paragraph (see design.py), so a height we compute
here is the height PowerPoint draws. When a font is not installed we fall back to a conservative estimate.
"""
from __future__ import annotations

from functools import lru_cache

from PIL import ImageFont

from .fonts import family_index

PX = 20                     # measure at 20 px per point: plenty of precision
LINE = 1.2                  # line height as a multiple of the font size (set exactly when drawing)
_BOLD = ("bold", "demi", "semibold", "heavy", "black")
_REG = ("regular", "book", "normal", "roman", "medium", "")


@lru_cache(maxsize=None)
def _index():
    try:
        return {k.lower(): v for k, v in family_index().items()}
    except Exception:
        return {}


@lru_cache(maxsize=None)
def _font(family, bold):
    """PIL font for family + weight at PX px, or None when not installed."""
    if any(w in str(family).lower() for w in ("demi", "bold", "black", "heavy")):
        bold = True
    files = _index().get(str(family).lower()) or []
    best, best_score = None, -1
    for path in files:
        n = 4 if path.lower().endswith(".ttc") else 1
        for idx in range(n):
            try:
                f = ImageFont.truetype(path, PX * 10, index=idx)
            except Exception:
                break
            fam, style = f.getname()
            st = (style or "").lower()
            if "italic" in st or "oblique" in st:
                continue
            is_bold = any(b in st for b in _BOLD)
            score = 2 if is_bold == bool(bold) else 0
            if not bold and st in _REG:
                score += 1
            if bold and st == "bold":
                score += 1
            if score > best_score:
                best, best_score = f, score
    return best


def width(text, size_pt, family, bold=False):
    """Width of one line of text, in inches."""
    f = _font(family, bold)
    if f is None:
        return len(text) * size_pt * (0.56 if bold else 0.53) / 72
    return f.getlength(text) / (PX * 10) * size_pt / 72


def wrap(text, width_in, size_pt, family, bold=False):
    """Lines PowerPoint will show for text in a box width_in wide."""
    out = []
    for para in str(text).split("\n"):
        words = para.split(" ")
        line = ""
        for w in words:
            cand = (line + " " + w) if line else w
            if line and width(cand, size_pt, family, bold) > width_in:
                out.append(line)
                line = w
            else:
                line = cand
        out.append(line)
    return out


def lines(text, width_in, size_pt, family, bold=False):
    return len(wrap(text, width_in, size_pt, family, bold)) if str(text).strip() else 0


def height(text, width_in, size_pt, family, bold=False, line=LINE):
    return lines(text, width_in, size_pt, family, bold) * size_pt * line / 72


def longest_word(text, size_pt, family, bold=False):
    return max((width(w, size_pt, family, bold) for w in str(text).split()), default=0)


def fit(text, width_in, height_in, max_pt, min_pt, family, bold=False, max_lines=None, line=LINE):
    """Largest size (step 1 pt) at which text fits the box; min_pt when nothing fits."""
    pt = max_pt
    while pt > min_pt:
        n = lines(text, width_in, pt, family, bold)
        if (n * pt * line / 72 <= height_in and (max_lines is None or n <= max_lines)
                and longest_word(text, pt, family, bold) <= width_in):
            return pt
        pt -= 1
    return min_pt
