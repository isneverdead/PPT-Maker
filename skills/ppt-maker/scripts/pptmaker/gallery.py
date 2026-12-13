"""Preview images of every ready-made design, so users can pick one by looking at it.

ppt gallery -o DIR  ->  DIR/<design>.jpg (four sample slides) and DIR/gallery.jpg (all designs, numbered)
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .build import build
from .render import preview
from .themes import all_themes

SAMPLE = [
    {"layout": "title", "kicker": "Laporan Tahunan 2026", "title": "Program Literasi Digital untuk 120 Desa",
     "subtitle": "Hasil, pelajaran, dan rencana tahun depan", "author": "Tim Program", "date": "Desember 2026"},
    {"layout": "stats", "title": "Tiga angka yang paling penting",
     "stats": [{"value": "120", "label": "Desa ikut program di 6 kabupaten"},
               {"value": "8.400", "label": "Warga lulus pelatihan dasar"},
               {"value": "+41%", "label": "Kenaikan transaksi UMKM digital"}]},
    {"layout": "chart", "title": "Peserta naik setiap kuartal",
     "chart": {"type": "column", "categories": ["Q1", "Q2", "Q3", "Q4"],
               "series": [{"name": "Peserta", "values": [1200, 1850, 2400, 2950]}]},
     "bullets": ["Q4 tertinggi sepanjang program", "Relawan lokal jadi kunci", "Biaya per peserta turun 18%"]},
    {"layout": "cards", "title": "Yang membuat program berhasil",
     "items": [{"title": "Relawan desa", "text": "Pelatih dari warga sendiri, dipercaya dan selalu ada."},
               {"title": "Materi praktis", "text": "Langsung dipakai: jualan online, bayar digital, cek hoaks."},
               {"title": "Pendampingan", "text": "Grup tanya jawab aktif tiga bulan setelah pelatihan."}]},
]


def _label_font(size):
    for name in ("Aptos-Bold.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def gallery(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    themes = all_themes()
    tiles = []
    with tempfile.TemporaryDirectory() as tmp:
        for k, (name, t) in enumerate(themes.items(), 1):
            spec = Path(tmp) / f"{name}.json"
            spec.write_text(json.dumps({"meta": {"footer": "Contoh desain " + t.get("label", name)},
                                        "theme": name, "slides": SAMPLE}), encoding="utf-8")
            deck = Path(tmp) / f"{name}.pptx"
            build(spec, deck)
            pv = Path(tmp) / f"{name}_pv"
            preview(deck, pv)
            shots = sorted(pv.glob("slide-*.png"))[:4]
            ims = [Image.open(p).convert("RGB") for p in shots]
            w, h = ims[0].size
            gap = 16
            sheet = Image.new("RGB", (2 * w + 3 * gap, 2 * h + 3 * gap + 70), "#E9ECEF")
            d = ImageDraw.Draw(sheet)
            d.text((gap, 18), f"{k}. {t.get('label', name)}  ({name})", fill="#111111", font=_label_font(30))
            for j, im in enumerate(ims):
                sheet.paste(im, (gap + (j % 2) * (w + gap), 70 + gap + (j // 2) * (h + gap)))
            path = out / f"{name}.jpg"
            sheet.save(path, quality=86, optimize=True)
            tiles.append(sheet)
            print(f"{k}. {name}: {path}")
    # all designs in one image, two per row
    tw, th = tiles[0].size
    scale = 0.5
    sw, sh = int(tw * scale), int(th * scale)
    cols = 2
    rows = (len(tiles) + cols - 1) // cols
    big = Image.new("RGB", (cols * sw, rows * sh), "#E9ECEF")
    for k, tile in enumerate(tiles):
        big.paste(tile.resize((sw, sh), Image.LANCZOS), ((k % cols) * sw, (k // cols) * sh))
    big.save(out / "gallery.jpg", quality=86, optimize=True)
    print(f"gallery: {out / 'gallery.jpg'}")
    return 0
