"""Build a .pptx from a JSON spec (see references/spec.md)."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from . import frame as fr
from .themes import _complete, load_theme, theme_from_template

LAYOUTS = [
    "title", "section", "agenda", "bullets", "two-column", "comparison",
    "image-left", "image-right", "image-full", "quote", "stats", "chart",
    "table", "timeline", "process", "cards", "closing",
]
HERO = ("title", "section", "closing")
DEFAULT_W, DEFAULT_H = 13.333, 7.5
M = 0.7


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, i, msg):
        self.errors.append(f"ERROR slide {i}: {msg}")

    def warn(self, i, msg):
        self.warnings.append(f"WARN  slide {i}: {msg}")


# ---------------------------------------------------------------- helpers

def rgb(hexstr):
    return RGBColor.from_string(str(hexstr or "000000").lstrip("#").upper()[:6])


def luminance(hexstr):
    h = str(hexstr).lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def on_color(bg):
    return "FFFFFF" if luminance(bg) < 0.45 else "111111"


def est_lines(text, width_in, pt):
    cpl = max(1, int(width_in * 72 / (pt * 0.52)))
    return sum(max(1, math.ceil(len(p) / cpl)) for p in str(text).split("\n"))


def fit_pt(texts, width_in, height_in, max_pt, min_pt=10, spacing=1.25, gap_pt=6):
    """Largest font size at which all paragraphs fit in the box (estimate)."""
    if isinstance(texts, str):
        texts = [texts]
    pt = max_pt
    while pt > min_pt:
        lines = sum(est_lines(t, width_in, pt) for t in texts)
        need = (lines * pt * spacing + gap_pt * (len(texts) - 1)) / 72
        if need <= height_in * 0.92:
            return pt
        pt -= 1
    return min_pt


def bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(color)


def rect(slide, x, y, w, h, color, shape=MSO_SHAPE.RECTANGLE, line=None, radius=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(max(w, 0.01)), Inches(max(h, 0.01)))
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(color)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(1)
    else:
        s.line.fill.background()
    fr.no_style(s)
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def text(slide, x, y, w, h, content, size, color, font, bold=False, italic=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=1.1, underline=False):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(max(w, 0.1)), Inches(max(h, 0.1)))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, Inches(0.04))
    paras = content if isinstance(content, list) else [content]
    for i, ptxt in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        r = p.add_run()
        r.text = str(ptxt)
        f = r.font
        f.size, f.bold, f.italic, f.name = Pt(size), bold, italic, font
        if underline:
            f.underline = True
        f.color.rgb = rgb(color)
    return tb


def bullets_box(slide, x, y, w, h, items, t, max_pt=24, min_pt=12, color=None, rep=None, idx=0):
    flat = []
    for it in items:
        if isinstance(it, dict):
            flat.append((0, it.get("text", "")))
            for sub in it.get("sub", []) or []:
                flat.append((1, sub))
        else:
            flat.append((0, it))
    if not flat:
        return
    if rep and sum(1 for lvl, _ in flat if lvl == 0) > 6:
        rep.warn(idx, f"{len(flat)} bullets; keep it to 6 or move detail to notes")
    pt = fit_pt([s for _, s in flat], w - 0.4, h, max_pt, min_pt, spacing=1.2, gap_pt=10)
    if rep and pt <= min_pt and fit_pt([s for _, s in flat], w - 0.4, h, min_pt, 6) < min_pt:
        rep.warn(idx, "bullet text does not fit; shorten it")
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    c = t["colors"]
    for i, (lvl, s) in enumerate(flat):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = 1.15
        p.space_after = Pt(10 if lvl == 0 else 4)
        size = pt if lvl == 0 else max(min_pt, pt - 4)
        marker = p.add_run()
        marker.text = ("■  " if lvl == 0 else "      –  ")
        marker.font.size = Pt(size * (0.6 if lvl == 0 else 1))
        marker.font.color.rgb = rgb(c["primary"] if lvl == 0 else c["muted"])
        marker.font.name = t["fonts"]["body"]
        r = p.add_run()
        r.text = str(s)
        r.font.size = Pt(size)
        r.font.name = t["fonts"]["body"]
        r.font.color.rgb = rgb(color or (c["text"] if lvl == 0 else c["muted"]))
    return tb


def picture(slide, path, x, y, w, h, mode="cover", rep=None, idx=0, t=None):
    p = Path(path) if path else None
    if not p or not p.exists():
        if rep:
            rep.warn(idx, f"image not found: {path}")
        if t:
            ph = rect(slide, x, y, w, h, t["colors"]["surface"])
            text(slide, x, y, w, h, "[ image ]", 14, t["colors"]["muted"], t["fonts"]["body"],
                 align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            return ph
        return None
    try:
        from PIL import Image
        with Image.open(p) as im:
            iw, ih = im.size
    except Exception:
        iw, ih = 4, 3
    box_r, img_r = w / h, iw / ih
    if mode == "contain":
        if img_r > box_r:
            nw, nh = w, w / img_r
        else:
            nw, nh = h * img_r, h
        return slide.shapes.add_picture(str(p), Inches(x + (w - nw) / 2), Inches(y + (h - nh) / 2),
                                        Inches(nw), Inches(nh))
    pic = slide.shapes.add_picture(str(p), Inches(x), Inches(y), Inches(w), Inches(h))
    if img_r > box_r:
        crop = (1 - box_r / img_r) / 2
        pic.crop_left = pic.crop_right = crop
    elif img_r < box_r:
        crop = (1 - img_r / box_r) / 2
        pic.crop_top = pic.crop_bottom = crop
    return pic


def notes(slide, s):
    if s.get("notes"):
        slide.notes_slide.notes_text_frame.text = str(s["notes"])


def _alpha(shape, pct):
    sf = shape.fill._xPr.find(qn("a:solidFill"))
    clr = sf[0]
    clr.append(clr.makeelement(qn("a:alpha"), {"val": str(int(pct * 1000))}))


def _shade(hexstr, k):
    h = hexstr.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    f = 0.55 + 0.12 * (k % 4)
    return "%02X%02X%02X" % tuple(min(255, int(v * f + 255 * (1 - f) * 0.3)) for v in (r, g, b))


# ------------------------------------------------------------ the builder

class Builder:
    """Three modes: theme (default), template (.pptx) and frame (design copied from an image)."""

    def __init__(self, spec, base_dir, rep):
        self.spec, self.base, self.rep = spec, Path(base_dir), rep
        self.template = spec.get("template")
        self.frame = None
        meta = spec.get("meta") or {}
        self.footer = meta.get("footer", "")
        self.numbers = meta.get("slide_numbers", True)
        if self.template and spec.get("frame"):
            raise SystemExit("ERROR use either \"template\" or \"frame\", not both")
        if self.template:
            tp = self._path(self.template)
            if not tp.exists():
                raise SystemExit(f"ERROR template not found: {tp}")
            self.prs = Presentation(str(tp))
            self._drop_template_slides()
            self.t = theme_from_template(self.prs, spec.get("theme"))
            self.W, self.H = Emu(self.prs.slide_width).inches, Emu(self.prs.slide_height).inches
        elif spec.get("frame"):
            self.frame = fr.load_frame(spec["frame"], self.base)
            size = self.frame.get("size") or {}
            self.W = float(size.get("width_in", DEFAULT_W))
            self.H = float(size.get("height_in", self.W * 9 / 16))
            self.prs = Presentation()
            self.prs.slide_width, self.prs.slide_height = Inches(self.W), Inches(self.H)
            base_theme = spec.get("theme", "modern")
            self.base_t = load_theme(base_theme) if isinstance(base_theme, (str, dict)) else load_theme("modern")
            fbase = self.frame["_base"]
            ref = self.frame.get("reference")
            fr.apply_to_master(self.prs, self.frame["variants"]["default"], self.W, self.H, fbase, ref,
                               self.footer, warn=lambda m: self.rep.warn(0, m))
            self.t = self._variant_theme("default")
        else:
            self.W, self.H = DEFAULT_W, DEFAULT_H
            self.prs = Presentation()
            self.prs.slide_width, self.prs.slide_height = Inches(self.W), Inches(self.H)
            self.t = load_theme(spec.get("theme", "modern"))
        self.c, self.f = self.t["colors"], self.t["fonts"]
        self._geometry("default")

    # -- geometry ---------------------------------------------------------
    def _variant_theme(self, name):
        v = self.frame["variants"].get(name) or self.frame["variants"]["default"]
        colors = {**self.base_t["colors"], **(self.frame.get("colors") or {}), **(v.get("colors") or {})}
        fonts = {**self.base_t["fonts"], **(self.frame.get("fonts") or {}), **(v.get("fonts") or {})}
        return _complete({"colors": colors, "fonts": fonts})

    def _geometry(self, variant):
        W, H = self.W, self.H
        if self.frame:
            v = self.frame["variants"].get(variant) or self.frame["variants"]["default"]
            d = self.frame["variants"]["default"]
            tb = fr.Box(W, H, v.get("title"), d.get("title") or {"x": 5, "y": 5, "w": 90, "h": 12})
            bb = fr.Box(W, H, v.get("content"), d.get("content") or {"x": 5, "y": 20, "w": 90, "h": 72})
            self.tbox, self.tstyle = tb.t(), tb.style
            self.bbox = bb.t()
            x0 = min(tb.x, bb.x)
            y0 = min(tb.y, bb.y)
            x1 = max(tb.x + tb.w, bb.x + bb.w)
            y1 = max(tb.y + tb.h, bb.y + bb.h)
            self.on_band = bool(tb.style.get("on_band"))
            if self.on_band:          # the title sits in a header band: only the content area is free
                self.stage = self.bbox
            else:
                self.stage = (x0, y0, x1 - x0, y1 - y0)  # where full-bleed things may go
            self.inner = self.stage                       # where text may go
        elif self.template:
            self.on_band = False
            self.tbox, self.tstyle = (M, 0.4, W - 2 * M, 1.0), {}
            self.bbox = (M, 1.75 * H / 7.5, W - 2 * M, H - 1.75 * H / 7.5 - 0.7)
            self.stage = (0, 0, W, H)
            self.inner = (M, 0.5, W - 2 * M, H - 1.1)
        else:
            self.on_band = False
            self.tbox, self.tstyle = (M, 0.5, W - 2 * M, 1.0), {}
            self.bbox = (M, 1.85, W - 2 * M, H - 2.65)
            self.stage = (0, 0, W, H)
            self.inner = (M, 0.5, W - 2 * M, H - 1.1)

    def _path(self, p):
        p = Path(os.path.expanduser(str(p)))
        return p if p.is_absolute() else (self.base / p)

    def _drop_template_slides(self):
        if self.spec.get("keep_template_slides"):
            return
        sld_ids = self.prs.slides._sldIdLst
        for sld in list(sld_ids):
            self.prs.part.drop_rel(sld.get(qn("r:id")))
            sld_ids.remove(sld)

    # -- template layout helpers -------------------------------------------
    def _layout(self, kind):
        if not self.template:
            return self.prs.slide_layouts[6]   # blank: shows only the master's decoration
        wanted = {
            "title": ["title slide", "judul"],
            "closing": ["title slide", "closing", "end"],
            "section": ["section header", "section", "bagian"],
            "bullets": ["title and content", "content"],
            "agenda": ["title and content", "content"],
            "two-column": ["two content", "comparison"],
            "blank": ["blank", "kosong"],
        }.get(kind, ["title only", "judul saja"])
        layouts = list(self.prs.slide_layouts)
        for key in wanted:
            for lay in layouts:
                if key in lay.name.lower():
                    return lay
        for lay in layouts:
            if "title only" in lay.name.lower():
                return lay
        return layouts[min(5, len(layouts) - 1)]

    def _ph(self, slide, *types):
        for ph in slide.placeholders:
            if ph.placeholder_format.type in types:
                return ph
        return None

    def _clear_body_placeholders(self, slide):
        for ph in list(slide.placeholders):
            if ph.placeholder_format.type not in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE):
                ph._element.getparent().remove(ph._element)

    def _drop_unused_placeholders(self, slide):
        for ph in list(slide.placeholders):
            try:
                empty = ph.has_text_frame and not ph.text_frame.text.strip()
            except Exception:
                empty = False
            if empty and ph.placeholder_format.type not in (
                    PP_PLACEHOLDER.SLIDE_NUMBER, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.DATE):
                ph._element.getparent().remove(ph._element)

    # -- slide scaffolding -------------------------------------------------
    def _variant_for(self, s, kind):
        if not self.frame:
            return "default"
        vs = self.frame["variants"]
        if s.get("variant"):
            if s["variant"] not in vs:
                self.rep.warn(self._i, f"frame variant '{s['variant']}' not found; using default")
                return "default"
            return s["variant"]
        if kind == "section" and "section" in vs:
            return "section"
        if kind in HERO and "hero" in vs:
            return "hero"
        if kind in HERO and kind == "section" and "hero" in vs:
            return "hero"
        return "default"

    def new_slide(self, kind, title=None, dark=False):
        slide = self.prs.slides.add_slide(self._layout(kind))
        if self.frame:
            if self._variant != "default":
                fr.apply_to_slide(slide, self.frame["variants"][self._variant], self.W, self.H,
                                  self.frame["_base"], self.frame.get("reference"), self.footer,
                                  slide_no=self._i, warn=lambda m: self.rep.warn(self._i, m))
        elif not self.template:
            bg(slide, self.c["hero_bg"] if dark else self.c["bg"])
        if title is not None and kind not in ("title", "section", "closing", "quote", "image-full"):
            self.title(slide, title)
        return slide

    @property
    def dark(self):
        """Hero slides get the dark hero background only in theme mode."""
        return not self.frame and not self.template

    def hero_fg(self):
        return self.c["hero_text"] if self.dark else self.c["text"]

    def title(self, slide, title):
        if self.template:
            ph = self._ph(slide, PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
            if ph is not None:
                ph.text = str(title)
                return
        x, y, w, h = self.tbox
        st = self.tstyle
        if st.get("upper"):
            title = str(title).upper()
        max_pt = float(st.get("size_pt", 34))
        pt = fit_pt(title, w, h, max_pt, min(18, max_pt))
        align = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[st.get("align", "left")]
        anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}[
            st.get("anchor", "middle" if self.frame else "bottom")]
        text(slide, x, y, w, h, title, pt, st.get("color", self.c["text"]), st.get("font", self.f["heading"]),
             bold=st.get("bold", True), italic=st.get("italic", False), align=align, anchor=anchor)
        if st.get("accent_bar", not self.frame):
            bx = x if align == PP_ALIGN.LEFT else (x + w / 2 - 0.45 if align == PP_ALIGN.CENTER else x + w - 0.9)
            rect(slide, bx, y + h + 0.08, 0.9, 0.07, self.c["primary"])

    def body_box(self):
        return self.bbox

    def chrome(self, slide, n, dark=False):
        if self.template or self.frame:
            return       # templates and frames bring their own footer / numbering
        col = self.c["hero_text"] if dark else self.c["muted"]
        if self.footer:
            text(slide, M, self.H - 0.45, self.W / 2, 0.3, self.footer, 10, col, self.f["body"])
        if self.numbers:
            text(slide, self.W - M - 1, self.H - 0.45, 1, 0.3, str(n), 10, col, self.f["body"], align=PP_ALIGN.RIGHT)

    # -- layouts ----------------------------------------------------------
    # -- frame variants with text slots (measured from a design image) ------------
    def _slots(self):
        if not self.frame:
            return None
        v = self.frame["variants"].get(self._variant) or {}
        return v.get("slots") or None

    def _slot_text(self, slide, st, content, role):
        x, y = self.W * st["x"] / 100, self.H * st["y"] / 100
        w, h = self.W * st["w"] / 100, self.H * st["h"] / 100
        size = float(st.get("size_pt", 32))
        spacing = float(st.get("line_spacing", 1.0)) or 1.0
        pitch_pt = st.get("line_pitch_pt")
        if st.get("upper"):
            content = str(content).upper()
        pt = fit_pt(str(content).split("\n"), w, h / 0.92 * 0.98, size, max(10, size * 0.45),
                    spacing=max(1.0, spacing * 1.17), gap_pt=0)
        al = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[st.get("align", "left")]
        anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}[st.get("anchor", "top")]
        font = st.get("font") or (self.f["heading"] if role in ("title", "kicker") else self.f["body"])
        paras = str(content).split("\n")
        ul = st.get("underline", False)
        if pitch_pt:
            spacing = Pt(float(pitch_pt) * pt / size)       # exact line distance measured in the design
        tb = text(slide, x, y, w, h, paras, pt, st.get("color", self.c["text"]), font, bold=st.get("bold", role == "title"),
                  italic=st.get("italic", False), align=al, anchor=anchor, spacing=spacing,
                  underline=ul is True)
        tf = tb.text_frame
        if ul == "last":
            for r in tf.paragraphs[-1].runs:
                r.font.underline = True
        for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(tf, side, 0)
        return (x, y, w, h)

    def slotted(self, slide, s, kind):
        """Hero slides (title / section / closing) in a frame variant that has text slots."""
        slots = self._slots()
        if s.get("_slots") is not None:                  # frame-test: exact sample text per slot
            want = s["_slots"]
        elif kind == "title":
            meta = "  ·  ".join(x for x in (s.get("author"), s.get("date")) if x)
            want = {"kicker": s.get("kicker"), "title": s.get("title"), "subtitle": s.get("subtitle"), "meta": meta}
        elif kind == "section":
            want = {"kicker": s.get("kicker") or s.get("number"), "title": s.get("title"), "subtitle": s.get("subtitle"),
                    "meta": s.get("meta")}
        else:
            want = {"kicker": s.get("kicker"), "title": s.get("title", "Terima kasih"), "subtitle": s.get("subtitle"),
                    "meta": s.get("contact")}
        if s.get("image") and s.get("_slots") is None:
            self.rep.warn(self._i, "this design already has its own picture: the slide image was not used")
        last = None
        title_st = slots.get("title") or {}
        for role in ("kicker", "title", "subtitle", "meta"):
            content = want.get(role)
            if not content:
                continue
            st = slots.get(role)
            if not st:
                # the design has no place for this text: put it under what came before, same alignment
                base = slots.get("title") or next(iter(slots.values()))
                size = float(title_st.get("size_pt", 36)) * (0.45 if role == "subtitle" else 0.32 if role == "meta" else 0.5)
                ref = last or (base["x"] * self.W / 100, base["y"] * self.H / 100, base["w"] * self.W / 100,
                               base["h"] * self.H / 100)
                y_pct = 100 * (ref[1] + ref[3] + 0.12) / self.H
                h_lines = 2 if role == "subtitle" else 1
                st = {"x": 100 * ref[0] / self.W, "y": y_pct, "w": 100 * ref[2] / self.W,
                      "h": 100 * (size / 72 * 1.25 * h_lines) / self.H, "size_pt": size,
                      "color": title_st.get("color", self.c["text"]),
                      "align": title_st.get("align", "left"), "bold": False, "font": self.f["body"]}
                if role == "kicker":
                    st["y"] = title_st.get("y", 30) - st["h"] - 1
            last = self._slot_text(slide, st, content, role)
        return slide

    def s_title(self, s, i):
        slide = self.new_slide("title", dark=self.dark)
        if self._slots():
            return self.slotted(slide, s, "title")
        if self.template:
            t = self._ph(slide, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.TITLE)
            if t is not None:
                t.text = s.get("title", "")
            st = self._ph(slide, PP_PLACEHOLDER.SUBTITLE, PP_PLACEHOLDER.BODY)
            if st is not None and s.get("subtitle"):
                st.text = s["subtitle"]
            return slide
        fg = self.hero_fg()
        sx, sy, sw, sh = self.stage
        ix, iy, iw, ih = self.inner
        img = s.get("image")
        tw = iw
        if img:
            if self.frame:
                picture(slide, self._path(img), sx + sw * 0.56, sy, sw * 0.44, sh, rep=self.rep, idx=i, t=self.t)
                tw = sw * 0.56 - 0.4
            else:
                picture(slide, self._path(img), self.W * 0.55, 0, self.W * 0.45, self.H, rep=self.rep, idx=i, t=self.t)
                tw = self.W * 0.55 - M - 0.4
        st = self.tstyle
        if self.frame and self._variant != "default" and not self.on_band:
            # a cover designed in its own image: put the title exactly where that design has it
            tx, ty, tw2, th2 = self.tbox
            if img:
                tw2 = min(tw2, tw)
            size = float(st.get("size_pt", 40))
            pt = fit_pt(s.get("title", ""), tw2, th2 * 2.2, size, min(20, size))
            al = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[st.get("align", "left")]
            text(slide, tx, ty + th2 - th2 * 2.2 if pt < size else ty, tw2, th2 * 2.2 if pt < size else th2,
                 s.get("title", ""), pt, st.get("color", fg), st.get("font", self.f["heading"]),
                 bold=st.get("bold", True), align=al, anchor=MSO_ANCHOR.BOTTOM if pt < size else MSO_ANCHOR.MIDDLE)
            if s.get("subtitle"):
                text(slide, tx, ty + th2 + 0.1, tw2, 0.9, s["subtitle"], fit_pt(s["subtitle"], tw2, 0.9, 24, 13),
                     self.c["muted"], self.f["body"], align=al)
            if s.get("author") or s.get("date"):
                line = "  ·  ".join(x for x in (s.get("author"), s.get("date")) if x)
                text(slide, tx, ty + th2 + 1.05, tw2, 0.45, line, 14, self.c["muted"], self.f["body"], align=al)
            return slide
        hfont = st.get("font", self.f["heading"])
        tcol = st.get("color", fg) if self.frame and not self.on_band else fg
        if self.on_band:
            hfont = st.get("font", self.f["heading"])
        top = iy + ih * 0.28
        if not self.frame:
            rect(slide, ix, top - 0.25, 1.2, 0.09, self.c["accent"])
        big = float(st.get("size_pt", 36)) * 1.45 if self.frame else 54
        pt = fit_pt(s.get("title", ""), tw, ih * 0.32, big, 24)
        text(slide, ix, top, tw, ih * 0.32, s.get("title", ""), pt, tcol, hfont, bold=st.get("bold", True),
             anchor=MSO_ANCHOR.BOTTOM)
        if s.get("subtitle"):
            text(slide, ix, top + ih * 0.34, tw, ih * 0.16, s["subtitle"],
                 fit_pt(s["subtitle"], tw, ih * 0.16, 22, 13), fg if self.dark else self.c["muted"], self.f["body"])
        if s.get("author") or s.get("date"):
            line = "  ·  ".join(x for x in (s.get("author"), s.get("date")) if x)
            text(slide, ix, iy + ih - 0.55, tw, 0.4, line, 14, fg if self.dark else self.c["muted"], self.f["body"])
        return slide

    def s_section(self, s, i):
        slide = self.new_slide("section", dark=self.dark)
        if self._slots():
            return self.slotted(slide, s, "section")
        if self.template:
            t = self._ph(slide, PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
            if t is not None:
                t.text = s.get("title", "")
            b = self._ph(slide, PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.SUBTITLE)
            if b is not None and s.get("subtitle"):
                b.text = s["subtitle"]
            return slide
        fg = self.hero_fg()
        ix, iy, iw, ih = self.inner
        hfont = self.tstyle.get("font", self.f["heading"])
        if s.get("number"):
            text(slide, ix, iy + ih * 0.15, 4, ih * 0.28, str(s["number"]), min(96, ih * 0.28 * 72 * 0.8),
                 self.c["accent"] if self.dark else self.c["primary"], hfont, bold=True, anchor=MSO_ANCHOR.BOTTOM)
        tt = s.get("title", "")
        text(slide, ix, iy + ih * 0.45, iw, ih * 0.25, tt, fit_pt(tt, iw, ih * 0.25, 44, 22),
             self.tstyle.get("color", fg) if self.frame and not self.on_band else fg, hfont, bold=True)
        if s.get("subtitle"):
            text(slide, ix, iy + ih * 0.71, iw, ih * 0.14, s["subtitle"], 20,
                 fg if self.dark else self.c["muted"], self.f["body"])
        return slide

    def s_bullets(self, s, i):
        slide = self.new_slide("bullets", s.get("title", ""))
        x, y, w, h = self.body_box()
        if self.template:
            body = self._ph(slide, PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT)
            if body is not None:
                tf = body.text_frame
                first = True
                for it in s.get("bullets", []):
                    items = [(0, it.get("text", ""))] + [(1, x2) for x2 in it.get("sub", [])] \
                        if isinstance(it, dict) else [(0, it)]
                    for lvl, txt in items:
                        p = tf.paragraphs[0] if first else tf.add_paragraph()
                        first = False
                        p.text, p.level = str(txt), lvl
                return slide
        bullets_box(slide, x, y, w, h, s.get("bullets", []), self.t, rep=self.rep, idx=i)
        return slide

    def s_agenda(self, s, i):
        slide = self.new_slide("blank", s.get("title", "Agenda"))
        items = s.get("items", [])
        x, y, w, h = self.body_box()
        cols = 2 if len(items) > 5 else 1
        per = math.ceil(len(items) / cols) or 1
        cw = (w - 0.5 * (cols - 1)) / cols
        rh = min(0.95, h / per)
        d = min(0.62, rh * 0.75)
        for k, it in enumerate(items):
            col, row = divmod(k, per)
            cx, cy = x + col * (cw + 0.5), y + row * rh
            rect(slide, cx, cy + (rh - d) / 2, d, d, self.c["primary"], MSO_SHAPE.OVAL)
            text(slide, cx, cy + (rh - d) / 2, d, d, f"{k + 1:02d}", max(9, d * 26), on_color(self.c["primary"]),
                 self.f["heading"], bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            text(slide, cx + d + 0.25, cy, cw - d - 0.3, rh, it, fit_pt(it, cw - d - 0.3, rh, 22, 12),
                 self.c["text"], self.f["body"], anchor=MSO_ANCHOR.MIDDLE)
        return slide

    def _column(self, slide, x, y, w, h, col, i, header_color=None):
        cy = y
        if col.get("heading"):
            if header_color:
                rect(slide, x, y, w, 0.6, header_color)
                text(slide, x + 0.2, y, w - 0.4, 0.6, col["heading"], 20, on_color(header_color),
                     self.f["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
            else:
                text(slide, x, y, w, 0.6, col["heading"], 22, self.c["primary"], self.f["heading"], bold=True)
            cy += 0.8
        if col.get("image"):
            ih = (h - (cy - y)) * 0.55
            picture(slide, self._path(col["image"]), x, cy, w, ih, rep=self.rep, idx=i, t=self.t)
            cy += ih + 0.2
        if col.get("bullets"):
            bullets_box(slide, x + (0.15 if header_color else 0), cy, w - (0.3 if header_color else 0),
                        y + h - cy, col["bullets"], self.t, max_pt=20, rep=self.rep, idx=i)
        elif col.get("text"):
            text(slide, x, cy, w, y + h - cy, col["text"], fit_pt(col["text"], w, y + h - cy, 20, 12),
                 self.c["text"], self.f["body"])

    def s_two_column(self, s, i, comparison=False):
        slide = self.new_slide("blank" if comparison else "two-column", s.get("title", ""))
        x, y, w, h = self.body_box()
        gap = 0.6
        cw = (w - gap) / 2
        if comparison:
            rect(slide, x, y, cw, h, self.c["surface"])
            rect(slide, x + cw + gap, y, cw, h, self.c["surface"])
            self._column(slide, x, y, cw, h, s.get("left", {}), i, self.c["muted"])
            self._column(slide, x + cw + gap, y, cw, h, s.get("right", {}), i, self.c["primary"])
            rect(slide, x + cw + 0.05, y + h / 2 - 0.25, 0.5, 0.5, self.c["accent"], MSO_SHAPE.OVAL)
            text(slide, x + cw + 0.05, y + h / 2 - 0.25, 0.5, 0.5, "vs", 13, on_color(self.c["accent"]),
                 self.f["heading"], bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        else:
            if self.template:
                self._clear_body_placeholders(slide)
            self._column(slide, x, y, cw, h, s.get("left", {}), i)
            self._column(slide, x + cw + gap, y, cw, h, s.get("right", {}), i)
        return slide

    def s_image_side(self, s, i, side):
        if self.frame and self.on_band:
            slide = self.new_slide("blank", s.get("title", ""))
            x, y, w, h = self.bbox
            img_w = w * 0.48
            ix = x if side == "left" else x + w - img_w
            picture(slide, self._path(s.get("image", "")), ix, y, img_w, h, mode=s.get("fit", "cover"),
                    rep=self.rep, idx=i, t=self.t)
            tx = x + img_w + 0.4 if side == "left" else x
            tw = w - img_w - 0.4
            if s.get("bullets"):
                bullets_box(slide, tx, y, tw, h, s["bullets"], self.t, max_pt=22, rep=self.rep, idx=i)
            elif s.get("text"):
                text(slide, tx, y, tw, h, s["text"], fit_pt(s["text"], tw, h, 22, 12), self.c["text"], self.f["body"])
            if s.get("caption"):
                text(slide, ix + 0.2, y + h - 0.5, img_w - 0.4, 0.4, s["caption"], 10, "FFFFFF", self.f["body"])
            return slide
        slide = self.new_slide("blank", None)
        sx, sy, sw, sh = self.stage
        img_w = sw * 0.46
        ix = sx if side == "left" else sx + sw - img_w
        picture(slide, self._path(s.get("image", "")), ix, sy, img_w, sh, mode=s.get("fit", "cover"),
                rep=self.rep, idx=i, t=self.t)
        _, iy, _, ih = self.inner
        pad = 0.5 if self.frame else 0.6
        if self.frame:
            tx = sx + img_w + pad if side == "left" else sx
            tw = sw - img_w - pad
        else:
            tx = img_w + 0.6 if side == "left" else M
            tw = self.W - img_w - 0.6 - M
        tt = s.get("title", "")
        st = self.tstyle
        th = min(1.4, ih * 0.25)
        text(slide, tx, iy + 0.2, tw, th, tt, fit_pt(tt, tw, th, float(st.get("size_pt", 32)), 18),
             st.get("color", self.c["text"]), st.get("font", self.f["heading"]), bold=st.get("bold", True),
             anchor=MSO_ANCHOR.BOTTOM)
        by = iy + 0.2 + th + 0.15
        if not self.frame or st.get("accent_bar"):
            rect(slide, tx, by, 0.9, 0.07, self.c["primary"])
        by += 0.3
        bh = iy + ih - by - 0.2
        if s.get("bullets"):
            bullets_box(slide, tx, by, tw, bh, s["bullets"], self.t, max_pt=22, rep=self.rep, idx=i)
        elif s.get("text"):
            text(slide, tx, by, tw, bh, s["text"], fit_pt(s["text"], tw, bh, 22, 12), self.c["text"], self.f["body"])
        if s.get("caption"):
            text(slide, ix + 0.2, sy + sh - 0.55, img_w - 0.4, 0.4, s["caption"], 10, "FFFFFF", self.f["body"])
        return slide

    def s_image_full(self, s, i):
        slide = self.new_slide("blank", None)
        sx, sy, sw, sh = self.stage
        picture(slide, self._path(s.get("image", "")), sx, sy, sw, sh, rep=self.rep, idx=i, t=self.t)
        if s.get("title") or s.get("caption"):
            bh = min(1.9, sh * 0.3)
            band = rect(slide, sx, sy + sh - bh, sw, bh, "000000")
            _alpha(band, 55)
            mx = 0.5 if self.frame else M
            if s.get("title"):
                text(slide, sx + mx, sy + sh - bh + 0.15, sw - 2 * mx, bh * 0.5, s["title"],
                     fit_pt(s["title"], sw - 2 * mx, bh * 0.5, 34, 16), "FFFFFF", self.f["heading"],
                     bold=True, anchor=MSO_ANCHOR.BOTTOM)
            if s.get("caption"):
                text(slide, sx + mx, sy + sh - bh * 0.42, sw - 2 * mx, bh * 0.3, s["caption"], 14, "EEEEEE", self.f["body"])
        return slide

    def s_quote(self, s, i):
        slide = self.new_slide("blank", None)
        ix, iy, iw, ih = self.inner
        q = s.get("quote", "")
        mark = min(160, ih * 0.3 * 72)
        text(slide, ix, iy, 2, ih * 0.3, "“", mark, self.c["primary"], "Georgia", bold=True)
        text(slide, ix + 0.9, iy + ih * 0.22, iw - 1.8, ih * 0.5, q, fit_pt(q, iw - 1.8, ih * 0.5, 36, 16),
             self.c["text"], self.tstyle.get("font", self.f["heading"]), italic=True, anchor=MSO_ANCHOR.MIDDLE)
        if s.get("author"):
            text(slide, ix + 0.9, iy + ih * 0.76, iw - 1.8, 0.6, "— " + s["author"], 18, self.c["muted"], self.f["body"])
        return slide

    def s_stats(self, s, i):
        slide = self.new_slide("blank", s.get("title", ""))
        stats = s.get("stats", [])[:4]
        if len(s.get("stats", [])) > 4:
            self.rep.warn(i, "stats shows at most 4 items")
        x, y, w, h = self.body_box()
        n = max(1, len(stats))
        cw = (w - 0.4 * (n - 1)) / n
        palette = [self.c["primary"], self.c["accent"], self.c["accent2"], self.c["primary"]]
        ch = h - 0.4
        for k, st in enumerate(stats):
            cx = x + k * (cw + 0.4)
            rect(slide, cx, y + 0.2, cw, ch, self.c["surface"])
            rect(slide, cx, y + 0.2, cw, 0.09, palette[k])
            val = str(st.get("value", ""))
            vh = ch * 0.42
            one_line = (cw - 0.5) * 72 / max(1, len(val) * 0.64)     # a number must stay on one line
            text(slide, cx + 0.2, y + 0.4, cw - 0.4, vh, val,
                 max(14, min(fit_pt(val, cw - 0.4, vh, 66, 24, spacing=1.0), one_line)),
                 palette[k], self.f["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
            lab = st.get("label", "")
            lh = ch - vh - 0.5
            text(slide, cx + 0.2, y + 0.5 + vh, cw - 0.4, lh, lab, fit_pt(lab, cw - 0.4, lh, 18, 11),
                 self.c["text"], self.f["body"])
        if s.get("caption"):
            text(slide, x, y + h - 0.15, w, 0.35, s["caption"], 11, self.c["muted"], self.f["body"])
        return slide

    def s_chart(self, s, i):
        slide = self.new_slide("blank", s.get("title", ""))
        x, y, w, h = self.body_box()
        ch = s.get("chart", {})
        kinds = {
            "column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
            "stacked": XL_CHART_TYPE.COLUMN_STACKED, "line": XL_CHART_TYPE.LINE_MARKERS,
            "pie": XL_CHART_TYPE.PIE, "doughnut": XL_CHART_TYPE.DOUGHNUT, "area": XL_CHART_TYPE.AREA,
        }
        kind = ch.get("type", "column")
        if kind not in kinds:
            self.rep.err(i, f"chart.type must be one of {sorted(kinds)}")
            return slide
        cats, series = ch.get("categories", []), ch.get("series", [])
        if not cats or not series:
            self.rep.err(i, "chart needs categories and series")
            return slide
        data = CategoryChartData()
        data.categories = cats
        for se in series:
            vals = se.get("values", [])
            if len(vals) != len(cats):
                self.rep.err(i, f"series '{se.get('name')}' has {len(vals)} values for {len(cats)} categories")
                return slide
            data.add_series(se.get("name", ""), vals)
        side = s.get("bullets") or s.get("text")
        cap_h = 0.35 if s.get("caption") else 0
        cw = w * 0.62 if side else w
        gf = slide.shapes.add_chart(kinds[kind], Inches(x), Inches(y), Inches(cw), Inches(h - cap_h), data)
        chart = gf.chart
        palette = [self.c["primary"], self.c["accent"], self.c["accent2"], self.c["muted"], self.c["text"]]
        chart.has_title = False
        chart.font.size = Pt(12)
        chart.font.name = self.f["body"]
        chart.font.color.rgb = rgb(self.c["text"])
        if kind in ("pie", "doughnut"):
            pts = chart.plots[0].series[0].points
            for k in range(len(cats)):
                pts[k].format.fill.solid()
                pts[k].format.fill.fore_color.rgb = rgb(palette[k] if k < 3 else _shade(palette[k % 3], k))
            chart.has_legend = True
            chart.legend.position = XL_LEGEND_POSITION.RIGHT
            chart.legend.include_in_layout = False
            chart.plots[0].has_data_labels = True
            dl = chart.plots[0].data_labels
            dl.show_percentage, dl.show_value = True, False
            dl.number_format, dl.number_format_is_linked = "0%", False
            dl.font.size, dl.font.bold = Pt(14), True
            dl.font.color.rgb = rgb("FFFFFF")
        else:
            for k, se in enumerate(chart.plots[0].series):
                col = rgb(palette[k % len(palette)])
                if kind == "line":
                    se.format.line.color.rgb = col
                    se.format.line.width = Pt(3)
                    se.smooth = False
                else:
                    se.format.fill.solid()
                    se.format.fill.fore_color.rgb = col
            chart.has_legend = len(series) > 1
            if chart.has_legend:
                chart.legend.position = XL_LEGEND_POSITION.TOP
                chart.legend.include_in_layout = False
            if ch.get("data_labels", len(cats) * len(series) <= 12):
                chart.plots[0].has_data_labels = True
                chart.plots[0].data_labels.font.size = Pt(11)
            va = chart.value_axis
            va.has_major_gridlines = True
            va.major_gridlines.format.line.color.rgb = rgb(self.c["surface"])
            va.format.line.fill.background()
            va.tick_labels.font.color.rgb = rgb(self.c["muted"])
            chart.category_axis.tick_labels.font.color.rgb = rgb(self.c["text"])
            chart.category_axis.format.line.color.rgb = rgb(self.c["muted"])
        if side:
            sx = x + cw + 0.4
            if s.get("bullets"):
                bullets_box(slide, sx, y + 0.2, w - cw - 0.4, h - 0.4, s["bullets"], self.t, max_pt=20,
                            rep=self.rep, idx=i)
            else:
                text(slide, sx, y + 0.2, w - cw - 0.4, h - 0.4, s["text"],
                     fit_pt(s["text"], w - cw - 0.4, h - 0.4, 20, 12), self.c["text"], self.f["body"])
        if s.get("caption"):
            text(slide, x, y + h - cap_h, w, cap_h, s["caption"], 10, self.c["muted"], self.f["body"])
        return slide

    def s_table(self, s, i):
        slide = self.new_slide("blank", s.get("title", ""))
        cols, rows = s.get("columns", []), s.get("rows", [])
        if not cols:
            self.rep.err(i, "table needs columns")
            return slide
        if len(rows) > 8:
            self.rep.warn(i, f"{len(rows)} table rows; keep ≤ 8 or split the slide")
        x, y, w, h = self.body_box()
        rh = min(0.6, h / (len(rows) + 1))
        gf = slide.shapes.add_table(len(rows) + 1, len(cols), Inches(x), Inches(y), Inches(w), Inches(rh * (len(rows) + 1)))
        tbl = gf.table
        tblPr = gf._element.graphic.graphicData.tbl.tblPr
        style = tblPr.find(qn("a:tableStyleId"))
        if style is not None:
            style.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"
        size = 14 if len(rows) <= 6 else 12
        for r in range(len(rows) + 1):
            for cidx in range(len(cols)):
                cell = tbl.cell(r, cidx)
                val = cols[cidx] if r == 0 else (rows[r - 1][cidx] if cidx < len(rows[r - 1]) else "")
                cell.text = str(val)
                cell.fill.solid()
                if r == 0:
                    cell.fill.fore_color.rgb = rgb(self.c["primary"])
                    fg, bold = on_color(self.c["primary"]), True
                else:
                    cell.fill.fore_color.rgb = rgb(self.c["surface"] if r % 2 else self.c["bg"])
                    fg, bold = self.c["text"], False
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                for p in cell.text_frame.paragraphs:
                    for run in p.runs:
                        run.font.size, run.font.bold, run.font.name = Pt(size), bold, self.f["body"]
                        run.font.color.rgb = rgb(fg)
        return slide

    def s_timeline(self, s, i):
        slide = self.new_slide("blank", s.get("title", ""))
        items = s.get("items", [])
        if len(items) > 6:
            self.rep.warn(i, "timeline shows at most 6 items; split it")
            items = items[:6]
        x, y, w, h = self.body_box()
        n = max(1, len(items))
        ly = y + min(1.3, h * 0.3)
        rect(slide, x, ly, w, 0.05, self.c["muted"])
        cw = w / n
        for k, it in enumerate(items):
            cx = x + k * cw + cw / 2
            col = [self.c["primary"], self.c["accent"], self.c["accent2"]][k % 3]
            rect(slide, cx - 0.18, ly - 0.16, 0.36, 0.36, col, MSO_SHAPE.OVAL)
            d = str(it.get("date", ""))
            text(slide, cx - cw / 2 + 0.1, y, cw - 0.2, ly - y - 0.3, d, fit_pt(d, cw - 0.2, ly - y - 0.3, 22, 12), col,
                 self.f["heading"], bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.BOTTOM)
            tt = it.get("title", "")
            text(slide, cx - cw / 2 + 0.1, ly + 0.45, cw - 0.2, 0.8, tt, fit_pt(tt, cw - 0.2, 0.8, 18, 11),
                 self.c["text"], self.f["heading"], bold=True, align=PP_ALIGN.CENTER)
            body = it.get("text", "")
            if body:
                bh = y + h - (ly + 1.3)
                text(slide, cx - cw / 2 + 0.1, ly + 1.3, cw - 0.2, bh, body, fit_pt(body, cw - 0.2, bh, 15, 10),
                     self.c["muted"], self.f["body"], align=PP_ALIGN.CENTER)
        return slide

    def s_process(self, s, i):
        slide = self.new_slide("blank", s.get("title", ""))
        steps = s.get("steps", s.get("items", []))[:6]
        x, y, w, h = self.body_box()
        n = max(1, len(steps))
        cw = (w + 0.25 * (n - 1)) / n
        bh = min(1.2, h * 0.3)
        for k, st in enumerate(steps):
            st = st if isinstance(st, dict) else {"title": st}
            cx = x + k * (cw - 0.25)
            col = [self.c["primary"], self.c["accent"], self.c["accent2"]][k % 3]
            shape = MSO_SHAPE.PENTAGON if k == 0 else MSO_SHAPE.CHEVRON
            rect(slide, cx, y + 0.2, cw, bh, col, shape)
            text(slide, cx + 0.45, y + 0.2, cw - 0.8, bh, st.get("title", ""),
                 fit_pt(st.get("title", ""), cw - 0.8, bh - 0.1, 18, 10), on_color(col), self.f["heading"],
                 bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            if st.get("text"):
                th = h - bh - 0.6
                text(slide, cx + 0.15, y + bh + 0.5, cw - 0.5, th, st["text"], fit_pt(st["text"], cw - 0.5, th, 16, 10),
                     self.c["text"], self.f["body"], align=PP_ALIGN.CENTER)
        return slide

    def s_cards(self, s, i):
        slide = self.new_slide("blank", s.get("title", ""))
        items = s.get("items", [])
        if len(items) > 6:
            self.rep.warn(i, "cards shows at most 6 items")
            items = items[:6]
        x, y, w, h = self.body_box()
        n = max(1, len(items))
        cols = n if n <= 3 else (2 if n == 4 else 3)
        rows = math.ceil(n / cols)
        gap = 0.35
        cw, chh = (w - gap * (cols - 1)) / cols, (h - gap * (rows - 1)) / rows
        palette = [self.c["primary"], self.c["accent"], self.c["accent2"]]
        for k, it in enumerate(items):
            r, cidx = divmod(k, cols)
            cx, cy = x + cidx * (cw + gap), y + r * (chh + gap)
            rect(slide, cx, cy, cw, chh, self.c["surface"], MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06)
            col = palette[k % 3]
            top = cy + 0.3
            if it.get("image"):
                ih = chh * 0.4
                picture(slide, self._path(it["image"]), cx + 0.25, top, cw - 0.5, ih, rep=self.rep, idx=i, t=self.t)
                top += ih + 0.15
            else:
                badge = it.get("icon") or f"{k + 1}"
                rect(slide, cx + 0.3, top, 0.6, 0.6, col, MSO_SHAPE.OVAL)
                text(slide, cx + 0.3, top, 0.6, 0.6, badge, 16, on_color(col), self.f["heading"], bold=True,
                     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
                top += 0.8
            tt = it.get("title", "")
            text(slide, cx + 0.3, top, cw - 0.6, 0.6, tt, fit_pt(tt, cw - 0.6, 0.6, 20, 12),
                 self.c["text"], self.f["heading"], bold=True)
            body = it.get("text", "")
            bh = cy + chh - (top + 0.65) - 0.2
            if body and bh > 0.2:
                text(slide, cx + 0.3, top + 0.65, cw - 0.6, bh, body, fit_pt(body, cw - 0.6, bh, 16, 10),
                     self.c["muted"], self.f["body"])
            elif body:
                self.rep.warn(i, "card text has no room; shorten titles/text or use fewer cards")
        return slide

    def s_closing(self, s, i):
        slide = self.new_slide("closing", dark=self.dark)
        if self._slots():
            return self.slotted(slide, s, "closing")
        if self.template:
            t = self._ph(slide, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.TITLE)
            if t is not None:
                t.text = s.get("title", "Terima kasih")
            st = self._ph(slide, PP_PLACEHOLDER.SUBTITLE, PP_PLACEHOLDER.BODY)
            if st is not None:
                st.text = "\n".join(x for x in (s.get("subtitle"), s.get("contact")) if x)
            return slide
        fg = self.hero_fg()
        ix, iy, iw, ih = self.inner
        hfont = self.tstyle.get("font", self.f["heading"])
        tcol = self.tstyle.get("color", fg) if self.frame and not self.on_band else fg
        tt = s.get("title", "Terima kasih")
        text(slide, ix, iy + ih * 0.25, iw, ih * 0.25, tt, fit_pt(tt, iw, ih * 0.25, 54, 24), tcol, hfont,
             bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        rect(slide, ix + iw / 2 - 0.6, iy + ih * 0.52, 1.2, 0.08, self.c["accent"] if self.dark else self.c["primary"])
        sub_col = fg if self.dark else self.c["muted"]
        if s.get("subtitle"):
            text(slide, ix, iy + ih * 0.57, iw, ih * 0.12, s["subtitle"], 22, sub_col, self.f["body"], align=PP_ALIGN.CENTER)
        if s.get("contact"):
            text(slide, ix, iy + ih * 0.7, iw, ih * 0.12, s["contact"], 16, sub_col, self.f["body"], align=PP_ALIGN.CENTER)
        return slide

    # -- driver -----------------------------------------------------------
    def build(self):
        slides = self.spec.get("slides", [])
        if not slides:
            self.rep.err(0, "spec has no slides")
        for i, s in enumerate(slides, 1):
            self._i = i
            kind = s.get("layout", "bullets")
            if kind not in LAYOUTS:
                self.rep.err(i, f"unknown layout '{kind}'. Use one of: {', '.join(LAYOUTS)}")
                continue
            t = s.get("title", "")
            if t and len(t) > 90:
                self.rep.warn(i, "title is long; aim for ≤ 10 words")
            self._variant = self._variant_for(s, kind)
            if self.frame:
                self.t = self._variant_theme(self._variant)
                self.c, self.f = self.t["colors"], self.t["fonts"]
                self._geometry(self._variant)
            fn = {
                "title": self.s_title, "section": self.s_section, "agenda": self.s_agenda,
                "bullets": self.s_bullets, "quote": self.s_quote, "stats": self.s_stats,
                "chart": self.s_chart, "table": self.s_table, "timeline": self.s_timeline,
                "process": self.s_process, "cards": self.s_cards, "closing": self.s_closing,
                "image-full": self.s_image_full,
            }.get(kind)
            if kind == "two-column":
                slide = self.s_two_column(s, i)
            elif kind == "comparison":
                slide = self.s_two_column(s, i, comparison=True)
            elif kind in ("image-left", "image-right"):
                slide = self.s_image_side(s, i, kind.split("-")[1])
            else:
                slide = fn(s, i)
            if slide is None:
                continue
            notes(slide, s)
            if self.template:
                self._drop_unused_placeholders(slide)
            self.chrome(slide, i, dark=self.dark and kind in HERO)
        return self.prs


def build(spec_path, out_path):
    spec_path = Path(spec_path)
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"ERROR spec.json is not valid JSON: {e}")
    rep = Report()
    if spec.get("template") or spec.get("frame"):
        b = Builder(spec, spec_path.parent, rep)
    else:
        from .design import Design          # theme mode: the ready-made designs
        b = Design(spec, spec_path.parent, rep)
    prs = b.build()
    meta = spec.get("meta") or {}
    cp = prs.core_properties
    cp.title = meta.get("title") or next((s.get("title") for s in spec.get("slides", []) if s.get("title")), "")
    if meta.get("author"):
        cp.author = meta["author"]
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    for line in rep.errors + rep.warnings:
        print(line)
    print(f"{'FAILED with errors' if rep.errors else 'OK'}: {out} ({len(prs.slides)} slides, "
          f"{len(rep.warnings)} warnings)")
    return 1 if rep.errors else 0
