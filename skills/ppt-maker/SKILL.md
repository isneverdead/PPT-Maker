---
name: ppt-maker
description: >-
  Turns any input (images, PDFs, Word/Excel/PowerPoint files, text notes, videos,
  audio, YouTube or web links) into a finished, designed PowerPoint (.pptx) deck,
  and optionally a PDF. Interviews the user first about goal, audience, theme,
  template, language and length. Can copy a slide design pixel-accurately from a
  single image (header, footer, borders, logo, fonts) and apply it to every slide. Use this skill whenever the user asks to make,
  generate or redesign a presentation, PPT, PowerPoint, slides, slide deck, pitch
  deck or "bikin PPT/presentasi/slide", whatever the source material is.
---

# PPT Maker

You turn the user's material into a designed `.pptx`. You do the thinking
(story, wording, layout choice); the bundled CLI does the file work.

Talk to the user in **their** language (Indonesian if they write Indonesian).

## The CLI

Every command goes through one launcher in this skill's `scripts/` folder.
`<SKILL_DIR>` below is the folder this SKILL.md is in.

- macOS / Linux: `<SKILL_DIR>/scripts/ppt <command>`
- Windows: `powershell -ExecutionPolicy Bypass -File <SKILL_DIR>\scripts\ppt.ps1 <command>`

The first run creates its own Python environment in `~/.ppt-maker/.venv`
(about a minute). Commands: `update`, `doctor`, `extract`, `designs`, `gallery`, `themes`,
`inspect-template`, `analyze-template`, `match-font`, `frame-test`, `build`,
`preview`, `compare`, `export`. Add `--help` to any of them.

## Workflow

### 0. Check for updates (once per conversation)

```
<SKILL_DIR>/scripts/ppt update --quiet
```

It checks at most once a day and pulls the newest version from GitHub.
If it prints `UPDATED`, read this SKILL.md again before going on: the steps
may have changed. If it fails (offline), carry on.

### 1. Take in the material

Collect every file path, folder and link the user gave. Then:

```
<SKILL_DIR>/scripts/ppt extract <path-or-url> [more ...] -o ppt_work/<short-name>/extracted
```

It handles PDF, DOCX, PPTX, XLSX/CSV, TXT/MD/HTML/JSON, images, video
(key frames + transcript), audio (transcript) and URLs (web page text,
YouTube video + subtitles). It writes `content.md` (all text), `assets/`
(images, frames) and `manifest.json`.

- Read `content.md`.
- **Look at** the important images and video frames yourself (open them with
  your image viewing / file reading tool). Decide which ones belong in the deck.
- If it reports that a transcript could not be made, say so to the user and
  work from the frames and whatever else exists.
- If the user gave no material, only a topic, write the content from your own
  knowledge and say that you did.

### 2. Interview the user

Ask what you still need in **one round**, following
[references/interview.md](references/interview.md). Skip anything the user
already told you. Use your structured question tool if you have one
(for example AskUserQuestion); otherwise send one short numbered list with a
default for each item, so the user can answer "default" or only a few numbers.

The look comes from one of three sources. Ask which, unless it is obvious:

- **A ready-made design** (the default, and what most people want): let the user pick one of
  the eight designs by looking at them. Show the picture
  `<SKILL_DIR>/assets/designs/gallery.jpg` (open it with your image/file tool, or attach it), or
  give the link https://ppt.stepphanie.com/designs, and list the names with
  `<SKILL_DIR>/scripts/ppt designs`. The user answers with a number or a name; a design can take
  brand colours on top (`{"base": "modern", "colors": {"primary": "…"}}`). Every design is built
  to look finished with any content: you do not place, size or colour anything yourself. If the
  user does not choose, pick the one that fits the topic (thesis → `akademik`, board meeting →
  `korporat`, product launch → `gelap`) and say which.
- **Their own .pptx / .potx template**: run `<SKILL_DIR>/scripts/ppt inspect-template <file>`
  and build with `"template"`.
- **An image of a slide design** (screenshot, photo, mock-up, PDF page), or a description of
  the header/footer/border they want: follow
  [references/image-template.md](references/image-template.md) to measure it into a
  `frame.json`, test it pixel by pixel, and build with `"frame"`. Ask whether they also have a
  design for the cover/title slide (it becomes the `hero` variant). An image the user sends
  *as* the design is not content: do not put it on a slide.

If the user said "langsung saja" / "just do it" / gave everything, skip this.

### 3. Outline, then confirm

Write the storyline using [references/storytelling.md](references/storytelling.md):
one line per slide (number, layout, title, key message). Show it and ask
"OK, or what should change?". Skip the confirmation only if the user asked
you not to stop.

### 4. Write the spec and build

(Frame mode: finish the image-template loop first, so the frame scores ≥ 98.5 % before you
build the deck.)

Write `ppt_work/<short-name>/spec.json` following
[references/spec.md](references/spec.md) (all layouts and fields are there).
Use the extracted assets by path. Put speaker notes on every content slide when
the user wants them. Then:

```
<SKILL_DIR>/scripts/ppt build ppt_work/<short-name>/spec.json -o <output>.pptx
```

Fix every `ERROR` it prints. Treat every `WARN` (text too long, missing image,
too many bullets) as something to fix in the spec, then build again.

Pick the layout that matches the content, so the design can do its work: numbers → `stats`,
a trend → `chart`, 3–6 parallel ideas → `cards`, steps → `process`, dates → `timeline`, two sides →
`two-column` / `comparison`, rows of facts → `table`. Use `bullets` only for a short list. Keep
card and step text to one or two sentences; put the rest in the notes.

### 5. Check it visually

```
<SKILL_DIR>/scripts/ppt preview <output>.pptx
```

It renders the slides (needs LibreOffice) and writes one contact-sheet PNG.
Look at it. Fix overflowing or cramped text, bad crops, empty-looking slides,
low contrast; rebuild; look again. If LibreOffice is missing, `preview` says so:
tell the user once that installing it enables visual checking, and rely on the
build warnings.

### 6. Deliver

Give the path of the `.pptx`. For a PDF too:
`<SKILL_DIR>/scripts/ppt export <output>.pptx --pdf`.
Summarise in two or three lines: slide count, theme, and anything you assumed.
Offer one round of changes (edit `spec.json`, rebuild).

## Rules

- Never invent numbers, quotes or facts and present them as coming from the
  user's material. Mark your own additions or leave them out.
- One idea per slide. Titles say the takeaway ("Penjualan naik 32% di Q3"),
  not the topic ("Penjualan").
- At most 6 bullets per slide, at most ~12 words per bullet. Move detail to
  speaker notes.
- Prefer visual layouts (stats, chart, timeline, cards, image) over plain
  bullets whenever the content allows.
- Keep files the user did not ask to change untouched; write work files only in
  `ppt_work/`.
