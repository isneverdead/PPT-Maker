# Copying a design from an image (frame mode)

Use this when the user gives a **picture** of the slide design they want (a screenshot,
a photo of a slide, a mock-up, a Canva/Figma export, a PDF page render), or describes
the fixed decoration in words ("navy header 1.5 cm, gold line under it, page number
bottom right"). The goal: every slide carries exactly the same header, footer, borders,
lines, logo and background as the design, measured to the pixel.

The decoration becomes a **frame** (`frame.json`). The builder puts it on the PowerPoint
**slide master**, so it is identical on every slide and the user can still edit it in
View → Slide Master. The slide number is a real auto-numbering field.

## Loop

1. **Analyze** each design image (use the highest-resolution copy you have):
   ```
   ppt analyze-template design.png -o ppt_work/<name>/frame
   ```
   If there is a separate cover/title-slide design, add it as the `hero` variant:
   ```
   ppt analyze-template cover.png --variant hero --into ppt_work/<name>/frame/frame.json
   ```
   (`title`, `section`, `closing` slides use `hero` automatically. Other variant names
   can be picked per slide with `"variant": "<name>"`.)

2. **Look at `annotated.png`** (and `hero_annotated.png`). Boxes: green = shapes,
   blue = kept decoration (copied pixel-exact as an image), red = sample content that
   will be removed, magenta = border, yellow dashed = TITLE area, purple dashed = CONTENT area.
   Fix `frame.json` where the analyzer guessed wrong:
   - a red box that is really decoration (a logo, a tagline, a pattern) → `"keep": true`
   - a blue box that is really sample content (placeholder text, a sample photo) → `"keep": false`
   - small company text in a footer you want editable → replace the crop with
     `{"type": "footer_text", ...}` and set `meta.footer` in the spec
   - wrong title/content area → edit `title` / `content` (percent of the slide)
   - colours used by charts, cards, bullets → `colors` (`primary`, `accent`, `accent2`,
     `text`, `muted`, `surface`)

3. **Fonts.** Read the sample title in the image yourself, then:
   ```
   ppt match-font design.png --text "The Sample Title" --box <title.sample_text_box values>
   ```
   Put the best family in `title.font` (prefer one tagged `[safe]` if it is within ~0.03:
   the audience's PC must have the font), `bold` from the style, `size_pt` from the result.
   Do the same for body text and set `fonts.body` (and `fonts.heading`) in `frame.json`.

4. **Test the decoration** (renders the frame alone and compares every pixel outside the
   title/content areas):
   ```
   ppt frame-test ppt_work/<name>/frame/frame.json            # and --variant hero
   ```
   It prints the match %, the worst areas with reference vs rendered colours, and writes
   `*-compare.png` (reference | rendered | red = different). Look at it. Fix and repeat until
   **≥ 98.5 %** (flat designs) / **≥ 96 %** (photos, textures). Typical fixes: nudge a shape's
   x/y/w/h, correct a colour, add a missed thin line, set `"keep": true` on a lost logo.

5. **Test the title** with the sample text from the image, and let it line itself up:
   ```
   ppt frame-test frame.json --title "The Sample Title" --fix
   ```
   Run it again until the offset is `+0px, +0px`. If it warns that a font was substituted,
   the renderer lacks that font: alignment is skipped; trust `match-font` and say so.

6. **Raster fallback.** For photographic or textured backgrounds the analyzer also writes
   `frame.plate.json` (the image itself, sample content painted out, as the background).
   Run `frame-test` on both and use the higher score; prefer the vector `frame.json` when
   they are close (sharper and editable).

7. Build with `"frame": "ppt_work/<name>/frame/frame.json"` in spec.json instead of
   `"theme"`/`"template"`, then `preview`, and check one slide against the design:
   ```
   ppt compare deck.pptx --ref design.png --slide 2 --frame frame.json
   ```

Tell the user the final match % per design image.

## Designs on photos, screenshots, several sample slides

If the design has a photo/texture background, logos over it, or the user sends several sample
slides (cover, section, content…), give **all images in one call**:
```
ppt analyze-template cover.png overview.png --names hero,section -o ppt_work/<name>/frame
```
(`--names`: `hero` = title/closing slides, `section` = section slides, `default` = content slides;
it picks the photo analysis by itself for a photo background.) It:
- trims dark screenshot borders and normalises every image to 1920×1080;
- cuts each **logo with transparency** from the image where the background behind it is smoothest,
  finds it in the other images, and places it at **one position on every slide** (it prints how far
  each image deviated — tell the user, e.g. "in your section slide the right logos were 8 px lower;
  unified to the cover");
- finds flat **panels/cards** (colour, corner radius, shadow) and **text slots** per image:
  `kicker`, `title`, `subtitle`, `meta` (box, alignment, colour, underline, exact line pitch);
- writes `plate_<name>.png` (the image with text and logos painted out) as each variant's
  background, and `ref_<name>.png` (use these for tests);
- with no content-slide example, makes content slides from the design's panel grown into a card
  below the logos, over the same photo (`"derived"` in frame.json — say so to the user).

Then: look at `annotated_<name>.png`; run `match-font` per slot on `ref_<name>.png` (one text line
per call) and set `font`, `bold`, `italic`, `size_pt` in `variants.<name>.slots.<slot>`; then
```
ppt frame-test frame.json --variant section --text "kicker=PROJECT OVERVIEW" --text "title=..." \
    --text 'subtitle=line one\nline two' --fix
```
until every slot reports `+0px, +0px` (two rounds is typical). A spec slide fills slots from
`kicker` (or `number`), `title`, `subtitle`, and `author · date` / `contact` (meta).

## frame.json

All positions are **percent of the slide** (x, w of the width; y, h of the height).

```json
{
  "reference": "design.png",
  "size": {"width_in": 13.333, "height_in": 7.5},
  "colors": {"bg": "FFFFFF", "text": "222222", "primary": "14295A", "accent": "E8A317"},
  "fonts": {"heading": "Arial", "body": "Calibri"},
  "background": {"color": "FFFFFF"},
  "elements": [
    {"type": "rect", "x": 0, "y": 0, "w": 100, "h": 14, "color": "14295A"},
    {"type": "rect", "x": 0, "y": 14, "w": 100, "h": 0.7, "color": "E8A317"},
    {"type": "crop", "src": "crops/g1.png", "x": 90.1, "y": 3.1, "w": 4.4, "h": 7.9, "keep": true},
    {"type": "slide_number", "x": 87, "y": 95.6, "w": 8, "h": 3.6, "size_pt": 12, "color": "5B6577", "align": "right"}
  ],
  "title": {"x": 4.3, "y": 0, "w": 84, "h": 14, "font": "Arial", "size_pt": 29, "color": "FFFFFF",
            "bold": true, "align": "left", "anchor": "middle", "on_band": true},
  "content": {"x": 4.8, "y": 19, "w": 90.3, "h": 71},
  "variants": {"hero": {"background": {...}, "elements": [...], "title": {...}, "content": {...}}}
}
```

Element types:

| type | fields |
|------|--------|
| `rect`, `rounded`, `ellipse` | `x y w h`, `color` or `gradient`, `opacity` (%), `radius` (% of short side), `line_color`, `line_pt`, `rotation` |
| `border` | `inset` or `inset_x`/`inset_y` (%), `width_pt`, `color`, `radius` |
| `line` | `x1 y1 x2 y2`, `width_pt`, `color` |
| `image` | `src`, `x y w h` (stretched to the box) |
| `crop` | `src` (cut by the analyzer) or `box` from `reference`; `keep: false` = not drawn |
| `text` | `text`, `x y w h`, `font`, `size_pt`, `color`, `bold`, `italic`, `align`, `anchor`, `upper` |
| `footer_text` | like `text`, shows `meta.footer` from the spec |
| `slide_number` | like `text`, auto-numbering field; `prefix` e.g. "Hal. " |

`background`: `{"color"}`, `{"gradient": {"angle": 90, "stops": [["5B1E8A", 0], ["1E40AF", 100]]}}`
(angle clockwise from left→right) or `{"image": "plate.png"}`.

`title.on_band: true` means the title sits inside a header band; the full-width layouts then
stay inside the content area.

## Only a description, no image

Write `frame.json` yourself from the user's words (convert cm/px to percent:
x% = cm / 33.867 × 100 and y% = cm / 19.05 × 100 on a 16:9 slide), `frame-test` it without
`--ref` to render it, look at `test-default/frame-test.png`, and show it to the user before
building the deck.
