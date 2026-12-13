"""The design system used in theme mode: ready-made designs that look finished with any content.

Rules every layout follows:
- one grid: 0.75 in side margins, the title always starts at the same place, the footer sits on one line;
- text is measured with the real font before it is drawn, line height is set exactly, so nothing overflows
  and blocks can be sized to their content;
- body text never goes below 14 pt (captions 11 pt); when content does not fit, the builder warns;
- a content block that does not fill the page is lifted towards the optical centre instead of leaving
  half the slide empty, and boxes in a row share one height;
- one colour family per design: primary, its tints, one accent used sparingly.
"""
from __future__ import annotations

import math
import re

from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from . import frame as fr
from . import measure as ms
from .build import HERO, Builder, bg, luminance, picture, rgb

LINE = ms.LINE
ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}
ANCHOR = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}
LOOK = {"cover": "full", "card": "fill", "radius": 0.12, "marker": "dot", "title_pt": 30}


def mix(a, b, t):
    """Colour a moved t of the way towards b (hex strings)."""
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "%02X%02X%02X" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def on(color):
    return "FFFFFF" if luminance(color) < 0.42 else "111111"


def heavy(font):
    return any(w in str(font).lower() for w in ("demi", "bold", "black", "heavy"))


def plain(s):
    return str(s).replace("**", "")


def labelled(s):
    """'Label: rest' -> '**Label:** rest' when the label is short (makes scanning lists easier)."""
    s = str(s)
    if "**" in s:
        return s
    m = re.match(r"^([^:\n]{1,38}):\s+(.+)$", s, re.S)
    if m and len(m.group(1).split()) <= 5 and not m.group(1).strip().isdigit():
        return f"**{m.group(1)}:** {m.group(2)}"
    return s


class Design(Builder):
    MX, TOP, BOTTOM = 0.75, 0.55, 6.72

    def __init__(self, spec, base_dir, rep):
        super().__init__(spec, base_dir, rep)
        self.look = {**LOOK, **(self.t.get("look") or {})}
        c = self.c
        self.soft = mix(c["primary"], c["bg"], 0.86)
        self.line = c.get("line") or mix(c["text"], c["bg"], 0.86)
        self.hero_muted = mix(c["hero_text"], c["hero_bg"], 0.32)
        self.hero_line = mix(c["hero_text"], c["hero_bg"], 0.82)
        self.total = len(spec.get("slides", []))
        self.n_sections = sum(1 for x in spec.get("slides", []) if x.get("layout") == "section")
        self.section = ""
        self.sections = 0
        self._kind = ""

    # ------------------------------------------------------------- drawing
    def tx(self, slide, x, y, w, h, paras, size, color, font=None, bold=False, align="l", anchor="t",
           line=LINE, upper=False, after=0.0, tracking=None, italic=False):
        """Text box with exact line height; paras: str or list of str with optional **bold** parts."""
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(max(w, 0.1)), Inches(max(h, 0.1)))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.vertical_anchor = ANCHOR[anchor]
        for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(tf, side, 0)
        font = font or self.f["body"]
        if heavy(font):
            bold = False        # the face is already bold: no synthetic bold on top
        for k, ptxt in enumerate(paras if isinstance(paras, list) else [paras]):
            p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
            p.alignment = ALIGN[align]
            p.line_spacing = Pt(size * line)
            p.space_before = Pt(0)
            p.space_after = Pt(after)
            ptxt = str(ptxt).upper() if upper else str(ptxt)
            for j, part in enumerate(ptxt.split("**")):
                if not part:
                    continue
                r = p.add_run()
                r.text = part
                f = r.font
                f.size, f.name, f.italic = Pt(size), font, italic
                f.bold = bold or (j % 2 == 1 and not heavy(font))
                f.color.rgb = rgb(color)
                if tracking:
                    r.font._rPr.set("spc", str(int(tracking)))
        return tb

    def shape(self, slide, x, y, w, h, fill=None, line=None, radius=0.0, kind=None, line_w=1.0, alpha=None):
        if kind is None:
            kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0.005 else MSO_SHAPE.RECTANGLE
        s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(max(w, 0.01)), Inches(max(h, 0.01)))
        if fill:
            s.fill.solid()
            s.fill.fore_color.rgb = rgb(fill)
            if alpha is not None:
                clr = s.fill._xPr.find(qn("a:solidFill"))[0]
                clr.append(clr.makeelement(qn("a:alpha"), {"val": str(int(alpha * 1000))}))
        else:
            s.fill.background()
        if line:
            s.line.color.rgb = rgb(line)
            s.line.width = Pt(line_w)
        else:
            s.line.fill.background()
        fr.no_style(s)
        if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
            s.adjustments[0] = min(0.5, radius / max(0.01, min(w, h)))
        if s.has_text_frame:
            s.text_frame.text = ""
        return s

    def card(self, slide, x, y, w, h, fill=None):
        st, r = self.look["card"], float(self.look["radius"])
        if st == "outline":
            return self.shape(slide, x, y, w, h, fill=fill or self.c["bg"], line=self.line, radius=r, line_w=1.0)
        s = self.shape(slide, x, y, w, h, fill=fill or self.c["surface"], radius=r)
        if st == "bar":
            self.shape(slide, x, y, w, 0.06, fill=self.c["primary"])
        return s

    def marker(self, slide, x, y_mid, pt, color, kind=None, k=0):
        kind = kind or self.look["marker"]
        d = pt * 0.30 / 72
        if kind == "square":
            self.shape(slide, x, y_mid - d / 2, d, d, fill=color)
        elif kind == "dash":
            self.shape(slide, x, y_mid - 0.015, pt * 0.55 / 72, 0.03, fill=color)
        else:
            self.shape(slide, x, y_mid - d / 2, d, d, fill=color, kind=MSO_SHAPE.OVAL)

    def gradient(self, slide, x, y, w, h, color, a0, a1, angle=90):
        """Rectangle filled with one colour going from alpha a0 (top) to a1 (bottom), in percent."""
        s = self.shape(slide, x, y, w, h, fill=color)
        spPr = s.fill._xPr
        old = spPr.find(qn("a:solidFill"))
        hexc = color.lstrip("#")
        grad = spPr.makeelement(qn("a:gradFill"), {"rotWithShape": "1"})
        lst = grad.makeelement(qn("a:gsLst"), {})
        for pos, a in ((0, a0), (100000, a1)):
            gs = lst.makeelement(qn("a:gs"), {"pos": str(pos)})
            c = gs.makeelement(qn("a:srgbClr"), {"val": hexc})
            c.append(c.makeelement(qn("a:alpha"), {"val": str(int(a * 1000))}))
            gs.append(c)
            lst.append(gs)
        grad.append(lst)
        grad.append(grad.makeelement(qn("a:lin"), {"ang": str(int(angle * 60000)), "scaled": "0"}))
        old.addprevious(grad)
        spPr.remove(old)
        return s

    # ------------------------------------------------------------- page frame
    def page(self, kind, dark=False):
        self._kind = kind
        slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        bg(slide, self.c["hero_bg"] if dark else self.c["bg"])
        return slide

    def header(self, slide, s, x=None, w=None):
        """Kicker + title at the fixed top position; returns where content may start."""
        x = self.MX if x is None else x
        w = (self.W - 2 * self.MX) if w is None else w
        kicker = s.get("kicker") or (self.section if self.n_sections >= 2 else "")
        y = self.TOP
        if kicker:
            self.tx(slide, x, y, w, 0.25, plain(kicker), 11, self.c["primary"], bold=True, upper=True, tracking=120)
            y += 0.34
        title = plain(s.get("title", ""))
        tmax = float(self.look.get("title_pt", 30))
        hf = self.f["heading"]
        pt = ms.fit(title, w, tmax * 2.5 * LINE / 72, tmax, 22, hf, True, max_lines=2, line=1.12)
        if ms.lines(title, w, pt, hf, True) > 2:
            self.rep.warn(self._i, "title needs more than two lines; shorten it")
        h = ms.height(title, w, pt, hf, True, line=1.12)
        self.tx(slide, x, y, w, h + 0.05, title, pt, self.c["text"], font=hf, bold=True, line=1.12)
        return y + h + 0.42

    def area(self, top):
        return self.MX, top, self.W - 2 * self.MX, self.BOTTOM - top

    def lift(self, y, h, need):
        """Top of a block of height need inside (y, h): optically centred, never lower than needed."""
        slack = h - need
        if slack <= 0:
            if slack < -0.05:
                self.rep.warn(self._i, "content is taller than the slide; shorten it or split the slide")
            return y
        return y + slack * 0.42

    def grow(self, need, h, frac=0.62):
        """Boxes in a short slide still take a good part of the page."""
        return max(need, min(h, frac * h))

    def chrome(self, slide, n, dark=False):
        if self._kind in HERO or self._kind == "image-full":
            return
        col = self.c["muted"]
        if self.footer:
            self.tx(slide, self.MX, 7.02, self.W * 0.6, 0.22, self.footer, 9.5, col)
        if self.numbers:
            self.tx(slide, self.W - self.MX - 1.2, 7.02, 1.2, 0.22, f"{n:02d} / {self.total:02d}", 9.5, col, align="r")

    # ------------------------------------------------------------- bullets
    def _flat(self, items):
        out = []
        for it in items or []:
            if isinstance(it, dict):
                out.append((0, labelled(it.get("text", ""))))
                out += [(1, labelled(x)) for x in it.get("sub", []) or []]
            else:
                out.append((0, labelled(it)))
        return out

    def _list_h(self, flat, w, pt):
        ind, sub_ind = pt * 1.15 / 72, pt * 2.2 / 72
        h = 0.0
        for k, (lvl, t) in enumerate(flat):
            size = pt if lvl == 0 else max(13, pt - 3)
            tw = (w - ind) if lvl == 0 else (w - sub_ind)
            h += ms.height(plain(t), tw * 0.97, size, self.f["body"])
            if k < len(flat) - 1:
                nxt = flat[k + 1][0]
                h += (pt * 0.62 if nxt == 0 else pt * 0.25) / 72
        return h

    def bullets_fit(self, items, w, h, max_pt=26, min_pt=14):
        flat = self._flat(items)
        pt = max_pt
        while pt > min_pt and self._list_h(flat, w, pt) > h:
            pt -= 1
        return flat, pt, self._list_h(flat, w, pt)

    def draw_list(self, slide, x, y, w, flat, pt, color=None, marker_color=None):
        ind, sub_ind = pt * 1.15 / 72, pt * 2.2 / 72
        color = color or self.c["text"]
        for k, (lvl, t) in enumerate(flat):
            size = pt if lvl == 0 else max(13, pt - 3)
            tw = (w - ind) if lvl == 0 else (w - sub_ind)
            hh = ms.height(plain(t), tw * 0.97, size, self.f["body"])
            first_mid = y + size * LINE / 72 / 2
            if lvl == 0:
                self.marker(slide, x, first_mid, size, marker_color or self.c["primary"])
                self.tx(slide, x + ind, y, tw, hh + 0.02, t, size, color)
            else:
                self.marker(slide, x + ind, first_mid, size, self.c["muted"], kind="dash")
                self.tx(slide, x + sub_ind, y, tw, hh + 0.02, t, size, self.c["muted"])
            y += hh
            if k < len(flat) - 1:
                y += (pt * 0.62 if flat[k + 1][0] == 0 else pt * 0.25) / 72
        return y

    # ------------------------------------------------------------- hero slides
    def _decor(self, slide, side="right", scale=1.0):
        """Two quiet circles in the hero colours: depth without a picture."""
        c = self.c
        d = 6.6 * scale
        x = self.W - d * 0.62 if side == "right" else -d * 0.38
        self.shape(slide, x, -d * 0.18, d, d, fill=mix(c["primary"], c["hero_bg"], 0.55), kind=MSO_SHAPE.OVAL)
        d2 = d * 1.32
        self.shape(slide, x - (d2 - d) / 2, -d * 0.18 - (d2 - d) / 2, d2, d2, line=self.hero_line,
                   kind=MSO_SHAPE.OVAL, line_w=1.0)
        self.shape(slide, x + d * 0.08, d * 0.9, 0.28 * scale, 0.28 * scale, fill=c["accent"], kind=MSO_SHAPE.OVAL)

    def _hero_text(self, slide, x, w, top, bottom, kicker, title, subtitle, meta, fg, fg2, line_c,
                   big=52, small=30, align="l"):
        hf = self.f["heading"]
        y = top
        if kicker:
            self.tx(slide, x, y, w, 0.28, plain(kicker), 12, self.c["accent"], bold=True, upper=True,
                    tracking=150, align=align)
            y += 0.5
        room = (bottom - 1.2) - y - (0.9 if subtitle else 0)
        pt = ms.fit(plain(title), w, room, big, small, hf, True, max_lines=4, line=1.06)
        th = ms.height(plain(title), w, pt, hf, True, line=1.06)
        self.tx(slide, x, y, w, th + 0.1, plain(title), pt, fg, font=hf, bold=True, line=1.06, align=align)
        y += th + 0.3
        if subtitle:
            spt = ms.fit(plain(subtitle), w, 1.0, 20, 14, self.f["body"])
            sh = ms.height(plain(subtitle), w, spt, self.f["body"], line=1.3)
            self.tx(slide, x, y, w, sh + 0.05, plain(subtitle), spt, fg2, line=1.3, align=align)
        if meta:
            self.shape(slide, x, bottom - 0.62, w if align == "l" else w, 0.012, fill=line_c)
            self.tx(slide, x, bottom - 0.45, w, 0.3, meta, 13, fg2, align=align)

    def s_title(self, s, i):
        cover, c = self.look["cover"], self.c
        meta = "   ·   ".join(x for x in (s.get("author"), s.get("date")) if x)
        img = s.get("image")
        args = (s.get("kicker"), s.get("title", ""), s.get("subtitle"), meta)
        if cover == "paper":
            slide = self.page("title")
            self.shape(slide, 0, 0, self.W, 0.1, fill=c["primary"])
            w = self.W * 0.56 - self.MX if img else self.W - 2 * self.MX - 1.5
            if img:
                picture(slide, self._path(img), self.W * 0.6, 0.85, self.W * 0.4 - self.MX, self.H - 1.7,
                        rep=self.rep, idx=i, t=self.t)
            self._hero_text(slide, self.MX, w, 1.25, self.H - 0.55, *args, c["text"], c["muted"], self.line,
                            big=56, small=30)
            self.shape(slide, self.MX, 1.0, 0.9, 0.07, fill=c["accent"])
            return slide
        slide = self.page("title", dark=True)
        if cover == "band":
            pw = self.W * 0.6
            if img:
                picture(slide, self._path(img), pw, 0, self.W - pw, self.H, rep=self.rep, idx=i, t=self.t)
            else:
                self.shape(slide, pw, 0, self.W - pw, self.H, fill=c["bg"])
                for r in range(6):
                    for q in range(5):
                        self.shape(slide, pw + 0.75 + q * 0.42, 0.85 + r * 0.42, 0.07, 0.07,
                                   fill=mix(c["primary"], c["bg"], 0.55), kind=MSO_SHAPE.OVAL)
                d = 4.4
                self.shape(slide, self.W - d * 0.7, self.H - d * 0.62, d, d, fill=self.soft, kind=MSO_SHAPE.OVAL)
                self.shape(slide, self.W - d * 0.7 - 0.6, self.H - d * 0.62 - 0.6, d + 1.2, d + 1.2,
                           line=mix(c["primary"], c["bg"], 0.7), kind=MSO_SHAPE.OVAL)
            self.shape(slide, pw - 0.12, 0, 0.12, self.H, fill=c["accent"])
            self._hero_text(slide, self.MX, pw - self.MX - 0.8, 1.2, self.H - 0.55, *args, c["hero_text"],
                            self.hero_muted, self.hero_line, big=46, small=28)
            return slide
        # full
        if img:
            picture(slide, self._path(img), self.W * 0.58, 0, self.W * 0.42, self.H, rep=self.rep, idx=i, t=self.t)
            w = self.W * 0.58 - self.MX - 0.6
        else:
            self._decor(slide)
            w = self.W * 0.64 - self.MX
        self._hero_text(slide, self.MX, w, 1.25, self.H - 0.55, *args, c["hero_text"], self.hero_muted,
                        self.hero_line, big=52, small=30)
        return slide

    def s_section(self, s, i):
        c = self.c
        self.sections += 1
        self.section = plain(s.get("title", ""))
        num = str(s.get("number") or f"{self.sections:02d}")
        paper = self.look["cover"] == "paper"
        slide = self.page("section", dark=not paper)
        fg = c["text"] if paper else c["hero_text"]
        fg2 = c["muted"] if paper else self.hero_muted
        if not paper:
            self._decor(slide, scale=0.85)
        else:
            self.shape(slide, 0, 0, self.W, 0.1, fill=c["primary"])
        hf = self.f["heading"]
        self.tx(slide, self.MX, 1.3, 5, 1.9, num, 120, c["accent"] if not paper else c["primary"], font=hf,
                bold=True, line=1.0, anchor="b")
        w = self.W * 0.62
        title = plain(s.get("title", ""))
        pt = ms.fit(title, w, 1.9, 44, 28, hf, True, max_lines=2, line=1.08)
        th = ms.height(title, w, pt, hf, True, line=1.08)
        self.tx(slide, self.MX, 3.55, w, th + 0.1, title, pt, fg, font=hf, bold=True, line=1.08)
        if s.get("subtitle"):
            self.tx(slide, self.MX, 3.55 + th + 0.25, w, 0.9, plain(s["subtitle"]), 18, fg2, line=1.3)
        return slide

    def s_closing(self, s, i):
        c = self.c
        paper = self.look["cover"] == "paper"
        slide = self.page("closing", dark=not paper)
        if paper:
            self.shape(slide, 0, 0, self.W, 0.1, fill=c["primary"])
        else:
            self._decor(slide)
        fg = c["text"] if paper else c["hero_text"]
        fg2 = c["muted"] if paper else self.hero_muted
        self._hero_text(slide, self.MX, self.W * 0.6 - self.MX, 2.0, self.H - 0.55, s.get("kicker"),
                        s.get("title", "Terima kasih"), s.get("subtitle"), s.get("contact"), fg, fg2,
                        self.line if paper else self.hero_line, big=64, small=36)
        return slide

    # ------------------------------------------------------------- text slides
    def s_agenda(self, s, i):
        slide = self.page("agenda")
        top = self.header(slide, {**s, "title": s.get("title", "Agenda")})
        x, y, w, h = self.area(top)
        items = [plain(t) for t in s.get("items", [])]
        cols = 2 if len(items) > 5 else 1
        per = math.ceil(len(items) / cols) or 1
        gap = 0.6
        cw = (w - gap * (cols - 1)) / cols if cols > 1 else min(w, 8.5)
        rh = min(1.0, h / per)
        tw = cw - 0.95
        pt = min(ms.fit(t, tw, rh - 0.2, 24, 15, self.f["body"], max_lines=2) for t in items) if items else 20
        y0 = self.lift(y, h, rh * per)
        for k, t in enumerate(items):
            col, row = divmod(k, per)
            cx, cy = x + col * (cw + gap), y0 + row * rh
            self.tx(slide, cx, cy, 0.8, rh, f"{k + 1:02d}", pt + 2, self.c["primary"], font=self.f["heading"],
                    bold=True, anchor="m")
            self.tx(slide, cx + 0.95, cy, tw, rh, t, pt, self.c["text"], anchor="m")
            self.shape(slide, cx, cy + rh - 0.01, cw, 0.012, fill=self.line)
        return slide

    def s_bullets(self, s, i):
        slide = self.page("bullets")
        top = self.header(slide, s)
        x, y, w, h = self.area(top)
        w = min(w, 10.8)
        if s.get("text") and not s.get("bullets"):
            t = plain(s["text"])
            pt = ms.fit(t, w, h, 24, 15, self.f["body"], line=1.35)
            th = ms.height(t, w, pt, self.f["body"], line=1.35)
            self.tx(slide, x, self.lift(y, h, th), w, th + 0.05, s["text"], pt, self.c["text"], line=1.35)
            return slide
        flat, pt, need = self.bullets_fit(s.get("bullets", []), w, h)
        if sum(1 for lvl, _ in flat if lvl == 0) > 6:
            self.rep.warn(i, "more than 6 bullets; move detail to the notes or split the slide")
        self.draw_list(slide, x, self.lift(y, h, need), w, flat, pt)
        return slide

    def _col_content(self, col, w, h, max_pt=22):
        """(heading pt, flat bullets, bullet pt, height) for one column/panel body."""
        if col.get("bullets"):
            flat, pt, need = self.bullets_fit(col["bullets"], w, h, max_pt, 14)
            return flat, pt, need
        t = plain(col.get("text", ""))
        if not t:
            return [], 16, 0
        pt = ms.fit(t, w, h, max_pt, 14, self.f["body"], line=1.3)
        return [(None, col["text"])], pt, ms.height(t, w, pt, self.f["body"], line=1.3)

    def _draw_col(self, slide, x, y, w, content, color=None):
        flat, pt, need = content
        if flat and flat[0][0] is None:
            self.tx(slide, x, y, w, need + 0.05, flat[0][1], pt, color or self.c["text"], line=1.3)
        elif flat:
            self.draw_list(slide, x, y, w, flat, pt, color=color)

    def s_two_column(self, s, i, comparison=False):
        slide = self.page("comparison" if comparison else "two-column")
        top = self.header(slide, s)
        x, y, w, h = self.area(top)
        gap = 0.7 if comparison else 0.45
        cw = (w - gap) / 2
        pad = 0.38
        cols = [s.get("left", {}), s.get("right", {})]
        hf = self.f["heading"]
        head_h = []
        for col in cols:
            t = plain(col.get("heading", ""))
            head_h.append(ms.height(t, cw - 2 * pad, 22, hf, True) if t else 0)
        hh = max(head_h)
        band = (hh + 0.36) if comparison and hh else (hh + 0.2 if hh else 0)
        img_h = 0
        if any(col.get("image") for col in cols):
            img_h = min(2.2, h * 0.42)
        room = h - 2 * pad - band - (img_h + 0.25 if img_h else 0)
        contents = [self._col_content(col, cw - 2 * pad, room) for col in cols]
        pt = min(cn[1] for cn in contents if cn[0]) if any(cn[0] for cn in contents) else 18
        contents = [(self._col_content({**col}, cw - 2 * pad, room, max_pt=pt)) for col in cols]
        body = max(cn[2] for cn in contents)
        ph = self.grow(2 * pad + band + body + (img_h + 0.25 if img_h else 0), h, 0.55)
        y0 = self.lift(y, h, ph)
        for k, col in enumerate(cols):
            cx = x + k * (cw + gap)
            if comparison:
                head_fill = self.c["primary"] if k == 1 else mix(self.c["text"], self.c["bg"], 0.8)
                self.card(slide, cx, y0, cw, ph)
                r = float(self.look["radius"])
                self.shape(slide, cx, y0, cw, band, fill=head_fill, radius=r)
                if r > 0.005:
                    self.shape(slide, cx, y0 + band - r - 0.02, cw, r + 0.02, fill=head_fill)
                self.tx(slide, cx + pad, y0, cw - 2 * pad, band, plain(col.get("heading", "")), 22,
                        on(head_fill), font=hf, bold=True, anchor="m")
                by = y0 + band + pad
            else:
                self.card(slide, cx, y0, cw, ph)
                by = y0 + pad
                if col.get("heading"):
                    self.tx(slide, cx + pad, by, cw - 2 * pad, hh + 0.05, plain(col["heading"]), 22,
                            self.c["primary"], font=hf, bold=True)
                    by += band
            if col.get("image"):
                picture(slide, self._path(col["image"]), cx + pad, by, cw - 2 * pad, img_h, rep=self.rep,
                        idx=i, t=self.t)
                by += img_h + 0.25
            self._draw_col(slide, cx + pad, by, cw - 2 * pad, contents[k])
        if comparison:
            d = 0.62
            self.shape(slide, x + cw + gap / 2 - d / 2, y0 + ph / 2 - d / 2, d, d, fill=self.c["accent"],
                       kind=MSO_SHAPE.OVAL)
            self.tx(slide, x + cw + gap / 2 - d / 2, y0 + ph / 2 - d / 2, d, d, "VS", 13, on(self.c["accent"]),
                    font=hf, bold=True, align="c", anchor="m")
        return slide

    def s_image_side(self, s, i, side):
        slide = self.page("image-" + side)
        iw = self.W * 0.45
        ix = 0 if side == "left" else self.W - iw
        picture(slide, self._path(s.get("image", "")), ix, 0, iw, self.H, mode=s.get("fit", "cover"),
                rep=self.rep, idx=i, t=self.t)
        if s.get("caption"):
            self.gradient(slide, ix, self.H - 1.3, iw, 1.3, "000000", 0, 70)
            self.tx(slide, ix + 0.4, self.H - 0.62, iw - 0.8, 0.4, plain(s["caption"]), 11.5, "FFFFFF")
        tx = iw + 0.65 if side == "left" else self.MX
        tw = self.W - iw - 0.65 - self.MX
        top = self.header(slide, s, x=tx, w=tw)
        h = self.BOTTOM - top
        if s.get("bullets"):
            flat, pt, need = self.bullets_fit(s["bullets"], tw, h, 22, 14)
            self.draw_list(slide, tx, self.lift(top, h, need), tw, flat, pt)
        elif s.get("text"):
            t = plain(s["text"])
            pt = ms.fit(t, tw, h, 22, 14, self.f["body"], line=1.35)
            th = ms.height(t, tw, pt, self.f["body"], line=1.35)
            self.tx(slide, tx, self.lift(top, h, th), tw, th + 0.05, s["text"], pt, self.c["text"], line=1.35)
        return slide

    def s_image_full(self, s, i):
        slide = self.page("image-full", dark=True)
        picture(slide, self._path(s.get("image", "")), 0, 0, self.W, self.H, rep=self.rep, idx=i, t=self.t)
        if s.get("title") or s.get("caption"):
            self.gradient(slide, 0, self.H * 0.38, self.W, self.H * 0.62, "000000", 0, 78)
            w = self.W * 0.7
            y = self.H - 0.8
            if s.get("caption"):
                self.tx(slide, self.MX, y - 0.3, w, 0.35, plain(s["caption"]), 15, "E8E8E8")
                y -= 0.45
            if s.get("title"):
                t = plain(s["title"])
                pt = ms.fit(t, w, 1.9, 44, 26, self.f["heading"], True, max_lines=2, line=1.08)
                th = ms.height(t, w, pt, self.f["heading"], True, line=1.08)
                self.tx(slide, self.MX, y - th, w, th + 0.05, t, pt, "FFFFFF", font=self.f["heading"], bold=True,
                        line=1.08)
        return slide

    def s_quote(self, s, i):
        slide = self.page("quote")
        c, hf = self.c, self.f["heading"]
        top = self.header(slide, s) if s.get("title") else self.TOP
        q = plain(s.get("quote", ""))
        w = 10.2
        x = (self.W - w) / 2 + 0.4
        h = self.BOTTOM - top
        pt = ms.fit(q, w, h - 1.6, 34, 20, hf, line=1.25)
        qh = ms.height(q, w, pt, hf, line=1.25)
        need = 1.0 + qh + (0.8 if s.get("author") else 0)
        y = self.lift(top, h, need)
        self.tx(slide, x - 0.15, y - 0.35, 1.5, 1.4, "“", 130, mix(c["primary"], c["bg"], 0.55), font="Georgia",
                bold=True, line=1.0)
        y += 1.0
        self.tx(slide, x, y, w, qh + 0.1, q, pt, c["text"], font=hf, line=1.25)
        y += qh + 0.35
        if s.get("author"):
            self.shape(slide, x, y + 0.16, 0.45, 0.025, fill=c["accent"])
            self.tx(slide, x + 0.6, y, w - 0.6, 0.35, plain(s["author"]), 15, c["muted"], bold=True)
        return slide

    # ------------------------------------------------------------- data slides
    def s_stats(self, s, i):
        slide = self.page("stats")
        top = self.header(slide, s)
        x, y, w, h = self.area(top)
        stats = s.get("stats", [])[:4]
        if len(s.get("stats", [])) > 4:
            self.rep.warn(i, "stats shows at most 4 items")
        n = max(1, len(stats))
        gap = 0.45
        cw = (w - gap * (n - 1)) / n
        boxed = self.look["card"] != "outline"
        pad = 0.35 if boxed else 0.0
        inner = cw - 2 * pad
        hf = self.f["heading"]
        vals = [plain(st.get("value", "")) for st in stats]
        vpt = 80
        for v in vals:
            while vpt > 28 and ms.width(v, vpt, hf, True) > inner:
                vpt -= 2
        labs = [plain(st.get("label", "")) for st in stats]
        cap_h = 0.45 if s.get("caption") else 0
        room = h - cap_h - vpt * 1.05 / 72 - 0.45 - 2 * pad
        lpt = min((ms.fit(t, inner, room, 20, 13, self.f["body"], line=1.3) for t in labs if t), default=16)
        lh = max((ms.height(t, inner, lpt, self.f["body"], line=1.3) for t in labs), default=0)
        need = 2 * pad + 0.12 + vpt * 1.05 / 72 + 0.3 + lh
        ch = self.grow(need, h - cap_h, 0.5) if boxed else need
        y0 = self.lift(y, h - cap_h, ch)
        off = (ch - need) / 2
        for k, st in enumerate(stats):
            cx = x + k * (cw + gap)
            if boxed:
                self.card(slide, cx, y0, cw, ch)
            else:
                self.shape(slide, cx, y0, cw, 0.035, fill=self.c["primary"] if k == 0 else self.c["text"])
            yy = y0 + pad + 0.12 + off
            col = self.c["primary"] if k % 2 == 0 else self.c["accent"]
            if luminance(col) > 0.55 and luminance(self.c["bg"]) > 0.5:
                col = self.c["primary"]
            self.tx(slide, cx + pad, yy, inner, vpt * 1.05 / 72, vals[k], vpt, col, font=hf, bold=True, line=1.0)
            yy += vpt * 1.05 / 72 + 0.3
            self.tx(slide, cx + pad, yy, inner, lh + 0.05, labs[k], lpt, self.c["text"], line=1.3)
        if s.get("caption"):
            self.tx(slide, x, y0 + ch + 0.25, w, 0.3, plain(s["caption"]), 11, self.c["muted"])
        return slide

    def _palette(self, n):
        c = self.c
        base = [c["primary"], c["accent"], mix(c["primary"], c["bg"], 0.5), mix(c["accent"], c["bg"], 0.5),
                c["muted"], mix(c["text"], c["bg"], 0.3)]
        return [base[k % len(base)] for k in range(n)]

    def s_chart(self, s, i):
        slide = self.page("chart")
        top = self.header(slide, s)
        x, y, w, h = self.area(top)
        ch = s.get("chart", {})
        kinds = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
                 "stacked": XL_CHART_TYPE.COLUMN_STACKED, "line": XL_CHART_TYPE.LINE_MARKERS,
                 "pie": XL_CHART_TYPE.PIE, "doughnut": XL_CHART_TYPE.DOUGHNUT, "area": XL_CHART_TYPE.AREA}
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
            if len(se.get("values", [])) != len(cats):
                self.rep.err(i, f"series '{se.get('name')}' has {len(se.get('values', []))} values for {len(cats)} categories")
                return slide
            data.add_series(se.get("name", ""), se["values"])
        side = s.get("bullets") or s.get("text")
        cap_h = 0.4 if s.get("caption") else 0
        cw = w * 0.6 if side else w
        cx0 = x - 0.1
        if kind in ("pie", "doughnut") and not side:
            cw = min(w, 8.4)
            cx0 = x + (w - cw) / 2
        gf = slide.shapes.add_chart(kinds[kind], Inches(cx0), Inches(y), Inches(cw), Inches(h - cap_h), data)
        chart = gf.chart
        c = self.c
        chart.has_title = False
        chart.font.size = Pt(12)
        chart.font.name = self.f["body"]
        chart.font.color.rgb = rgb(c["muted"])
        pal = self._palette(max(len(cats), len(series)))
        if kind in ("pie", "doughnut"):
            pts = chart.plots[0].series[0].points
            for k in range(len(cats)):
                pts[k].format.fill.solid()
                pts[k].format.fill.fore_color.rgb = rgb(pal[k])
                pts[k].format.line.color.rgb = rgb(c["bg"])
                pts[k].format.line.width = Pt(2)
            chart.has_legend = True
            chart.legend.position = XL_LEGEND_POSITION.RIGHT
            chart.legend.include_in_layout = False
            chart.legend.font.size = Pt(15)
            chart.legend.font.color.rgb = rgb(c["text"])
            chart.legend.include_in_layout = True
            pl = chart.plots[0]
            pl.has_data_labels = True
            dl = pl.data_labels
            dl.show_percentage, dl.show_value, dl.show_category_name = True, False, False
            dl.number_format, dl.number_format_is_linked = "0%", False
            dl.font.size, dl.font.bold = Pt(13), True
            dl.font.color.rgb = rgb("FFFFFF")
            if kind == "doughnut":
                hole = pl._element.find(qn("c:holeSize"))
                if hole is not None:
                    hole.set("val", "58")
        else:
            pl = chart.plots[0]
            if kind in ("column", "bar", "stacked"):
                pl.gap_width = 70
                if len(series) > 1 and kind != "stacked":
                    pl.overlap = -10
            for k, se in enumerate(pl.series):
                col = rgb(pal[k] if len(series) > 1 else c["primary"])
                if kind == "line":
                    se.format.line.color.rgb = col
                    se.format.line.width = Pt(2.75)
                    se.smooth = False
                    se.marker.style = XL_MARKER_STYLE.CIRCLE
                    se.marker.size = 8
                    se.marker.format.fill.solid()
                    se.marker.format.fill.fore_color.rgb = col
                    se.marker.format.line.color.rgb = rgb(c["bg"])
                else:
                    se.format.fill.solid()
                    se.format.fill.fore_color.rgb = col
            chart.has_legend = len(series) > 1
            if chart.has_legend:
                chart.legend.position = XL_LEGEND_POSITION.TOP
                chart.legend.include_in_layout = False
                chart.legend.font.size = Pt(12)
                chart.legend.font.color.rgb = rgb(c["text"])
            if ch.get("data_labels", len(cats) * len(series) <= 14):
                pl.has_data_labels = True
                pl.data_labels.font.size = Pt(12)
                pl.data_labels.font.bold = True
                pl.data_labels.font.color.rgb = rgb(c["text"])
            va = chart.value_axis
            va.has_major_gridlines = True
            va.major_gridlines.format.line.color.rgb = rgb(self.line)
            va.major_gridlines.format.line.width = Pt(0.75)
            va.format.line.fill.background()
            va.tick_labels.font.size = Pt(11)
            va.tick_labels.font.color.rgb = rgb(c["muted"])
            ca = chart.category_axis
            ca.tick_labels.font.size = Pt(12)
            ca.tick_labels.font.color.rgb = rgb(c["text"])
            ca.format.line.color.rgb = rgb(self.line)
            ca.has_major_gridlines = False
        if side:
            px = x + cw + 0.35
            pw = w - cw - 0.35
            pad = 0.35
            room = h - cap_h - 2 * pad
            if s.get("bullets"):
                flat, pt, need = self.bullets_fit(s["bullets"], pw - 2 * pad, room - 0.45, 18, 14)
            else:
                t = plain(s["text"])
                pt = ms.fit(t, pw - 2 * pad, room - 0.45, 18, 14, self.f["body"], line=1.3)
                need = ms.height(t, pw - 2 * pad, pt, self.f["body"], line=1.3)
            label = s.get("side_title") or "Poin penting"
            ph = 2 * pad + 0.45 + need
            py = self.lift(y, h - cap_h, ph)
            self.card(slide, px, py, pw, ph)
            self.tx(slide, px + pad, py + pad, pw - 2 * pad, 0.3, plain(label), 11, c["primary"], bold=True,
                    upper=True, tracking=120)
            if s.get("bullets"):
                self.draw_list(slide, px + pad, py + pad + 0.45, pw - 2 * pad, flat, pt)
            else:
                self.tx(slide, px + pad, py + pad + 0.45, pw - 2 * pad, need + 0.05, s["text"], pt, c["text"], line=1.3)
        if s.get("caption"):
            self.tx(slide, x, y + h - 0.28, w, 0.28, plain(s["caption"]), 11, c["muted"])
        return slide

    def s_table(self, s, i):
        slide = self.page("table")
        top = self.header(slide, s)
        cols, rows = s.get("columns", []), s.get("rows", [])
        if not cols:
            self.rep.err(i, "table needs columns")
            return slide
        if len(rows) > 9:
            self.rep.warn(i, f"{len(rows)} table rows; keep it to 8 or split the slide")
        x, y, w, h = self.area(top)
        n = len(cols)
        cells = [[plain(v) for v in cols]] + [[plain(r[k]) if k < len(r) else "" for k in range(n)] for r in rows]
        weight = []
        for k in range(n):
            longest = max(len(row[k]) for row in cells)
            weight.append(min(46, max(8, longest)))
        tot = sum(weight)
        widths = [w * wt / tot for wt in weight]
        padx, pady = 0.16, 0.1
        body = self.f["body"]

        def heights(pt):
            out = []
            for r, row in enumerate(cells):
                hh = max(ms.height(v or " ", widths[k] - 2 * padx, pt, body, r == 0) for k, v in enumerate(row))
                out.append(max(hh, pt * LINE / 72) + 2 * pady)
            return out

        pt = 19
        while pt > 11 and sum(heights(pt)) > h:
            pt -= 1
        rh = heights(pt)
        target = min(h * 0.72, sum(rh) * 1.6)
        if sum(rh) < target:
            extra = (target - sum(rh)) / len(rh)
            rh = [r + extra for r in rh]
        if sum(rh) > h + 0.05:
            self.rep.warn(i, "table does not fit; fewer rows or shorter cells")
        y0 = self.lift(y, h, sum(rh))
        gf = slide.shapes.add_table(len(cells), n, Inches(x), Inches(y0), Inches(w), Inches(sum(rh)))
        tbl = gf.table
        tblPr = gf._element.graphic.graphicData.tbl.tblPr
        sid = tblPr.find(qn("a:tableStyleId"))
        if sid is not None:
            sid.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
        for att in ("firstRow", "bandRow"):
            tblPr.set(att, "0")
        for k, wd in enumerate(widths):
            tbl.columns[k].width = Inches(wd)
        c = self.c
        for r, row in enumerate(cells):
            tbl.rows[r].height = Inches(rh[r])
            for k, v in enumerate(row):
                cell = tbl.cell(r, k)
                cell.margin_left = cell.margin_right = Inches(padx)
                cell.margin_top = cell.margin_bottom = Inches(pady)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.fill.solid()
                if r == 0:
                    cell.fill.fore_color.rgb = rgb(c["primary"])
                    fg = on(c["primary"])
                else:
                    cell.fill.fore_color.rgb = rgb(c["surface"] if r % 2 == 0 else c["bg"])
                    fg = c["text"]
                tf = cell.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                p.line_spacing = Pt(pt * LINE)
                run = p.add_run()
                run.text = v
                run.font.size, run.font.name = Pt(pt), body
                run.font.bold = r == 0 or (k == 0 and n > 2)
                run.font.color.rgb = rgb(fg)
                tcPr = cell._tc.get_or_add_tcPr()
                for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
                    old = tcPr.find(qn(tag))
                    if old is not None:
                        tcPr.remove(old)
                for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
                    ln = tcPr.makeelement(qn(tag), {"w": "9525" if tag == "a:lnB" else "0"})
                    if tag == "a:lnB" and r > 0:
                        sf = ln.makeelement(qn("a:solidFill"), {})
                        sf.append(sf.makeelement(qn("a:srgbClr"), {"val": self.line}))
                        ln.append(sf)
                    else:
                        ln.append(ln.makeelement(qn("a:noFill"), {}))
                    tcPr.append(ln)
                # borders must come before the fill in tcPr
                fill = tcPr.find(qn("a:solidFill"))
                if fill is not None:
                    tcPr.remove(fill)
                    tcPr.append(fill)
        return slide

    def s_timeline(self, s, i):
        slide = self.page("timeline")
        top = self.header(slide, s)
        x, y, w, h = self.area(top)
        items = s.get("items", [])
        if len(items) > 6:
            self.rep.warn(i, "timeline shows at most 6 items; split it")
            items = items[:6]
        n = max(1, len(items))
        cw = w / n
        inner = cw - 0.3
        hf, body = self.f["heading"], self.f["body"]
        dates = [plain(it.get("date", "")) for it in items]
        titles = [plain(it.get("title", "")) for it in items]
        texts = [plain(it.get("text", "")) for it in items]
        dpt = min((ms.fit(t, inner, 0.8, 26, 14, hf, True, max_lines=2) for t in dates if t), default=22)
        tpt = min((ms.fit(t, inner, 1.0, 21, 14, hf, True, max_lines=2) for t in titles if t), default=19)
        dh = max(ms.height(t, inner, dpt, hf, True) for t in dates) if any(dates) else 0
        th = max(ms.height(t, inner, tpt, hf, True) for t in titles) if any(titles) else 0
        room = h - dh - th - 1.0
        bpt = min((ms.fit(t, inner, room, 18, 13, body, line=1.3) for t in texts if t), default=16)
        bh = max(ms.height(t, inner, bpt, body, line=1.3) for t in texts) if any(texts) else 0
        need = dh + 0.25 + 0.3 + 0.3 + th + (0.1 + bh if bh else 0)
        y0 = self.lift(y, h, need)
        ly = y0 + dh + 0.25 + 0.15
        self.shape(slide, x, ly - 0.012, w, 0.024, fill=self.line)
        for k in range(n):
            cx = x + k * cw
            self.tx(slide, cx, y0, inner, dh + 0.05, dates[k], dpt, self.c["primary"], font=hf, bold=True)
            d = 0.26
            self.shape(slide, cx, ly - d / 2, d, d, fill=self.c["primary"], line=self.c["bg"], kind=MSO_SHAPE.OVAL,
                       line_w=3)
            ty = ly + 0.45
            self.tx(slide, cx, ty, inner, th + 0.05, titles[k], tpt, self.c["text"], font=hf, bold=True)
            if texts[k]:
                self.tx(slide, cx, ty + th + 0.1, inner, bh + 0.05, texts[k], bpt, self.c["muted"], line=1.3)
        return slide

    def s_process(self, s, i):
        slide = self.page("process")
        top = self.header(slide, s)
        x, y, w, h = self.area(top)
        steps = [st if isinstance(st, dict) else {"title": st} for st in s.get("steps", s.get("items", []))][:6]
        n = max(1, len(steps))
        gap = 0.42
        cw = (w - gap * (n - 1)) / n
        pad = 0.3
        inner = cw - 2 * pad
        hf, body = self.f["heading"], self.f["body"]
        titles = [plain(st.get("title", "")) for st in steps]
        texts = [plain(st.get("text", "")) for st in steps]
        tpt = min((ms.fit(t, inner, 1.1, 21, 14, hf, True, max_lines=3) for t in titles if t), default=19)
        th = max(ms.height(t, inner, tpt, hf, True) for t in titles) if any(titles) else 0
        room = h - 2 * pad - 0.75 - th - 0.15
        bpt = min((ms.fit(t, inner, room, 18, 13, body, line=1.3) for t in texts if t), default=16)
        bh = max(ms.height(t, inner, bpt, body, line=1.3) for t in texts) if any(texts) else 0
        ch = self.grow(2 * pad + 0.75 + th + (0.15 + bh if bh else 0), h, 0.55)
        y0 = self.lift(y, h, ch)
        for k in range(n):
            cx = x + k * (cw + gap)
            self.card(slide, cx, y0, cw, ch)
            self.tx(slide, cx + pad, y0 + pad, inner, 0.6, f"{k + 1:02d}", 26, self.c["primary"], font=hf, bold=True,
                    line=1.0)
            self.tx(slide, cx + pad, y0 + pad + 0.75, inner, th + 0.05, titles[k], tpt, self.c["text"], font=hf,
                    bold=True)
            if texts[k]:
                self.tx(slide, cx + pad, y0 + pad + 0.75 + th + 0.15, inner, bh + 0.05, texts[k], bpt,
                        self.c["muted"], line=1.3)
            if k < n - 1:
                ax = cx + cw + gap / 2 - 0.13
                self.shape(slide, ax, y0 + ch / 2 - 0.13, 0.26, 0.26, fill=self.c["accent"], kind=MSO_SHAPE.CHEVRON)
        return slide

    def s_cards(self, s, i):
        slide = self.page("cards")
        top = self.header(slide, s)
        x, y, w, h = self.area(top)
        items = s.get("items", [])
        if len(items) > 6:
            self.rep.warn(i, "cards shows at most 6 items")
            items = items[:6]
        n = max(1, len(items))
        cols = n if n <= 3 else (2 if n == 4 else 3)
        nrows = math.ceil(n / cols)
        gap = 0.4
        cw = (w - gap * (cols - 1)) / cols
        pad = 0.34
        inner = cw - 2 * pad
        hf, body = self.f["heading"], self.f["body"]
        has_img = any(it.get("image") for it in items)
        img_h = min(1.7, (h - gap * (nrows - 1)) / nrows * 0.42) if has_img else 0
        badge = 0.0 if has_img else 0.52
        tw = inner - (badge + 0.2 if badge else 0)
        titles = [plain(it.get("title", "")) for it in items]
        texts = [plain(it.get("text", "")) for it in items]
        row_room = (h - gap * (nrows - 1)) / nrows

        def layout(bpt):
            tpt = bpt + 4
            while tpt > 14 and max((ms.longest_word(t, tpt, hf, True) for t in titles), default=0) > tw * 0.96:
                tpt -= 1
            hs = []
            for k in range(n):
                t_h = max(ms.height(titles[k], tw, tpt, hf, True), badge if badge else 0)
                b_h = ms.height(texts[k], inner, bpt, body, line=1.3) if texts[k] else 0
                hs.append(2 * pad + img_h + (0.25 if img_h else 0) + t_h + (0.16 + b_h if b_h else 0))
            rows_h = [max(hs[r * cols:(r + 1) * cols]) for r in range(nrows)]
            return tpt, rows_h

        bpt = 20
        tpt, rows_h = layout(bpt)
        while bpt > 13 and max(rows_h) > row_room:
            bpt -= 1
            tpt, rows_h = layout(bpt)
        need = sum(rows_h) + gap * (nrows - 1)
        want = self.grow(need, h, 0.6)
        if want > need:
            k_ = (want - gap * (nrows - 1)) / sum(rows_h)
            rows_h = [r * k_ for r in rows_h]
            need = want
        y0 = self.lift(y, h, need)
        cy = y0
        for r in range(nrows):
            row = list(range(r * cols, min(n, (r + 1) * cols)))
            rw = len(row) * cw + gap * (len(row) - 1)
            rx = x + (w - rw) / 2
            for j, k in enumerate(row):
                it = items[k]
                cx = rx + j * (cw + gap)
                self.card(slide, cx, cy, cw, rows_h[r])
                yy = cy + pad
                if img_h:
                    picture(slide, self._path(it.get("image", "")), cx + pad, yy, inner, img_h, rep=self.rep,
                            idx=i, t=self.t)
                    yy += img_h + 0.25
                t_h = ms.height(titles[k], tw, tpt, hf, True)
                if badge:
                    mark = plain(it.get("icon") or f"{k + 1}")
                    self.shape(slide, cx + pad, yy, badge, badge, fill=self.soft, kind=MSO_SHAPE.OVAL)
                    self.tx(slide, cx + pad, yy, badge, badge, mark, 15 if len(mark) <= 2 else 11,
                            self.c["primary"], font=hf, bold=True, align="c", anchor="m")
                    tx0 = cx + pad + badge + 0.2
                    line_h = max(t_h, badge)
                    self.tx(slide, tx0, yy, tw, line_h, titles[k], tpt, self.c["text"], font=hf, bold=True,
                            anchor="m")
                    yy += line_h
                else:
                    self.tx(slide, cx + pad, yy, tw, t_h + 0.05, titles[k], tpt, self.c["text"], font=hf, bold=True)
                    yy += t_h
                if texts[k]:
                    b_h = ms.height(texts[k], inner, bpt, body, line=1.3)
                    self.tx(slide, cx + pad, yy + 0.16, inner, b_h + 0.05, it.get("text", ""), bpt, self.c["muted"],
                            line=1.3)
            cy += rows_h[r] + gap
        return slide
