"""Theme presets, user themes and colors read from a .pptx template."""
from __future__ import annotations

import json
import os
from pathlib import Path

from lxml import etree

SKILL_DIR = Path(__file__).resolve().parents[2]
PRESETS = SKILL_DIR / "assets" / "themes.json"
HOME = Path(os.environ.get("PPT_MAKER_HOME", Path.home() / ".ppt-maker"))
USER_THEMES = HOME / "themes"          # survives updates

# names used before 1.2 still work
ALIASES = {"corporate-blue": "modern", "midnight": "gelap", "minimal-mono": "minimal", "warm-sunset": "editorial",
           "forest": "alam", "pastel-soft": "ceria", "bold-startup": "modern", "academic": "akademik",
           "elegant-gold": "gelap", "tech-neon": "gelap"}
DEFAULT = "modern"

REQUIRED = ["bg", "surface", "text", "muted", "primary", "accent", "accent2", "hero_bg", "hero_text"]


def all_themes():
    themes = json.loads(PRESETS.read_text(encoding="utf-8"))
    if USER_THEMES.is_dir():
        for f in sorted(USER_THEMES.glob("*.json")):
            try:
                themes[f.stem] = json.loads(f.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                print(f"WARN  user theme {f} is not valid JSON, skipped")
    return themes


def _complete(t):
    c = dict(t.get("colors", {}))
    c.setdefault("bg", "FFFFFF")
    c.setdefault("text", "111111")
    c.setdefault("primary", "1D4ED8")
    c.setdefault("accent", c["primary"])
    c.setdefault("accent2", c["accent"])
    c.setdefault("muted", "6B7280")
    c.setdefault("surface", "F3F4F6")
    c.setdefault("hero_bg", c["primary"])
    c.setdefault("hero_text", "FFFFFF")
    c.setdefault("line", c["surface"])
    c = {k: str(v).lstrip("#").upper() for k, v in c.items()}
    f = dict(t.get("fonts", {}))
    f.setdefault("heading", "Calibri")
    f.setdefault("body", f["heading"])
    return {"colors": c, "fonts": f, "mood": t.get("mood", ""), "label": t.get("label", ""),
            "look": dict(t.get("look") or {})}


def load_theme(theme):
    """theme: preset name, or a dict (optionally with "base": preset name)."""
    themes = all_themes()
    if isinstance(theme, str):
        theme = theme if theme in themes else ALIASES.get(theme, theme)
        if theme not in themes:
            raise SystemExit(f"ERROR unknown theme '{theme}'. Available: {', '.join(themes)}")
        return _complete(themes[theme])
    if isinstance(theme, dict):
        bname = theme.get("base", DEFAULT)
        base = themes.get(ALIASES.get(bname, bname), themes[DEFAULT])
        merged = {
            "colors": {**base.get("colors", {}), **theme.get("colors", {})},
            "fonts": {**base.get("fonts", {}), **theme.get("fonts", {})},
            "look": {**base.get("look", {}), **theme.get("look", {})},
            "label": theme.get("label", base.get("label", "")),
        }
        return _complete(merged)
    return _complete(themes[DEFAULT])


NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def _template_theme_xml(prs):
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    part = prs.slide_master.part.part_related_by(RT.THEME)
    return etree.fromstring(part.blob)


def read_template_theme(prs):
    root = _template_theme_xml(prs)
    colors = {}
    scheme = root.find(".//a:clrScheme", NS)
    if scheme is not None:
        for el in scheme:
            name = etree.QName(el).localname
            child = el[0] if len(el) else None
            if child is None:
                continue
            val = child.get("val") if etree.QName(child).localname == "srgbClr" else child.get("lastClr")
            if val:
                colors[name] = val.upper()
    fonts = {}
    for kind, key in (("majorFont", "heading"), ("minorFont", "body")):
        latin = root.find(f".//a:{kind}/a:latin", NS)
        if latin is not None and latin.get("typeface"):
            fonts[key] = latin.get("typeface")
    return colors, fonts


def theme_from_template(prs, override=None):
    colors, fonts = read_template_theme(prs)
    t = {
        "colors": {
            "bg": colors.get("lt1", "FFFFFF"),
            "text": colors.get("dk1", "111111"),
            "primary": colors.get("accent1", "1D4ED8"),
            "accent": colors.get("accent2", colors.get("accent1", "0EA5E9")),
            "accent2": colors.get("accent3", "F59E0B"),
            "surface": colors.get("lt2", "F3F4F6"),
            "muted": colors.get("dk2", "6B7280"),
            "hero_bg": colors.get("dk2", colors.get("accent1", "1E3A8A")),
            "hero_text": colors.get("lt1", "FFFFFF"),
        },
        "fonts": {"heading": fonts.get("heading", "Calibri"), "body": fonts.get("body", "Calibri")},
    }
    if isinstance(override, dict):
        t["colors"].update(override.get("colors", {}))
        t["fonts"].update(override.get("fonts", {}))
    return _complete(t)


def print_themes():
    print("Ready-made designs (pick one by number or name; preview: assets/designs/gallery.jpg,")
    print("online: https://ppt.stepphanie.com/designs)\n")
    for k, (name, t) in enumerate(all_themes().items(), 1):
        f = t.get("fonts", {})
        print(f"{k}. {t.get('label', name):10} theme: \"{name}\"")
        print(f"   {t.get('mood', '')}")
        print(f"   fonts {f.get('heading')} / {f.get('body')} · primary #{t.get('colors', {}).get('primary')}")
    print(f"\nOld names still work: {', '.join(sorted(ALIASES))}.")
    print(f"Custom designs: a JSON file in {USER_THEMES} (same shape as assets/themes.json), or a theme")
    print('object in the spec: {"base": "modern", "colors": {"primary": "0B6E4F"}}.')


def inspect_template(path):
    from pptx import Presentation
    from pptx.util import Emu
    prs = Presentation(str(path))
    colors, fonts = read_template_theme(prs)
    print(f"Template: {path}")
    print(f"Size: {Emu(prs.slide_width).inches:.2f} x {Emu(prs.slide_height).inches:.2f} in")
    print(f"Fonts: heading={fonts.get('heading')} body={fonts.get('body')}")
    print("Colors: " + ", ".join(f"{k}=#{v}" for k, v in colors.items()))
    print(f"Existing slides: {len(prs.slides)} (removed on build unless \"keep_template_slides\": true)")
    print("Layouts:")
    for i, lay in enumerate(prs.slide_layouts):
        phs = ", ".join(f"{ph.placeholder_format.type}".split(".")[-1].split(" ")[0] for ph in lay.placeholders)
        print(f"  [{i}] {lay.name}: {phs}")
    print('\nUse it with "template": "<path>" in spec.json. The builder maps layouts by name '
          "(Title Slide, Section Header, Title and Content, Two Content, Title Only, Blank) "
          "and draws the visual layouts with the template's colors and fonts.")
