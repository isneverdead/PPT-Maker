# Changelog

Newest first. The skill shows the entries above the user's installed version after an update,
so write each entry for the agent and the user: what changed and whether the workflow changed.

## 1.2.0 — 2026-12-13

- New: **eight ready-made designs** that look finished with any content: `modern`, `akademik`,
  `korporat`, `minimal`, `editorial`, `gelap`, `alam`, `ceria`. Users pick one by looking at
  `assets/designs/gallery.jpg` or https://ppt.stepphanie.com/designs and answering with a number.
- New design engine for theme mode: text is measured with the real font before it is drawn,
  titles always start at the same place, body text stays at 14 pt or more, short content is
  enlarged and centred instead of leaving half the slide empty, boxes in a row share one height,
  labels such as "Jenis: …" in bullets are bolded, process steps no longer use clipped chevrons,
  tables size their columns to the content.
- New commands: `ppt designs` (numbered list) and `ppt gallery -o DIR` (preview images).
- Workflow change: in the interview, show the gallery and let the user choose a design; pick the
  layout that matches the content (stats, chart, cards, process, timeline, table).
- Old theme names (`corporate-blue`, `academic`, …) still work and map to the closest new design.
  Template mode and image-template (frame) mode are unchanged.

## 1.1.0 — 2026-12-13

- New: copy a slide design from **a single image** (screenshot, mock-up, photo of a slide).
  `ppt analyze-template` measures the header, footer, borders, lines, logo, background
  (flat or gradient) into a `frame.json`; the builder puts it on the slide master so it is
  identical on every slide, with a real slide-number field.
- New: `ppt match-font` finds the font and size of the sample text; `ppt frame-test`
  compares the rendered frame with the image pixel by pixel and `--fix` lines the title up;
  `ppt compare` checks a finished slide against the design.
- New: a separate cover design becomes the `hero` variant (`--variant hero --into`), used by
  title/section/closing slides.
- Workflow change: the interview now offers "send a picture of the design" as a template
  option; see references/image-template.md. Spec gains `"frame"` and per-slide `"variant"`.
- Previews register the deck's fonts with LibreOffice and warn when a font had to be substituted.
- New: designs on photos and screenshots, from several sample slides at once
  (`ppt analyze-template cover.png section.png --names hero,section`): transparent logos placed
  identically on every slide, cards with shadow, text slots (kicker/title/subtitle/meta) aligned
  to the pixel with `frame-test --text SLOT=... --fix`, content slides derived from the design.
- Install address: https://ppt.stepphanie.com

## 1.0.0 — 2026-12-13

- First release: any input (PDF, Word, Excel, PowerPoint, images, video, audio, links) to a designed .pptx.
- Interview (goal, audience, theme, template, length), outline confirmation, build, visual check.
- 17 layouts, 10 theme presets, custom brand colors, user .pptx/.potx templates.
- Self-update from GitHub once a day.
