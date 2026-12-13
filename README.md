# ppt-maker

**Skill AI untuk bikin PowerPoint dari input apa saja** — gambar, PDF, Word, Excel,
PPT lama, catatan, video, audio, link YouTube/web. Skill ini menanyakan dulu tujuan,
audiens, tema, template, dan panjang presentasi, lalu menyusun alur, membuat `.pptx`
yang sudah didesain, memeriksa hasilnya secara visual, dan (opsional) mengekspor PDF.

Satu skill, jalan di banyak agent: **Claude Code, Codex, Antigravity, Gemini CLI**,
dan agent lain yang mendukung standar Agent Skills (`SKILL.md`).

> **PPT-Maker adalah milik [Fariz Akbar Shalahhuddin](https://farizakbar.com)** ([@isneverdead](https://github.com/isneverdead)).
> Gratis dipakai siapa saja. Kalau Anda memakainya, **tolong beri ⭐ star ke
> [repo ini](https://github.com/isneverdead/PPT-Maker)** — itu bentuk terima kasih yang
> paling membantu. **Dilarang memperjualbelikan** PPT-Maker (atau versi ubahannya) tanpa
> izin tertulis dari saya. Lihat [Lisensi](#lisensi).

## Instal — cukup dengan prompt

Tempel ini ke agent AI Anda (Claude Code / Codex / Antigravity) — atau buka https://ppt.stepphanie.com:

```
Install skill ppt-maker: baca https://ppt.stepphanie.com/install dan ikuti langkahnya.
```

Atau jalankan sendiri:

```bash
curl -fsSL https://ppt.stepphanie.com/install.sh | bash
```

```powershell
irm https://ppt.stepphanie.com/install.ps1 | iex
```

Khusus Claude Code, bisa juga lewat plugin:
`/plugin marketplace add isneverdead/PPT-Maker` lalu `/plugin install ppt-maker@ppt-maker`.

Butuh: Python 3.9+ dan git. Opsional: LibreOffice (preview & PDF), ffmpeg (video/audio),
yt-dlp (link video), faster-whisper (transkrip suara).

## Cara pakai

Setelah instal, buka chat baru di agent Anda:

> Buatkan PPT dari laporan.pdf dan foto-foto di folder ini

> Bikin slide pitching dari video ini: https://youtu.be/…

> Ubah dokumen Word ini jadi presentasi 10 slide pakai template perusahaan saya (template.pptx)

Agent akan bertanya singkat (tujuan, audiens, tema, template, jumlah slide, bahasa,
speaker notes), menunjukkan outline, lalu membuat file `.pptx`.

**Delapan desain siap pakai:** Modern, Akademik, Korporat, Minimal, Editorial, Gelap, Alam, Ceria.
Lihat dan pilih di **https://ppt.stepphanie.com/designs**, lalu cukup bilang "pakai desain 2".
Penataan, ukuran huruf, dan warna diatur otomatis sehingga hasilnya rapi apa pun isinya.
Bisa juga warna brand sendiri di atas desain mana pun, atau template `.pptx/.potx` milik Anda — **atau cukup gambar contoh slide**: header,
footer, border, garis, logo, latar dan font diukur dari gambar lalu dipasang di slide master,
sehingga seragam di semua slide (dicek per piksel terhadap gambar aslinya).

> Ini contoh desain slide kami (screenshot terlampir), buatkan 12 slide dari laporan.pdf dengan desain persis seperti itu

**17 layout:** title, section, agenda, bullets, two-column, comparison, image-left,
image-right, image-full, quote, stats, chart (bar/line/pie/…), table, timeline,
process, cards, closing.

## Update otomatis

Instalasi menyimpan satu salinan repo di `~/.ppt-maker` dan menautkannya (symlink /
junction) ke folder skill setiap agent. Saat skill dipakai, ia mengecek GitHub
maksimal sekali sehari dan menjalankan `git pull` sendiri — semua agent langsung
memakai versi baru. Perubahan lokal tidak pernah ditimpa.

Paksa update: `~/.ppt-maker/skills/ppt-maker/scripts/ppt update --force`

## Untuk maintainer: merilis update

```bash
tools/release.sh 1.3.0 "Tambah desain ocean, perbaiki layout timeline"
```

Script itu menaikkan `skills/ppt-maker/VERSION` dan versi plugin, menambah entri
`CHANGELOG.md`, commit, tag, dan push. Pengguna menerima update dalam ≤ 24 jam.
Tulis entri changelog untuk agent juga: agent membacanya setelah update.

## Struktur

```
install.sh / install.ps1 / uninstall.sh   installer lintas OS
INSTALL.md                                instruksi instal untuk agent
skills/ppt-maker/
  SKILL.md                                alur kerja yang dibaca agent
  references/                             interview, storytelling, format spec.json
  assets/themes.json                      delapan desain siap pakai
  assets/designs/                         gambar galeri desain (ppt gallery)
  scripts/ppt, ppt.ps1                    launcher (membuat venv sendiri)
  scripts/pptmaker/                       extract, build, render, update
examples/demo/spec.json                   contoh semua layout
```

Tema kustom tanpa mengubah repo: taruh file JSON di `~/.ppt-maker/themes/`
(tidak tertimpa saat update).

## Lisensi

Hak cipta © 2026 [Fariz Akbar Shalahhuddin](https://farizakbar.com) ([@isneverdead](https://github.com/isneverdead)). Lisensi: **PPT-Maker License
(Free Use, No Sale)** — lihat [LICENSE](LICENSE).

- ✅ Boleh dipakai gratis (pribadi, sekolah, kantor), diubah, dan dibagikan gratis, asalkan nama
  pemilik dan tautan repo ini tetap dicantumkan.
- ❌ Dilarang dijual, disewakan, dimasukkan ke produk/kursus/template berbayar, atau dijadikan
  layanan berbayar tanpa izin tertulis dari saya.
- Presentasi yang Anda buat dengan PPT-Maker sepenuhnya milik Anda.

Kalau bermanfaat, **beri ⭐ star ke repo ini** ya. Terima kasih!

## Pembuat

Dibuat dan dirawat oleh **Fariz Akbar Shalahhuddin**. Kenali saya lebih jauh di **[farizakbar.com](https://farizakbar.com)**.
