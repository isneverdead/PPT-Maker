#!/usr/bin/env python3
"""ppt-maker CLI. Run it through the `ppt` / `ppt.ps1` launcher, which sets up the venv."""
from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def cmd_doctor(a):
    from pptmaker import update
    from pptmaker.extract import find_soffice
    print(f"ppt-maker {update.version()}  ({update.SKILL_DIR})")
    root = update.git_root()
    print(f"install mode: {'git clone at ' + str(root) if root else 'copied files (zip updates)'}")
    print(f"python: {sys.version.split()[0]} ({sys.executable})")
    for mod in ("pptx", "pymupdf", "docx", "openpyxl", "PIL", "lxml", "numpy"):
        print(f"  {mod:10} {'ok' if importlib.util.find_spec(mod) else 'MISSING'}")
    tools = {
        "LibreOffice (preview/PDF)": find_soffice(),
        "ffmpeg (video/audio)": shutil.which("ffmpeg"),
        "yt-dlp (video links)": shutil.which("yt-dlp"),
        "faster-whisper (transcripts)": importlib.util.find_spec("faster_whisper") and "python module",
        "whisper CLI (transcripts)": shutil.which("whisper"),
    }
    for k, v in tools.items():
        print(f"  {k:30} {v or '-'}")
    print("\nOptional tools only unlock extra inputs/checks; the core works without them.")
    return 0


def cmd_setup(a):
    if a.with_transcribe:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "faster-whisper"])
        print("faster-whisper installed." if r.returncode == 0 else "faster-whisper install failed.")
        return r.returncode
    return cmd_doctor(a)


def main():
    p = argparse.ArgumentParser(prog="ppt", description="ppt-maker: any input -> designed PowerPoint")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("update", help="check GitHub for a newer version and install it")
    s.add_argument("--force", action="store_true", help="check now, ignore the once-a-day limit")
    s.add_argument("--check-only", action="store_true", help="only report whether an update exists")
    s.add_argument("--quiet", action="store_true", help="print only when something changed")

    sub.add_parser("doctor", help="show version, install mode and optional tools")
    s = sub.add_parser("setup", help="finish setup / install optional extras")
    s.add_argument("--with-transcribe", action="store_true", help="install faster-whisper for video/audio transcripts")

    s = sub.add_parser("extract", help="turn files, folders and URLs into content.md + assets/")
    s.add_argument("inputs", nargs="+")
    s.add_argument("-o", "--out", default="ppt_work/extracted")

    sub.add_parser("themes", help="list the ready-made designs (alias: designs)")
    sub.add_parser("designs", help="list the ready-made designs")
    s = sub.add_parser("gallery", help="render preview images of every design (needs LibreOffice)")
    s.add_argument("-o", "--out", default="design-gallery")
    s = sub.add_parser("inspect-template", help="show layouts, colors and fonts of a .pptx/.potx")
    s.add_argument("template")

    s = sub.add_parser("analyze-template", help="measure a slide design from image(s) -> frame.json")
    s.add_argument("image", nargs="+", help="one or more images of the design (cover, section, content slide...)")
    s.add_argument("--names", help="variant name per image, comma separated (default: hero,section,...). "
                                   "'default' = the content-slide design")
    s.add_argument("--photo", action="store_true", help="force the photo/screenshot analysis")
    s.add_argument("-o", "--out", help="output folder (new frame)")
    s.add_argument("--variant", help="add this image as a named variant (e.g. hero = cover/section slides)")
    s.add_argument("--into", help="with --variant: the frame.json to add it to")

    s = sub.add_parser("frame-test", help="render a frame alone and compare it pixel by pixel with the reference")
    s.add_argument("frame")
    s.add_argument("--ref", help="reference image (default: the frame's \"reference\")")
    s.add_argument("--variant", default="default")
    s.add_argument("--title", help="also draw this sample title (the text shown in the reference) and compare it")
    s.add_argument("--text", action="append", default=[], metavar="SLOT=TEXT",
                   help="sample text for a slot of a photo variant (kicker/title/subtitle/meta); repeat per slot")
    s.add_argument("--fix", action="store_true", help="with --title/--text: move the boxes to line up with the reference")
    s.add_argument("-o", "--out")

    s = sub.add_parser("match-font", help="find the installed font and size that best matches text in an image")
    s.add_argument("image", help="the reference image (or a crop of the text)")
    s.add_argument("--text", required=True, help="the exact text shown in that area")
    s.add_argument("--box", nargs=4, type=float, metavar=("X", "Y", "W", "H"),
                   help="area of the text in %% of the image (e.g. a frame's sample_text_box)")
    s.add_argument("--slide-height", type=float, default=7.5, help="slide height in inches (for the pt size)")

    s = sub.add_parser("compare", help="compare one slide of a deck with a reference image")
    s.add_argument("pptx")
    s.add_argument("--ref", required=True)
    s.add_argument("--slide", type=int, default=1)
    s.add_argument("--frame", help="frame.json: ignore its title/content areas")
    s.add_argument("-o", "--out")

    s = sub.add_parser("build", help="build a .pptx from spec.json")
    s.add_argument("spec")
    s.add_argument("-o", "--out", required=True)

    s = sub.add_parser("preview", help="render slides to PNG + one contact sheet (needs LibreOffice)")
    s.add_argument("pptx")
    s.add_argument("-o", "--out")

    s = sub.add_parser("export", help="export to PDF (needs LibreOffice)")
    s.add_argument("pptx")
    s.add_argument("--pdf", action="store_true", default=True)
    s.add_argument("-o", "--out")

    a = p.parse_args()
    if a.cmd == "update":
        from pptmaker.update import update
        return update(force=a.force, quiet=a.quiet, check_only=a.check_only)
    if a.cmd == "doctor":
        return cmd_doctor(a)
    if a.cmd == "setup":
        return cmd_setup(a)
    if a.cmd == "extract":
        from pptmaker.extract import extract
        return extract(a.inputs, a.out)
    if a.cmd == "gallery":
        from pptmaker.gallery import gallery
        return gallery(a.out)
    if a.cmd in ("themes", "designs"):
        from pptmaker.themes import print_themes
        print_themes()
        return 0
    if a.cmd == "inspect-template":
        from pptmaker.themes import inspect_template
        inspect_template(a.template)
        return 0
    if a.cmd == "analyze-template":
        from pptmaker.analyze import analyze, Analyzer
        if not a.variant and not a.out:
            p.error("analyze-template needs -o <folder> (or --variant NAME --into frame.json)")
        photo = a.photo or len(a.image) > 1
        if not photo and not a.variant:
            probe = Analyzer(a.image[0])
            probe._fit_background()
            photo = probe.bg_share < 0.5
            if photo:
                print("background is a photo/texture: using the photo analysis")
        if photo:
            if a.variant:
                p.error("--variant/--into work with flat designs; give all images at once instead")
            from pptmaker.photo import analyze_set
            analyze_set(a.image, a.out, a.names.split(",") if a.names else None)
            return 0
        if len(a.image) > 1:
            p.error("give one image (or use --photo for a set)")
        return analyze(a.image[0], a.out, a.variant, a.into)
    if a.cmd == "frame-test":
        from pptmaker.compare import frame_test
        texts = {}
        for t in a.text:
            if "=" not in t:
                p.error("--text needs SLOT=TEXT, e.g. --text title=\"Project Overview\"")
            k, v = t.split("=", 1)
            texts[k.strip()] = v.replace("\\n", "\n")
        return frame_test(a.frame, a.ref, a.out, a.variant, a.title, a.fix, texts)
    if a.cmd == "match-font":
        from pptmaker.fonts import match_font
        return match_font(a.image, a.text, a.box, a.slide_height)
    if a.cmd == "compare":
        from pptmaker.compare import compare_deck
        return compare_deck(a.pptx, a.ref, a.slide, a.frame, a.out)
    if a.cmd == "build":
        from pptmaker.build import build
        return build(a.spec, a.out)
    if a.cmd == "preview":
        from pptmaker.render import preview
        return preview(a.pptx, a.out)
    if a.cmd == "export":
        from pptmaker.render import export_pdf
        return export_pdf(a.pptx, a.out)
    return 1


if __name__ == "__main__":
    sys.exit(main())
