# spec.json reference

```json
{
  "meta": {"title": "…", "author": "…", "footer": "Company · Confidential", "slide_numbers": true},
  "theme": "modern",
  "template": null,
  "slides": [ { "layout": "title", … }, … ]
}
```

- **theme**: one of the ready-made designs (`ppt designs`): `modern`, `akademik`, `korporat`, `minimal`,
  `editorial`, `gelap`, `alam`, `ceria` (old names such as `corporate-blue` or `academic` still work).
  Or an object on top of a design:
  `{"base": "gelap", "colors": {"primary": "E11D48"}, "fonts": {"heading": "Georgia"}}`.
  Color keys: `bg, surface, text, muted, line, primary, accent, hero_bg, hero_text` (hex, no `#` needed).
  For brand colors, set at least `primary` (and `hero_bg` for title/section/closing backgrounds).
  The design does all placement: titles sit at one fixed place, text is measured with the real font
  and sized to fit (body ≥ 14 pt), short content is enlarged and centred, boxes in a row share one
  height. Optional per slide: `"kicker": "small label above the title"`; on `chart` with bullets,
  `"side_title"` (default "Poin penting"); on `cards`, `"icon"` per item (a short label such as "X1").
- **template**: path to the user's `.pptx`/`.potx`. Its slide size, layouts, colors and fonts are
  used; `theme` colors given as an object still override. Its existing slides are removed unless
  `"keep_template_slides": true`.
- **frame**: path to a `frame.json` made from a design image (see image-template.md). The
  frame's decoration goes on the slide master; layouts stay inside its title/content areas;
  its `colors`/`fonts` win over `theme`. Use either `template` or `frame`, not both.
  A slide can pick a frame variant with `"variant": "name"`; title/section/closing slides
  use the `hero` variant automatically when it exists. In frame mode `meta.footer` and
  `meta.slide_numbers` only apply through the frame's `footer_text` / `slide_number` elements.
- Paths (images, template, frame) may be absolute or relative to spec.json.
- Every slide accepts `"notes": "speaker notes"`.

## Layouts

| layout | fields |
|--------|--------|
| `title` | `title`, `subtitle`, `author`, `date`, `image` (optional, right half) |
| `section` | `title`, `subtitle`, `number` ("01") |
| `agenda` | `title`, `items`: [string] (≤10) |
| `bullets` | `title`, `bullets`: [string or `{"text": "…", "sub": ["…"]}`] (≤6) |
| `two-column` | `title`, `left` / `right`: `{heading, bullets \| text, image}` |
| `comparison` | same as two-column, drawn as two panels with "vs" (left = before/A, right = after/B) |
| `image-left` / `image-right` | `title`, `image`, `bullets` or `text`, `caption`, `fit`: `cover` (crop, default) \| `contain` (whole image, for screenshots/diagrams) |
| `image-full` | `image`, `title`, `caption` |
| `quote` | `quote`, `author` |
| `stats` | `title`, `stats`: [`{value, label}`] (2–4), `caption` |
| `chart` | `title`, `chart`: `{type, categories, series: [{name, values}]}`, optional `bullets`/`text` beside it, `caption`. `type`: `column`, `bar`, `stacked`, `line`, `area`, `pie`, `doughnut`. Values must be numbers, one per category. `data_labels`: true/false |
| `table` | `title`, `columns`: [string], `rows`: [[string]] (≤8 rows) |
| `timeline` | `title`, `items`: [`{date, title, text}`] (≤6) |
| `process` | `title`, `steps`: [`{title, text}`] (≤6) |
| `cards` | `title`, `items`: [`{title, text, icon, image}`] (≤6; `icon` = short text or emoji in the badge) |
| `closing` | `title`, `subtitle`, `contact` |

## Example

See `examples/demo/spec.json` in the repository: every layout in one deck.
