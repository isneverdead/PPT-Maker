# Changelog

Newest first. The skill shows the entries above the user's installed version after an update,
so write each entry for the agent and the user: what changed and whether the workflow changed.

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
