"""Render a .pptx to PNG previews / PDF with LibreOffice."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .extract import find_soffice


def deck_fonts(pptx, prefixes=("ppt/",)):
    """Font families named in the deck (default: anywhere, including the theme)."""
    import re
    import zipfile
    names = set()
    with zipfile.ZipFile(pptx) as z:
        for n in z.namelist():
            if n.endswith(".xml") and n.startswith(tuple(prefixes)):
                names.update(re.findall(rb'<a:latin typeface="([^"+][^"]*)"', z.read(n)))
    return sorted(x.decode("utf-8", "replace") for x in names)


def to_pdf(pptx, outdir):
    soffice = find_soffice()
    if not soffice:
        return None
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix="pptmaker-lo-"))
    # Give LibreOffice every installed font the deck uses, so previews use the real fonts.
    try:
        from .fonts import files_for
        files, _ = files_for(deck_fonts(pptx))
        fdir = profile / "user" / "fonts"
        fdir.mkdir(parents=True, exist_ok=True)
        for k, f in enumerate(files):
            try:
                (fdir / f"{k:03d}_{Path(f).name}").symlink_to(f)
            except OSError:
                shutil.copy2(f, fdir / f"{k:03d}_{Path(f).name}")
    except Exception:
        pass
    try:
        subprocess.run([soffice, f"-env:UserInstallation={profile.as_uri()}", "--headless",
                        "--convert-to", "pdf", "--outdir", str(outdir), str(pptx)],
                       capture_output=True, text=True, timeout=600)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    pdf = outdir / (Path(pptx).stem + ".pdf")
    return pdf if pdf.exists() else None


NO_LO = ("LibreOffice is not installed, so slides cannot be rendered. Install it to enable visual checks "
         "and PDF export:\n  macOS: brew install --cask libreoffice\n  Windows: winget install TheDocumentFoundation.LibreOffice\n"
         "  Linux: sudo apt install libreoffice-impress")


def preview(pptx, outdir=None, cols=3, width=640):
    pptx = Path(pptx)
    outdir = Path(outdir) if outdir else pptx.with_name(pptx.stem + "_preview")
    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True)
    pdf = to_pdf(pptx, outdir)
    if not pdf:
        print(NO_LO if not find_soffice() else "ERROR LibreOffice could not convert the file.")
        return 2
    import pymupdf as fitz
    from PIL import Image, ImageDraw
    doc = fitz.open(str(pdf))
    pngs = []
    for i, page in enumerate(doc, 1):
        pix = page.get_pixmap(dpi=96)
        f = outdir / f"slide-{i:02d}.png"
        pix.save(str(f))
        pngs.append(f)
    doc.close()
    pdf.unlink()
    thumbs = []
    for f in pngs:
        im = Image.open(f).convert("RGB")
        im.thumbnail((width, width))
        thumbs.append(im)
    tw, th = thumbs[0].size
    pad, label = 16, 26
    rows = -(-len(thumbs) // cols)
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + pad + label) + pad), "#DDDDDD")
    d = ImageDraw.Draw(sheet)
    for k, im in enumerate(thumbs):
        r, c = divmod(k, cols)
        x, y = pad + c * (tw + pad), pad + r * (th + pad + label)
        d.text((x, y + 4), f"Slide {k + 1}", fill="#222222")
        sheet.paste(im, (x, y + label))
    contact = outdir / "contact-sheet.png"
    sheet.save(contact)
    print(f"contact sheet: {contact}")
    print(f"slides: {outdir}/slide-NN.png ({len(pngs)} files)")
    return 0


def export_pdf(pptx, out=None):
    pptx = Path(pptx)
    target = Path(out) if out else pptx.with_suffix(".pdf")
    pdf = to_pdf(pptx, target.parent)
    if not pdf:
        print(NO_LO if not find_soffice() else "ERROR LibreOffice could not convert the file.")
        return 2
    if pdf != target:
        pdf.replace(target)
    print(f"PDF: {target}")
    return 0


ALIASES = {"arial": "liberationsans", "helvetica": "liberationsans", "calibri": "carlito", "cambria": "caladea",
           "timesnewroman": "liberationserif", "couriernew": "liberationmono"}


def substitutions(pptx, pdf):
    """Fonts the deck asks for that the renderer replaced. Returns [(wanted, used)]."""
    import re
    import pymupdf
    used = set()
    doc = pymupdf.open(str(pdf))
    for page in doc:
        for f in page.get_fonts():
            used.add(re.sub(r"^[A-Z]{6}\+", "", f[3]).split("-")[0].lower().replace(" ", ""))
    doc.close()
    norm = lambda s: s.lower().replace(" ", "").replace("-", "")
    out = []
    if not used:          # no text was drawn at all
        return out
    for want in deck_fonts(pptx, ("ppt/slides/slide", "ppt/slideMasters/")):
        w = norm(want)
        if w.startswith("+") or not w:
            continue
        if any(u.startswith(w) or w.startswith(u) or ALIASES.get(w) == u for u in used):
            continue
        out.append((want, ", ".join(sorted(used))))
    return out
