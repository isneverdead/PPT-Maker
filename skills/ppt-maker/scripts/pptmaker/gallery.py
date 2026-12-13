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
    {"layout": "title", "kicker": "Rencana Bisnis 2027", "title": "Kedai Kopi Senja Siap Buka Tiga Cabang Baru",
     "subtitle": "Kinerja tahun ini dan langkah ekspansi berikutnya", "author": "Tim Manajemen", "date": "Januari 2027"},
    {"layout": "stats", "title": "Satu tahun dalam tiga angka",
     "stats": [{"value": "48 rb", "label": "Gelas terjual sepanjang tahun"},
               {"value": "4,8", "label": "Rating rata-rata dari pelanggan"},
               {"value": "+63%", "label": "Kenaikan pesanan lewat aplikasi"}]},
    {"layout": "chart", "title": "Penjualan naik setiap kuartal",
     "chart": {"type": "column", "categories": ["Q1", "Q2", "Q3", "Q4"],
               "series": [{"name": "Gelas", "values": [9200, 11400, 12800, 14600]}]},
     "bullets": ["Q4 tertinggi sejak kedai dibuka", "Menu musiman jadi pendorong", "Biaya bahan baku turun 9%"]},
    {"layout": "cards", "title": "Tiga alasan pelanggan kembali",
     "items": [{"title": "Rasa konsisten", "text": "Resep dan takaran yang sama di setiap gelas, setiap hari."},
               {"title": "Pelayanan cepat", "text": "Rata-rata pesanan siap dalam empat menit."},
               {"title": "Tempat nyaman", "text": "Ruang kerja tenang dengan colokan di setiap meja."}]},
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
