"""Frames: the fixed decoration of a slide design (background, header/footer bands,
borders, lines, logos, slide number) described in frame.json, copied from a
reference image or written from the user's description.

All positions are percentages of the slide (x, w of width; y, h of height), so a
frame measured on a 1920x1080 screenshot maps exactly onto a 13.333x7.5 in slide.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path

from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.shapes.shapetree import SlideShapes
from pptx.util import Emu, Inches, Pt

VARIANT_KEYS = ("background", "elements", "title", "content", "colors", "fonts")
ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}


def hexs(v, default="000000"):
    return str(v or default).lstrip("#").upper()[:6]


def load_frame(frame, base_dir):
    """Accept a path or a dict. Returns a normalised dict with variants."""
    base = Path(base_dir)
    if isinstance(frame, (str, Path)):
        p = Path(os.path.expanduser(str(frame)))
        p = p if p.is_absolute() else base / p
        if not p.exists():
            raise SystemExit(f"ERROR frame file not found: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        base = p.parent
    else:
        data = copy.deepcopy(frame)
    variants = data.get("variants") or {}
    top = {k: data[k] for k in VARIANT_KEYS if k in data}
    if top:
        variants.setdefault("default", {}).update({k: v for k, v in top.items() if k not in variants.get("default", {})})
    if "default" not in variants:
        raise SystemExit("ERROR frame has no default variant (put background/elements/title/content at the top level "
                         "or under variants.default)")
    for name, v in variants.items():
        if name != "default":
            for k in VARIANT_KEYS:          # variants inherit what they don't set
                if k not in v and k in variants["default"] and k not in ("elements", "background"):
                    v[k] = copy.deepcopy(variants["default"][k])
    data["variants"] = variants
    data["_base"] = str(base)
    return data


class Box:
    def __init__(self, W, H, d, fallback=None):
        d = d or fallback or {}
        self.x = W * float(d.get("x", 0)) / 100
        self.y = H * float(d.get("y", 0)) / 100
        self.w = W * float(d.get("w", 100)) / 100
        self.h = H * float(d.get("h", 100)) / 100
        self.style = d

    def t(self):
        return self.x, self.y, self.w, self.h


def no_style(shape):
    """Drop the theme style reference so no theme shadow/outline is added (PowerPoint and LibreOffice)."""
    st = shape._element.find(qn("p:style"))
    if st is not None:
        shape._element.remove(st)


def _fill(shape, color, opacity=None):
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(hexs(color))
    if opacity is not None and float(opacity) < 100:
        sf = shape.fill._xPr.find(qn("a:solidFill"))
        clr = sf[0]
        clr.append(clr.makeelement(qn("a:alpha"), {"val": str(int(float(opacity) * 1000))}))


def _gradient(fill, g):
    """Linear gradient. angle: degrees clockwise from left->right (0 = left to right, 90 = top to bottom)."""
    stops = g.get("stops") or [["FFFFFF", 0], ["000000", 100]]
    fill.gradient()
    gradFill = fill._xPr.find(qn("a:gradFill"))
    gsLst = gradFill.find(qn("a:gsLst"))
    for gs in list(gsLst):
        gsLst.remove(gs)
    for color, pos in stops:
        gs = gsLst.makeelement(qn("a:gs"), {"pos": str(int(float(pos) * 1000))})
        gs.append(gs.makeelement(qn("a:srgbClr"), {"val": hexs(color)}))
        gsLst.append(gs)
    for old in gradFill.findall(qn("a:lin")) + gradFill.findall(qn("a:path")):
        gradFill.remove(old)
    lin = gradFill.makeelement(qn("a:lin"), {"ang": str(int(float(g.get("angle", 90)) * 60000) % 21600000),
                                             "scaled": "0"})
    gsLst.addnext(lin)


def set_background(target, bg, base, W, H):
    """target: slide or master. bg: {"color"} | {"gradient"} | {"image"}"""
    if not bg:
        return
    if bg.get("gradient"):
        _gradient(target.background.fill, bg["gradient"])
    elif bg.get("color"):
        target.background.fill.solid()
        target.background.fill.fore_color.rgb = RGBColor.from_string(hexs(bg["color"]))
    if bg.get("image"):
        p = _path(bg["image"], base)
        shapes = shapes_of(target)
        pic = shapes.add_picture(str(p), 0, 0, Inches(W), Inches(H))
        _send_to_back(pic)


def _path(p, base):
    p = Path(os.path.expanduser(str(p)))
    return p if p.is_absolute() else Path(base) / p


def _send_to_back(shape):
    sp = shape._element
    tree = sp.getparent()
    tree.remove(sp)
    tree.insert(2, sp)   # after nvGrpSpPr and grpSpPr


def shapes_of(target):
    """A shape collection with add_* methods, also for a slide master."""
    if hasattr(target.shapes, "add_shape"):
        return target.shapes
    return SlideShapes(target._element.cSld.spTree, target)


def _textbox(shapes, x, y, w, h, el, default_font, default_color):
    tb = shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = ANCHOR.get(el.get("anchor", "middle"), MSO_ANCHOR.MIDDLE)
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    p = tf.paragraphs[0]
    p.alignment = ALIGN.get(el.get("align", "left"), PP_ALIGN.LEFT)
    return tb, p


def _style_run(r, el, default_font, default_color):
    f = r.font
    f.size = Pt(float(el.get("size_pt", 12)))
    f.bold = bool(el.get("bold", False))
    f.italic = bool(el.get("italic", False))
    f.name = el.get("font", default_font)
    f.color.rgb = RGBColor.from_string(hexs(el.get("color", default_color)))


def add_shadow(shape, sh):
    """Soft outer shadow: {"color", "alpha" (%), "blur_pt", "dist_pt", "dir" (deg, 90 = down)}."""
    spPr = shape._element.spPr
    for old in spPr.findall(qn("a:effectLst")):
        spPr.remove(old)
    eff = spPr.makeelement(qn("a:effectLst"), {})
    o = eff.makeelement(qn("a:outerShdw"), {
        "blurRad": str(int(Pt(float(sh.get("blur_pt", 8))))), "dist": str(int(Pt(float(sh.get("dist_pt", 3))))),
        "dir": str(int(float(sh.get("dir", 90)) * 60000)), "algn": "ctr", "rotWithShape": "0"})
    c = o.makeelement(qn("a:srgbClr"), {"val": hexs(sh.get("color", "000000"))})
    c.append(c.makeelement(qn("a:alpha"), {"val": str(int(float(sh.get("alpha", 30)) * 1000))}))
    o.append(c)
    eff.append(o)
    # effectLst goes after fill and line
    ln = spPr.find(qn("a:ln"))
    (ln if ln is not None else spPr[-1]).addnext(eff)


def add_slide_number(p, el, font, color):
    """Insert an auto-updating slide-number field."""
    r = p.add_run()
    _style_run(r, el, font, color)
    r_el = r._r
    fld = r_el.makeelement(qn("a:fld"), {"id": "{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}", "type": "slidenum"})
    rpr = r_el.find(qn("a:rPr"))
    fld.append(copy.deepcopy(rpr))
    t = fld.makeelement(qn("a:t"), {})
    t.text = "‹#›"
    fld.append(t)
    r_el.addprevious(fld)
    r_el.getparent().remove(r_el)
    if el.get("prefix"):
        pre = p.add_run()
        _style_run(pre, el, font, color)
        pre.text = el["prefix"]
        pre._r.getparent().remove(pre._r)
        fld.addprevious(pre._r)


def draw_elements(target, elements, W, H, base, ref_image=None, fonts=None, colors=None, footer="",
                  slide_no=None, warn=print):
    """Draw frame elements onto a slide or master."""
    shapes = shapes_of(target)
    fonts = fonts or {}
    colors = colors or {}
    body_font = fonts.get("body", "Calibri")
    text_color = colors.get("muted", colors.get("text", "333333"))
    tmpdir = None
    for el in elements or []:
        if el.get("keep") is False:
            continue
        kind = el.get("type")
        b = Box(W, H, el)
        x, y, w, h = b.t()
        if kind in ("rect", "ellipse", "rounded"):
            shp = MSO_SHAPE.OVAL if kind == "ellipse" else (
                MSO_SHAPE.ROUNDED_RECTANGLE if kind == "rounded" or el.get("radius") else MSO_SHAPE.RECTANGLE)
            s = shapes.add_shape(shp, Inches(x), Inches(y), Inches(w), Inches(h))
            if el.get("gradient"):
                _gradient(s.fill, el["gradient"])
            elif el.get("color"):
                _fill(s, el["color"], el.get("opacity"))
            else:
                s.fill.background()
            if el.get("line_color"):
                s.line.color.rgb = RGBColor.from_string(hexs(el["line_color"]))
                s.line.width = Pt(float(el.get("line_pt", 1)))
            else:
                s.line.fill.background()
            if shp == MSO_SHAPE.ROUNDED_RECTANGLE:
                # radius given in % of the shorter side
                s.adjustments[0] = min(0.5, float(el.get("radius", 10)) / 100)
            no_style(s)
            if el.get("shadow"):
                add_shadow(s, el["shadow"])
            if el.get("rotation"):
                s.rotation = float(el["rotation"])
        elif kind == "border":
            # inset_x in % of width, inset_y in % of height; "inset" alone = same distance on all sides
            inset_x = W * float(el.get("inset_x", el.get("inset", 2))) / 100
            inset_y = H * float(el["inset_y"]) / 100 if "inset_y" in el else inset_x
            lw = float(el.get("width_pt", 2))
            half = lw / 72 / 2
            shp = MSO_SHAPE.ROUNDED_RECTANGLE if el.get("radius") else MSO_SHAPE.RECTANGLE
            s = shapes.add_shape(shp, Inches(inset_x + half), Inches(inset_y + half),
                                 Inches(W - 2 * inset_x - 2 * half), Inches(H - 2 * inset_y - 2 * half))
            s.fill.background()
            s.line.color.rgb = RGBColor.from_string(hexs(el.get("color", "000000")))
            s.line.width = Pt(lw)
            no_style(s)
            if shp == MSO_SHAPE.ROUNDED_RECTANGLE:
                s.adjustments[0] = min(0.5, float(el["radius"]) / 100)
        elif kind == "line":
            x1, y1 = W * float(el["x1"]) / 100, H * float(el["y1"]) / 100
            x2, y2 = W * float(el["x2"]) / 100, H * float(el["y2"]) / 100
            c = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
            c.line.color.rgb = RGBColor.from_string(hexs(el.get("color", "000000")))
            c.line.width = Pt(float(el.get("width_pt", 1)))
            no_style(c)
        elif kind in ("image", "crop"):
            src = el.get("src")
            if src:
                p = _path(src, base)
            elif kind == "crop" and ref_image:
                from PIL import Image
                tmpdir = tmpdir or tempfile.mkdtemp(prefix="pptframe-")
                bx = el.get("box") or [el["x"], el["y"], el["w"], el["h"]]
                with Image.open(_path(ref_image, base)) as im:
                    iw, ih = im.size
                    region = im.crop((round(iw * bx[0] / 100), round(ih * bx[1] / 100),
                                      round(iw * (bx[0] + bx[2]) / 100), round(ih * (bx[1] + bx[3]) / 100)))
                    p = Path(tmpdir) / f"crop_{el.get('id', len(os.listdir(tmpdir)))}.png"
                    region.save(p)
            else:
                warn(f"frame element {el.get('id', '?')}: image has no src")
                continue
            if not p.exists():
                warn(f"frame element {el.get('id', '?')}: image not found {p}")
                continue
            shapes.add_picture(str(p), Inches(x), Inches(y), Inches(w), Inches(h))
        elif kind in ("text", "footer_text"):
            txt = footer if kind == "footer_text" else el.get("text", "")
            if not txt:
                continue
            tb, p = _textbox(shapes, x, y, w, h, el, body_font, text_color)
            r = p.add_run()
            r.text = txt.upper() if el.get("upper") else txt
            _style_run(r, el, body_font, text_color)
        elif kind == "slide_number":
            tb, p = _textbox(shapes, x, y, w, h, el, body_font, text_color)
            if slide_no is None:
                add_slide_number(p, el, body_font, text_color)
            else:
                r = p.add_run()
                r.text = f"{el.get('prefix', '')}{slide_no}"
                _style_run(r, el, body_font, text_color)
        else:
            warn(f"frame element {el.get('id', '?')}: unknown type '{kind}'")


def apply_to_master(prs, variant, W, H, base, ref_image, footer, warn=print):
    master = prs.slide_master
    set_background(master, variant.get("background"), base, W, H)
    draw_elements(master, variant.get("elements"), W, H, base, ref_image,
                  variant.get("fonts"), variant.get("colors"), footer, warn=warn)
    # layouts must not paint their own backgrounds over the master's
    for layout in prs.slide_layouts:
        bg = layout._element.cSld.find(qn("p:bg"))
        if bg is not None:
            layout._element.cSld.remove(bg)


def apply_to_slide(slide, variant, W, H, base, ref_image, footer, slide_no, warn=print):
    """Draw a non-default variant on one slide, hiding the master's decoration."""
    slide._element.set("showMasterSp", "0")
    bg = variant.get("background") or {"color": "FFFFFF"}
    set_background(slide, bg, base, W, H)
    draw_elements(slide, variant.get("elements"), W, H, base, ref_image,
                  variant.get("fonts"), variant.get("colors"), footer, slide_no=slide_no, warn=warn)
