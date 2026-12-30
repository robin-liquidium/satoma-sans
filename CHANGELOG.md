# Changelog

## 0.403 — 2026-12-30

- Added ◉ (ordinals) and ▣ (runes) in every weight and italic.
- Ξ, ◎, ◉, ▣, and ⌘ are in the split stylesheet's Latin core (about 0.5 KB more per
  style), so pages with ether prices or a ⌘K hint no longer fetch the ~12 KB extended file.
  If you copy the split `@font-face` rules, update the font files and `unicode-range` together.
  Existing glyphs and spacing are unchanged. In the split files, these symbols are no
  longer kerned against extended letters such as ŀ.

## 0.402 — 2026-12-27

Text reflows slightly: spacing changed between many letters, at the same average width.

- Even letter spacing in every weight and italic. Open pairs such as "Ea", "Fi",
  "Lo", and "ta" sit closer; tight ones such as "ll", "nd", and "id" get more room.
- Even space around r: it sits closer to the letter before it, with more room after.
- Commas and periods sit closer after r and f.
- The tabular 1 has a foot, so it fills its slot instead of floating in columns.
  The proportional 1 keeps its shape and sits closer to a period or comma before it.
- Longer → ← ↑ ↓ and ↗, with a slightly larger head.

## 0.401 — 2026-12-25

- Added Ξ, ◎, Σ, ↔, and ⌘ in every weight and italic, so ether and solana amounts,
  formulas, and shortcuts no longer fall back to a system font. Existing glyphs are unchanged.

## 0.400 — 2026-12-25

Text reflows slightly: figures and punctuation are narrower than in 0.303.

- New figures in every weight and italic, drawn from scratch: an oval 0, round
  bowls on 2, 3, 5, 6, 8, and 9, and a narrower 4. The 1 keeps its flat flag.
  Superscripts and ½ ¼ ¾ are drawn at their own size to match.
- Closer number spacing. Regular's figures are 8% narrower on average, and
  tabular slots drop from 650 to 564 units. Pairs such as "7." and "47" are kerned.
  The tabular 1 has a longer flag, so 11 no longer falls apart in columns.
- New comma, semicolon, and curly quotes: a slanted cut with one soft corner and
  a slight taper. A closer period and a shorter hyphen. New ? & @ %.
- $ € ¢ keep their shapes, with slightly thicker stripes, and sit closer.
- Redrawn C, G, J, S, c, and s, with level-cut terminals and every accented form.
- Even letter rhythm: "ab" and "qr" are no longer squeezed, and T, X, Y, v, w,
  x, and y sit closer. The built-in tracking is now taken equally from both
  sides, so centred labels are truly centred.
- Added ₿, with the logo's bars at the left, and ← ↑ → ↓ ↗, also in the split stylesheet's Latin core.
- `ss01` now restores the previous straight comma, semicolon, and quotes; `ss03` restores the
  previous ampersand. Both sets' earlier alternates are gone.
- The audit runs the browser font sanitizer on every file and checks figure
  heights and tabular width. It checks styles in parallel.

## 0.303 — 2026-11-06

- WOFF2 files are about 13% smaller: they carry the standard OFL reference
  instead of the full license text and drop glyph names. Outlines, spacing,
  kerning, and features are unchanged; the audit compares every glyph and
  shapes every character pair in every WOFF2 against the TTF.
- New opt-in `satoma-sans-split.css` for English-only apps: a ~13 KB Latin core
  per style, with extended Latin and symbols fetched only when used. Kerning
  between a core and an extended character is not applied.
- Added a metric-matched `"Satoma Sans Fallback"` (local Arial) to reduce
  layout shift while the font loads.
- Raised lowercase t and its cedilla, caron, and comma-below forms to the
  700-unit cap/ascender height in all nine weights and their italics. Crossbars,
  terminals, and accent positions are preserved.
- Added ascender-height checks to the family audit, including accented t stems.
- Aligned ł and þ stems to the same height across weights and italics.
- Adjusted pair spacing where accents approach the taller stems.

## 0.302 — 2026-09-09

- First dedicated public repository and release package.
- Standalone, pinned-source font build and platform-independent audit paths.
- Complete upstream and Satoma copyright/license metadata, authors, and usage documentation.
- Reproducible release ZIP and a shared font build for the website.
- Official specimen site at satoma.robin.build, linked to GitHub and robin.build.
- Spacing, kerning, weights, and italic designs unchanged from 0.301. Normalized
  floating-point shear rounding across macOS/Linux; this moves one Black Italic
  ellipsis outline point by one font unit. All other outlines are unchanged.

## 0.301 — 2026-09-07

- Thin, Extra Light, and Light i/j dots match the period size, including related accented forms and fi.

## 0.300 — 2026-09-07

- Expanded to nine upright weights and nine real italic companions.
- Built the preferred tighter spacing into the font advances; default CSS tracking is zero.
- Added tabular figures and pair-specific spacing corrections.

## Earlier development

Albert Sans-derived geometric family with one-sided rounding, revised g/y
tails and Q diagonal, coordinated bowl/shoulder details, and optical density
adjustments. See the provenance document for the design changes.
