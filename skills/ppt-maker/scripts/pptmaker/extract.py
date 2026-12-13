"""Turn any input (files, folders, URLs) into content.md + assets/ + manifest.json."""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".svg"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".flv"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus"}
TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".json", ".yaml", ".yml", ".xml", ".log", ".srt", ".vtt"}
MIN_IMG_BYTES = 8_000      # skip tiny icons/bullets embedded in documents


class Ctx:
    def __init__(self, out):
        self.out = Path(out)
        self.assets = self.out / "assets"
        self.assets.mkdir(parents=True, exist_ok=True)
        self.parts, self.manifest, self.notes = [], [], []

    def section(self, title, body):
        self.parts.append(f"\n\n## {title}\n\n{body.strip()}\n")

    def asset(self, src_name, data=None, src_path=None, origin=""):
        stem = re.sub(r"[^A-Za-z0-9._-]+", "_", src_name)[:80]
        dest = self.assets / stem
        n = 1
        while dest.exists():
            dest = self.assets / f"{dest.stem}_{n}{dest.suffix}"
            n += 1
        if data is not None:
            dest.write_bytes(data)
        else:
            shutil.copy2(src_path, dest)
        info = {"path": str(dest), "from": origin}
        try:
            from PIL import Image
            with Image.open(dest) as im:
                info["size"] = f"{im.width}x{im.height}"
        except Exception:
            pass
        self.manifest.append(info)
        return dest


def have(cmd):
    return shutil.which(cmd) is not None


def run(cmd, timeout=900):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)


# --------------------------------------------------------------- documents

def do_pdf(p, ctx):
    try:
        import pymupdf as fitz
    except ImportError:
        from pypdf import PdfReader
        r = PdfReader(str(p))
        ctx.section(f"PDF: {p.name}", "\n\n".join(f"[page {i + 1}]\n{pg.extract_text() or ''}"
                                                  for i, pg in enumerate(r.pages)))
        return
    doc = fitz.open(str(p))
    pages = []
    for i, page in enumerate(doc):
        pages.append(f"[page {i + 1}]\n{page.get_text('text').strip()}")
        for img in page.get_images(full=True):
            try:
                base = doc.extract_image(img[0])
            except Exception:
                continue
            if len(base["image"]) < MIN_IMG_BYTES:
                continue
            ctx.asset(f"{p.stem}_p{i + 1}_{img[0]}.{base['ext']}", data=base["image"], origin=f"{p.name} page {i + 1}")
    text_len = sum(len(x) for x in pages)
    if text_len < 50 * max(1, len(doc)):
        # Probably scanned or slide-like: render pages so the agent can look at them.
        for i, page in enumerate(doc):
            if i >= 30:
                break
            pix = page.get_pixmap(dpi=110)
            ctx.asset(f"{p.stem}_page{i + 1:03d}.png", data=pix.tobytes("png"), origin=f"{p.name} page render")
        ctx.notes.append(f"{p.name}: little selectable text (scanned?). Page renders saved in assets/; read them visually.")
    ctx.section(f"PDF: {p.name} ({len(doc)} pages)", "\n\n".join(pages))


def do_docx(p, ctx):
    import docx
    d = docx.Document(str(p))
    lines = []
    for para in d.paragraphs:
        t = para.text.strip()
        if not t:
            continue
        style = (para.style.name or "").lower()
        if style.startswith("heading"):
            lvl = re.findall(r"\d", style)
            lines.append("#" * (int(lvl[0]) + 2 if lvl else 3) + " " + t)
        elif "list" in style:
            lines.append(f"- {t}")
        else:
            lines.append(t)
    for ti, table in enumerate(d.tables):
        lines.append(f"[table {ti + 1}]\n" + "\n".join(md_table([[c.text.strip() for c in row.cells] for row in table.rows])))
    ctx.section(f"Word: {p.name}", "\n\n".join(lines))
    _zip_media(p, "word/media/", ctx)


def do_pptx(p, ctx):
    from pptx import Presentation
    prs = Presentation(str(p))
    out = []
    for i, slide in enumerate(prs.slides, 1):
        texts = []
        for sh in slide.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                texts.append(sh.text_frame.text.strip())
            if getattr(sh, "has_table", False) and sh.has_table:
                texts.append("\n".join(md_table([[c.text for c in r.cells] for r in sh.table.rows])))
        n = slide.notes_slide.notes_text_frame.text.strip() if slide.has_notes_slide else ""
        out.append(f"[slide {i}]\n" + "\n".join(texts) + (f"\n(notes) {n}" if n else ""))
    ctx.section(f"PowerPoint: {p.name} ({len(prs.slides)} slides)", "\n\n".join(out))
    _zip_media(p, "ppt/media/", ctx)


def do_xlsx(p, ctx):
    import openpyxl
    wb = openpyxl.load_workbook(str(p), data_only=True, read_only=True)
    parts = []
    for ws in wb.worksheets:
        rows = []
        for r in ws.iter_rows(values_only=True):
            if any(v is not None for v in r):
                rows.append(["" if v is None else str(v) for v in r])
            if len(rows) >= 200:
                rows.append(["… (truncated at 200 rows)"])
                break
        parts.append(f"### Sheet: {ws.title}\n" + "\n".join(md_table(rows)))
    ctx.section(f"Excel: {p.name}", "\n\n".join(parts))


def do_csv(p, ctx):
    import csv
    with open(p, newline="", encoding="utf-8", errors="replace") as fh:
        rows = [r for _, r in zip(range(201), csv.reader(fh))]
    ctx.section(f"CSV: {p.name}", "\n".join(md_table(rows)))


def do_text(p, ctx):
    t = p.read_text(encoding="utf-8", errors="replace")
    if len(t) > 200_000:
        t = t[:200_000] + "\n… (truncated)"
    ctx.section(f"Text: {p.name}", t)


def do_html_file(p, ctx):
    ctx.section(f"HTML: {p.name}", html_to_text(p.read_text(encoding="utf-8", errors="replace")))


def do_image(p, ctx):
    dest = p
    if p.suffix.lower() in {".heic", ".tif", ".tiff", ".bmp", ".webp"}:
        try:
            from PIL import Image
            with Image.open(p) as im:
                dest = ctx.assets / (p.stem + ".png")
                im.convert("RGB").save(dest)
            ctx.manifest.append({"path": str(dest), "from": p.name})
        except Exception:
            dest = ctx.asset(p.name, src_path=p, origin="input image")
    else:
        dest = ctx.asset(p.name, src_path=p, origin="input image")
    ctx.section(f"Image: {p.name}", f"Saved as `{dest}`. Look at it to describe its content and decide where it fits.")


# ------------------------------------------------------------ video/audio

def transcribe(audio, ctx, label):
    """Try local speech-to-text engines in order. Returns text or None."""
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("small", compute_type="int8")
        segs, info = model.transcribe(str(audio))
        return "\n".join(f"[{s.start:6.0f}s] {s.text.strip()}" for s in segs)
    except ImportError:
        pass
    except Exception as e:
        ctx.notes.append(f"faster-whisper failed on {label}: {e}")
    if have("whisper"):
        r = run(["whisper", str(audio), "--model", "small", "--output_format", "txt",
                 "--output_dir", str(ctx.out)], timeout=3600)
        txt = ctx.out / (Path(audio).stem + ".txt")
        if r.returncode == 0 and txt.exists():
            return txt.read_text(encoding="utf-8")
    ctx.notes.append(
        f"{label}: no transcript (no speech-to-text engine installed). "
        "Install one with:  <SKILL_DIR>/scripts/ppt setup --with-transcribe")
    return None


def do_video(p, ctx, max_frames=24):
    if not have("ffmpeg"):
        ctx.notes.append(f"{p.name}: ffmpeg not installed, cannot read video. Install ffmpeg (brew/apt/winget install ffmpeg).")
        return
    dur = 0.0
    if have("ffprobe"):
        r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)])
        try:
            dur = float(r.stdout.strip())
        except ValueError:
            pass
    fdir = ctx.assets / f"{p.stem}_frames"
    fdir.mkdir(exist_ok=True)
    # scene-change frames first, then evenly spaced as fallback
    run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-vf", "select='gt(scene,0.35)',scale=1280:-2",
         "-vsync", "vfr", "-frames:v", str(max_frames), str(fdir / "scene_%03d.jpg")])
    frames = sorted(fdir.glob("*.jpg"))
    if len(frames) < 6 and dur > 0:
        step = max(dur / 12, 1)
        run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-vf", f"fps=1/{step:.2f},scale=1280:-2",
             "-frames:v", "12", str(fdir / "even_%03d.jpg")])
        frames = sorted(fdir.glob("*.jpg"))
    for f in frames:
        ctx.manifest.append({"path": str(f), "from": f"{p.name} frame"})
    body = [f"Duration: {dur:.0f}s. {len(frames)} key frames in `{fdir}` — look at them."]
    # embedded subtitles?
    srt = ctx.out / f"{p.stem}.srt"
    r = run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(p), "-map", "0:s:0", str(srt)])
    if r.returncode == 0 and srt.exists() and srt.stat().st_size > 0:
        body.append("### Subtitles\n" + srt_to_text(srt.read_text(encoding="utf-8", errors="replace")))
    else:
        wav = ctx.out / f"{p.stem}.wav"
        r = run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(p), "-vn", "-ac", "1", "-ar", "16000", str(wav)])
        if r.returncode == 0 and wav.exists():
            tr = transcribe(wav, ctx, p.name)
            if tr:
                body.append("### Transcript\n" + tr)
        else:
            body.append("(no audio track)")
    ctx.section(f"Video: {p.name}", "\n\n".join(body))


def do_audio(p, ctx):
    src = p
    if have("ffmpeg"):
        wav = ctx.out / f"{p.stem}.wav"
        if run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(p), "-ac", "1", "-ar", "16000", str(wav)]).returncode == 0:
            src = wav
    tr = transcribe(src, ctx, p.name)
    ctx.section(f"Audio: {p.name}", tr or "(no transcript available)")


# -------------------------------------------------------------------- URLs

def do_url(url, ctx):
    if re.search(r"(youtube\.com|youtu\.be|vimeo\.com|tiktok\.com|instagram\.com)", url):
        if not have("yt-dlp"):
            ctx.notes.append(f"{url}: install yt-dlp to read video links (pip/brew install yt-dlp).")
            return
        vdir = ctx.out / "downloads"
        vdir.mkdir(exist_ok=True)
        r = run(["yt-dlp", "-f", "best[height<=720]/best", "--write-auto-subs", "--write-subs",
                 "--sub-langs", "id,en,.*", "--sub-format", "vtt", "--convert-subs", "srt",
                 "-o", str(vdir / "%(id)s.%(ext)s"), "--print", "after_move:filepath",
                 "--print", "title", "--no-simulate", url], timeout=1800)
        lines = [x for x in r.stdout.strip().splitlines() if x]
        if r.returncode != 0 or not lines:
            ctx.notes.append(f"{url}: download failed: {r.stderr.strip()[-300:]}")
            return
        title, vpath = lines[0], Path(lines[-1])
        ctx.section(f"Link: {title}", f"Source: {url}")
        subs = sorted(vdir.glob(f"{vpath.stem}*.srt"))
        if subs:
            ctx.section(f"Subtitles: {title}", srt_to_text(subs[0].read_text(encoding="utf-8", errors="replace")))
            do_video_frames_only(vpath, ctx)
        else:
            do_video(vpath, ctx)
        return
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ppt-maker)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        ctype = resp.headers.get("Content-Type", "")
        data = resp.read()
    name = re.sub(r"[^A-Za-z0-9]+", "_", url.split("//")[-1])[:60]
    if "pdf" in ctype:
        f = ctx.out / f"{name}.pdf"
        f.write_bytes(data)
        do_pdf(f, ctx)
    elif ctype.startswith("image/"):
        ctx.asset(name + "." + ctype.split("/")[-1].split(";")[0], data=data, origin=url)
    else:
        ctx.section(f"Web page: {url}", html_to_text(data.decode("utf-8", errors="replace")))


def do_video_frames_only(p, ctx):
    if not have("ffmpeg"):
        return
    fdir = ctx.assets / f"{p.stem}_frames"
    fdir.mkdir(exist_ok=True)
    run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-vf", "select='gt(scene,0.35)',scale=1280:-2",
         "-vsync", "vfr", "-frames:v", "24", str(fdir / "scene_%03d.jpg")])
    for f in sorted(fdir.glob("*.jpg")):
        ctx.manifest.append({"path": str(f), "from": f"{p.name} frame"})


# ------------------------------------------------------------------ utils

def md_table(rows):
    rows = [r for r in rows if r]
    if not rows:
        return []
    width = max(len(r) for r in rows)
    rows = [[str(c).replace("|", "/").replace("\n", " ") for c in r] + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return out


def html_to_text(s):
    s = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header).*?</\1>", " ", s)
    s = re.sub(r"(?i)<h([1-6])[^>]*>", lambda m: "\n\n" + "#" * int(m.group(1)) + " ", s)
    s = re.sub(r"(?i)<(br|/p|/div|/li|/h[1-6]|/tr)>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "\n- ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()[:150_000]


def srt_to_text(s):
    out, last = [], None
    for line in s.splitlines():
        line = line.strip()
        if not line or line.isdigit() or "-->" in line or line == last:
            continue
        line = re.sub(r"<[^>]+>", "", line)
        out.append(line)
        last = line
    return " ".join(out)


def _zip_media(p, prefix, ctx):
    try:
        with zipfile.ZipFile(p) as z:
            for n in z.namelist():
                if n.startswith(prefix) and Path(n).suffix.lower() in IMAGE_EXT | {".emf", ".wmf"}:
                    data = z.read(n)
                    if len(data) >= MIN_IMG_BYTES and Path(n).suffix.lower() not in {".emf", ".wmf"}:
                        ctx.asset(f"{p.stem}_{Path(n).name}", data=data, origin=p.name)
    except zipfile.BadZipFile:
        pass


HANDLERS = {
    ".pdf": do_pdf, ".docx": do_docx, ".pptx": do_pptx, ".xlsx": do_xlsx, ".xlsm": do_xlsx,
    ".csv": do_csv, ".tsv": do_csv, ".html": do_html_file, ".htm": do_html_file,
}


def handle_path(p, ctx):
    ext = p.suffix.lower()
    try:
        if ext in HANDLERS:
            HANDLERS[ext](p, ctx)
        elif ext in IMAGE_EXT:
            do_image(p, ctx)
        elif ext in VIDEO_EXT:
            do_video(p, ctx)
        elif ext in AUDIO_EXT:
            do_audio(p, ctx)
        elif ext in TEXT_EXT or ext == "":
            do_text(p, ctx)
        elif ext in {".doc", ".ppt", ".xls", ".odt", ".odp", ".ods", ".rtf", ".pages", ".key"}:
            conv = convert_legacy(p, ctx)
            if conv:
                handle_path(conv, ctx)
        else:
            ctx.notes.append(f"{p.name}: unsupported type {ext}; open it yourself if you can.")
    except Exception as e:  # keep going with other inputs
        ctx.notes.append(f"{p.name}: failed to read ({type(e).__name__}: {e})")


def convert_legacy(p, ctx):
    soffice = find_soffice()
    if not soffice:
        ctx.notes.append(f"{p.name}: old/other office format; install LibreOffice to convert it.")
        return None
    target = {".doc": "docx", ".odt": "docx", ".rtf": "docx", ".pages": "docx",
              ".ppt": "pptx", ".odp": "pptx", ".key": "pptx", ".xls": "xlsx", ".ods": "xlsx"}[p.suffix.lower()]
    run([soffice, "--headless", "--convert-to", target, "--outdir", str(ctx.out), str(p)], timeout=300)
    out = ctx.out / f"{p.stem}.{target}"
    return out if out.exists() else None


def find_soffice():
    for c in ("soffice", "libreoffice"):
        if have(c):
            return shutil.which(c)
    for c in ("/Applications/LibreOffice.app/Contents/MacOS/soffice",
              r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if Path(c).exists():
            return c
    return None


def extract(inputs, out):
    ctx = Ctx(out)
    for raw in inputs:
        if re.match(r"^https?://", raw):
            try:
                do_url(raw, ctx)
            except Exception as e:
                ctx.notes.append(f"{raw}: failed to fetch ({e})")
            continue
        p = Path(raw).expanduser()
        if p.is_dir():
            for f in sorted(x for x in p.rglob("*") if x.is_file() and not x.name.startswith(".")):
                handle_path(f, ctx)
        elif p.exists():
            handle_path(p, ctx)
        else:
            ctx.notes.append(f"{raw}: not found")
    content = "# Extracted material\n"
    if ctx.notes:
        content += "\n## Notes for the agent\n\n" + "\n".join(f"- {n}" for n in ctx.notes) + "\n"
    content += "".join(ctx.parts)
    (ctx.out / "content.md").write_text(content, encoding="utf-8")
    (ctx.out / "manifest.json").write_text(json.dumps({"inputs": inputs, "assets": ctx.manifest,
                                                       "notes": ctx.notes}, indent=2), encoding="utf-8")
    print(f"content.md: {ctx.out / 'content.md'} ({len(content):,} chars)")
    print(f"assets: {len(ctx.manifest)} files in {ctx.assets}")
    for n in ctx.notes:
        print(f"NOTE  {n}")
    return 0
