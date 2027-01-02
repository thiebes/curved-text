# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

### Added

- CI now checks rendering and both wheel and source installations on Linux,
  Windows and macOS. It also tests NumPy 1.20.0 and Matplotlib 3.5.0 together
  on Python 3.9 ([#105](https://github.com/thiebes/curved-text/issues/105)).
- The [compatibility policy](https://thiebes.github.io/curved-text/compatibility.html)
  describes the public API, platform support and deprecation process from
  1.0.0 onward
  ([#107](https://github.com/thiebes/curved-text/issues/107)).

### Changed

- Stabilize the public API before 1.0.0 ([#104](https://github.com/thiebes/curved-text/issues/104)).
  `get_text()` now returns the original label string. Text, font, and placement
  setters (including aliases) raise `ValueError` after creation. Remove and
  recreate a label to change these properties. Bulk updates reject fixed
  properties before applying mutable ones; `update_from()` is unsupported.
  Font getters return independent copies. The constructor rejects `position`
  and nonfinite offsets, and reports the axes data transform even when passed
  an ignored `transform` keyword. Appearance setters retain their behavior.

### Fixed

- Correct the LaTeX performance guidance and clarify supported output
  formats, label updates and the requirements for reproducing the gallery
  ([#106](https://github.com/thiebes/curved-text/issues/106)).
- Failed segment construction or callback registration no longer leaves a
  partially constructed artist or registered unit callbacks on the axes.

## 0.9.3

### Added

- An authorship policy, contributor acknowledgments, and guidance on citing
  specific releases.
- Advisory CI comparisons of gallery images and animations flag differences
  from the PR base commit rendered in the same environment, without failing tests
  ([#94](https://github.com/thiebes/curved-text/issues/94)).

### Changed

- Batch uncached plain-text usetex runs across labels at the same font size.
  This reduces LaTeX startup overhead for figures with many labels while
  retaining individual run caching, kerning, and standalone fallback. Custom
  LaTeX preambles retain the existing separate-run behavior
  ([#43](https://github.com/thiebes/curved-text/issues/43)).
- Use matplotlib's bundled DejaVu Sans font in the seaborn gallery example
  and restore its plotting settings after rendering
  ([#100](https://github.com/thiebes/curved-text/issues/100)).
- Simplify the topographic-map example without changing its rendered output
  ([#79](https://github.com/thiebes/curved-text/issues/79)).

- Update GitHub Actions and pinned documentation and release dependencies
  ([#98](https://github.com/thiebes/curved-text/pull/98),
  [#99](https://github.com/thiebes/curved-text/pull/99)).

## 0.9.2

### Fixed

- On matplotlib 3.11 and later, plain text outside usetex honors
  `fontfeatures` and `language` when choosing glyphs and spacing them.
  For example, `fontfeatures=["-kern"]` now leaves "AV" unkerned
  ([#38](https://github.com/thiebes/curved-text/issues/38)).

## 0.9.1

### Fixed

- A label past an end of its curve with an `offset` runs parallel to the
  curve's own end tangent, at the offset, and moves as far as `pos` does
  ([#87](https://github.com/thiebes/curved-text/issues/87)). Before, it ran
  along the offset curve's end link, which turns with the vertex next to the
  end, and its distance past the end was scaled by the ratio of that link to
  the curve's. Where the curve bends next to the end more tightly than the
  offset, the link can point almost anywhere: on a spiral, a label past the
  start jumped by over 330 pixels for a step of 0.001 in `pos`, where the part
  that `smooth` smooths grew from one step to a few and, without smoothing,
  where the rounding of the start (`min_radius`) came within reach, with the
  label still past the start. On a gently curved end, a label past it now sits
  elsewhere by an amount that grows with the offset and the distance past the
  end: 13 pixels at an offset of 4 points and 26 at 8, one curve length past
  the end of a circle. A label with no offset, or wholly on the curve, is
  unchanged.
- A `pos` of 1e15 or more in size, up to 1e300, draws the label far off the
  figure along the end tangent instead of raising a numpy `ValueError` or
  `IndexError`
  ([#86](https://github.com/thiebes/curved-text/issues/86)).

## 0.9.0

### Added

- The `upright` keyword turns a label over where it would read upside down:
  on a curve that runs from right to left on screen, such as a contour label
  or any curve on an inverted axis. It is off by default, so
  existing output is unchanged. The decision is made on every draw from the
  straight line across the stretch of curve the label covers, so a change of
  axis or view is followed. The label keeps its place on the curve, and a
  positive `offset` on a turned label is toward the tops of the letters. It
  does not help a label that winds around, such as along a spiral, because it
  turns the whole label.
- The `min_radius` keyword sets the least radius, in points, of the path a
  label rides. The default, `"auto"`, rounds the path where a bend is tighter
  than 1.5 times the height of the label's ink on the inside of the bend, by
  rolling a ball of that radius along the curve. `None` turns the rounding off.
  A bend gentler than that is left exactly as it is. A `min_radius` that is
  not `None`, `"auto"`, or a real number (a bool is not one) raises
  `TypeError`; a negative or non-finite number or another string raises
  `ValueError`.
- The `smooth` keyword smooths the path a label rides, so a label on a line of
  measured data does not tilt and step with the line's wiggles
  ([#61](https://github.com/thiebes/curved-text/issues/61)). It is off by
  default. A number is the width in points of arc length, a Gaussian corrected
  so that a smooth bend keeps its shape, and it smooths wherever the label is.
  `"auto"` takes three quarters of an em and smooths only where the path
  wiggles under the label, turning the chords across half an em back and forth
  at least twice. A curve that turns one way all through the label, a tight
  bend included, is left as it is, and the test switches on and off as the
  label or the view moves. The smoothing comes before the rounding of
  `min_radius`. The label rides the smoothed path, so a line that wiggles by
  more than the label's `offset` can touch the letters. A `smooth` that is not
  `None`, `"auto"`, or a real number raises `TypeError` or `ValueError`, as
  `min_radius` does.
- Four gallery figures: a topographic map of real terrain with its contour
  labels upright, which opens the gallery, the streamlines of potential flow
  past a cylinder, a label on a bend tighter than the text, with and without
  the rounding of `min_radius`, and a label on a line of real monthly prices,
  with and without `smooth`.

### Changed

- A label draws its own casing and glyphs, as matplotlib's composite artists
  do, and the axes holds only the label
  ([#49](https://github.com/thiebes/curved-text/issues/49)). `ax.texts` lists
  the label, not each character and math run, and the casing is no longer in
  `ax.lines`. The parts have no zorder of their own: the casing and then the
  glyphs draw at the label's zorder, where the casing sat half a level above
  it and the glyphs a level above, so an artist between the label's zorder and
  the next now covers the whole label. Code that walked `ax.texts` to reach the
  glyphs finds the label instead.

### Fixed

- `ax.draw_artist(label)` draws the label and its casing, so a label can be
  blitted; before, it drew nothing. An animated label's casing no longer stays
  in the background a blitting loop saves
  ([#49](https://github.com/thiebes/curved-text/issues/49)).
- `set_color`, `set_alpha`, `set_gid`, `set_url`, `set_rasterized`, `set_snap`,
  `set_sketch_params`, and `set_path_effects` change what the label draws after
  it is made; before, they changed only the label's own properties
  ([#49](https://github.com/thiebes/curved-text/issues/49)). The text, the font,
  the curve, and the placement arguments are still fixed when the label is
  made. The `box` casing keeps its own color and alpha, takes the label's
  URL, snap, sketch parameters, and clipping, and takes no path effect.
- Measuring a label with a renderer of another resolution no longer leaves its
  glyphs placed for that renderer. The glyphs keep no placement of their own:
  the label places itself at each draw and draws them at the places it just
  made, so what it draws does not depend on a measurement
  ([#46](https://github.com/thiebes/curved-text/issues/46)).
- A label does not fold over itself on the inside of a bend tighter than the
  label is tall. A fraction bar or a radical's overline no longer runs
  backward, and ink no longer comes out mirrored past the center of curvature.
  An `offset` toward the inside of a bend larger than the bend's radius no
  longer lays the label along a path that doubles back, so letters keep their
  order ([#32](https://github.com/thiebes/curved-text/issues/32)). A label on
  such a bend leaves the curve a little where it is tighter than the ball, and
  `min_radius=None` restores the earlier layout. A hairpin whose arms are less
  than about 20 degrees apart, and a jagged curve such as noisy data plotted
  point by point, can still fold.
- A `text` that is not a string raises `TypeError`, naming the argument and
  the type received, without leaving a half-made label on the axes. Before,
  the label was added to the axes first, so `ax.texts` held it after the
  error ([#70](https://github.com/thiebes/curved-text/issues/70)).
- A `rotation` keyword raises `ValueError`. Before, it was accepted and
  widened each glyph's box, so the characters spread apart
  ([#66](https://github.com/thiebes/curved-text/issues/66)).
- A `gid` is written once for each part of the label: `"lab"` becomes
  `"lab-0"`, `"lab-1"`, and so on, numbered in order along the label, one
  number for each character and each math run. Before, every part wrote the
  same id, so a saved SVG had duplicate ids
  ([#67](https://github.com/thiebes/curved-text/issues/67)).
- A label on a 3D axes raises `TypeError`, naming the axes class. Before, the
  call was accepted and drew nothing
  ([#68](https://github.com/thiebes/curved-text/issues/68)).

## 0.8.0

### Added

- The curve takes the data `plot` takes: dates (`datetime64` in any unit,
  `datetime`, pandas dates, including timezone-aware ones), category strings,
  and values with units. The axes convert the curve as they convert a plotted
  line, so the label stays on the line and follows a later change of the axis
  units ([#24](https://github.com/thiebes/curved-text/issues/24)). Before,
  the curve was cast to float: a `datetime64` curve in any unit but days put
  the label far from its line, and `datetime` objects and non-numeric strings
  raised. A label made before anything is plotted sets up the axis for its
  data, as `plot` does, and category strings not yet on an axis are added to
  it, as ticks, as `plot` does, and as `ax.text` does on an axis that already
  has categories.
- A NaN, infinite, or masked point leaves a gap in the curve, as in `plot`
  ([#28](https://github.com/thiebes/curved-text/issues/28)).
  `pos` is a fraction of the drawn length, measured on screen, so zooming can
  move the anchor onto another stretch, and the label rides the stretch that
  holds its anchor, past whose ends it follows the stretch's end tangents, as
  at the ends of a curve. A point the axes' scale gives no pixel,
  such as x of 0 or less on a log axis with `nonpositive="mask"`, leaves a
  gap too. Before, NaN and infinite points raised `ValueError`, the value
  under a mask placed the label, and a label on a log axis with
  `nonpositive="mask"` and some x of 0 or less was not drawn. The curve needs
  two consecutive finite points.
- The example gallery is a page on the
  [documentation site](https://thiebes.github.io/curved-text/), and every
  public option has a teaching figure in it, including new ones for why a label
  reads upside down, several labels on one curve, a halo or a box, and gaps.
  Applications on real data and physical laws show what the package is for:
  blackbody spectra, text around a circle and along a spiral, stock prices on
  real dates, and a seaborn figure. An animation shows a label staying on its
  curve through zoom and pan. Every figure meets the WCAG contrast minimums,
  and CI runs every gallery script
  ([#31](https://github.com/thiebes/curved-text/issues/31)).

### Changed

- Data an axis cannot convert, such as strings on a date axis, raises
  matplotlib's `ConversionError`, a `TypeError`, when the label is made
  ([#24](https://github.com/thiebes/curved-text/issues/24)). Before,
  non-numeric strings raised `ValueError`, so code that catches `ValueError`
  no longer catches them.
- Numeric strings, such as `["0", "1", "2"]`, are categories, as in `plot`, and
  put a category converter on the axis; an axis that held plain numbers shows
  the category names as ticks
  ([#24](https://github.com/thiebes/curved-text/issues/24)). Before, the cast
  to float took them for numbers.
- `pos` must be finite, and a NaN or infinite `pos` raises `ValueError`
  ([#28](https://github.com/thiebes/curved-text/issues/28)). Before, a NaN
  `pos` placed the glyphs at NaN coordinates.
- `get_position()` returns the curve's first finite point as given, for
  example a `datetime64`, as for any `Text`; `get_unitless_position()` returns
  it on the axes ([#24](https://github.com/thiebes/curved-text/issues/24),
  [#28](https://github.com/thiebes/curved-text/issues/28)).
- The label keeps its own copy of the curve, so a change to the caller's
  array after the label is made no longer moves it
  ([#24](https://github.com/thiebes/curved-text/issues/24)).

### Fixed

- A `box` color matplotlib cannot draw raises without leaving a half-made
  label on the axes. Before, the label was added to the axes first, so the
  next draw of the figure raised `AttributeError`.
- A label that cannot be placed, such as one on a curve that collapses to a
  point, is no longer drawn where it was last placed
  ([#28](https://github.com/thiebes/curved-text/issues/28)). Before,
  only its `box` casing was hidden, and its glyphs stayed painted.
- A label that overruns a curve ending on a repeated point follows the curve's
  last real segment
  ([#28](https://github.com/thiebes/curved-text/issues/28)). Before, the
  repeated point's segment, of no length, gave no direction, and the
  overrunning glyphs piled up on that point.
- A value outside a log or logit axis's domain, such as 0 or below on a log
  axis, leaves a gap whatever the axis's `nonpositive` setting
  ([#29](https://github.com/thiebes/curved-text/issues/29)). Before, under
  `nonpositive="clip"`, the default on a log axis, such a value projected far
  outside the axes, and a label on a curve starting at 0 on `semilogx` was
  drawn there, tens of thousands of pixels away.

## 0.7.0

### Changed

- Plain text is kerned. Each plain character's advance now includes the
  font's kern toward the next character in the same run, as the text's own
  layout applies it: matplotlib's, or under usetex TeX's. Pairs such as "AV"
  and "To" sit as tightly as in ordinary text, so labels that contain kerning
  pairs come out slightly tighter than before
  ([#20](https://github.com/thiebes/curved-text/issues/20)).
- Under usetex, each run of plain text is typeset in one LaTeX pass, where
  LaTeX used to run once for each distinct character. A long label's first draw
  is several times faster: about 2 s instead of 9 to 10 s for a 37-character
  label with an empty TeX cache. Each new label string now costs one LaTeX run,
  as matplotlib's own usetex text does, so a figure with many short new labels
  can take much longer than when their characters were already cached: 300 new
  short labels took 124 s, against 2.5 s
  ([#43](https://github.com/thiebes/curved-text/issues/43)). A run with a
  character TeX builds from several pieces, such as an accented letter in the
  default encoding, or with a soft hyphen or combining mark, is typeset one
  character at a time without kerning, as all usetex plain text was before.

### Fixed

- A label drawn with `clip_on=False` no longer stretches a tight bounding box
  (`bbox_inches="tight"`) to the data origin. Figure layout measured each glyph
  at its unused `Text` position; glyphs now stay out of figure layout.
- A label drawn with `clip_on=False` outside the axes is no longer cropped by a
  tight bounding box, and constrained layout makes room for it, as for
  matplotlib's own unclipped text. Figure layout measured the label as a single
  space at its curve's first point; it now measures the label as drawn
  ([#42](https://github.com/thiebes/curved-text/issues/42)). The same extent
  is what a legend placed at `loc="best"` avoids (matplotlib 3.10 and later) and
  what an annotation anchored to the label (`xycoords=label`) refers to, so
  both now follow the label's glyphs. Such a legend also no longer avoids the
  data origin, where it measured each glyph at an unused position.
- A label's visibility, clipping, and picking reach the parts it draws
  ([#45](https://github.com/thiebes/curved-text/issues/45)).
  `set_visible(False)` hides the label and its `box` casing, where its glyphs
  kept drawing before. The casing follows the label's `clip_on`, clip box, and
  clip path, so an unclipped label keeps its casing outside the axes instead of
  having it cut at the axes edge, and `set_clip_on` and the other clipping
  setters reach every glyph after construction too. The casing's band is part
  of the label's extent in figure layout, and leaves layout with the label.
  `picker=True` picks the label when the mouse is on one of its glyphs, where
  it never matched before, and its glyphs no longer fire pick events of their
  own near the data origin, whether `picker` is `True` or a function.
- A label on a logit axis, on a log axis with `nonpositive="mask"`, or on
  polar axes whose radial limits start above zero is drawn
  ([#27](https://github.com/thiebes/curved-text/issues/27)). It was missing
  even when every point of the curve was valid for the axes, usually with no
  error, though saving a boxed one to PDF raised a `ValueError`: each glyph
  was measured at the data origin, which has no pixel on those axes.

## 0.6.0

### Added

- LaTeX support: with the `text.usetex` rcParam set, or `usetex=True` passed as
  a keyword, LaTeX typesets both math runs and plain text, so a curved label
  matches the figure's other usetex text. Plain text is typeset literally, one
  character at a time, so TeX markup characters such as `%` and `#` print as
  themselves and TeX commands work only inside `$...$`. Contributed by Andrey
  Latyshev in [#5](https://github.com/thiebes/curved-text/pull/5).

  A LaTeX installation is required, as for any matplotlib usetex text. Plain
  text is limited to the characters the LaTeX preamble can typeset; the README
  shows how to declare upright Greek letters. The `valign` lines and the `box`
  casing come from the TeX font as LaTeX draws it, so `valign="ascender"` meets
  the tops of the letters, where without usetex it sits a little above them.
  The first draw runs LaTeX once for each distinct character and math run,
  which can take several seconds; later draws are cached. Math runs go to LaTeX
  as written and can run TeX commands, so do not pass untrusted text with
  usetex on.

### Changed

- With the `text.usetex` rcParam already on, curved labels are now typeset by
  LaTeX in the figure's usetex font. Before, they were drawn in the matplotlib
  font with the letters run together, and a `%`, `&`, or `#` in the label
  raised an error.

## 0.5.0

### Added

- A `valign` option chooses which line of the text rides the curve: `"center"`
  (the default), `"baseline"`, `"ascender"`, or `"descender"`. It is a single
  font-metric shift applied identically to every glyph and every mathtext run, so
  it keeps plain and math aligned and introduces no per-glyph step. Combine it
  with `offset` to lift the chosen line off the curve.

### Fixed

- Plain text drawn along a curve no longer shows a per-character perpendicular
  "step". Each glyph sat a few pixels off the shared baseline, producing a
  visible staircase that was worst on steep or straight runs. The cause was that
  every character was an individually rotated `matplotlib.text.Text`, which
  matplotlib aligns from its own per-glyph bounding box, scattering the baselines
  by a few pixels. Every segment -- plain character or mathtext run -- now shares
  one text baseline, so the placement is level by construction.
- A tab or newline in the label no longer renders a missing-glyph box. Whitespace
  advances the cursor and draws nothing, as a plain space already did.

### Changed

- Plain characters are now rendered from their glyph outlines, the way mathtext
  already was, rather than as individually rotated text artists. This is what
  lets a single shared baseline be placed exactly. The one trade-off is that
  outlines are unhinted, which is unavoidable for rotated text and is marginal in
  practice. The default `valign="center"` reproduces the previous "text straddles
  the curve" placement, so existing `offset` values land where they did.

## 0.4.0

### Added

- A `crowding` option spaces glyphs apart where the curve bends sharply. The
  default, `crowding="none"`, advances each glyph by its own width, so on the
  concave side of a tight bend the rotated glyph boxes can overlap.
  `crowding="curvature"` opens an even letterspacing gap that grows with the
  local curvature and the glyph height, so the inside edges stop colliding. The
  gap is the same between every pair of letters, so the tracking stays even, and
  a deadband leaves gentle bends and straight runs unchanged.

### Fixed

- `offset` now lays the label along the parallel (offset) curve at the requested
  distance, rather than translating it by a single vector taken from the normal
  of the label's end-to-end chord. The old translation crowded one end of the
  label against a steep, asymmetrically curved guide while floating the other end
  off it. Laying the glyphs along the offset curve -- so the cursor advances
  along the curve they actually sit on -- keeps both the perpendicular clearance
  and the on-screen letter spacing uniform along the whole label. The casing and
  mathtext runs ride the same offset curve. `pos` and `anchor` stay measured
  against the original curve and are carried perpendicularly onto the offset
  curve, so an offset label sits directly off the spot the same `pos` marks on
  the bare curve. On straight, gently curved, or symmetric guides the result is
  unchanged.
- A `box` casing no longer stays painted with stale geometry when a later draw
  meets a degenerate curve (zero arc length, e.g. an axis collapsed by zoom) or
  a detached axes. The casing is hidden on those draws rather than left on
  screen.

### Changed

- An unknown key in a `box` dict now raises `ValueError` instead of being
  silently dropped, so a typo such as `box=dict(colour="red")` surfaces.

## 0.3.1

This release carries no changes to the library's behaviour. It updates project
maturity, documentation, and packaging metadata.

### Changed

- Development status is now Beta. The public API (the `curved_text` function and
  the `CurvedText` class, with `pos`, `anchor`, `offset`, `box`, and the keyword
  pass-through) has been stable across releases.

### Added

- Hosted documentation and API reference at
  [thiebes.github.io/curved-text](https://thiebes.github.io/curved-text/).
- A `docs` extra (`pip install curved-text[docs]`) for building the
  documentation locally.

## 0.3.0

- Added `box`: a casing drawn behind the label that follows the curve at the
  label's height, under the glyphs, so the label stays legible where it crosses
  the lines it labels. Because it is a single fill it gives solid coverage
  behind plain and mathtext alike, unlike a wide `path_effects` stroke, which
  cannibalizes adjacent per-character glyphs. Accepts `True`, a color string, or
  a dict of `color` / `pad` / `alpha`.
- Mathtext runs now honor `path_effects`, matching the per-character glyphs, for
  a lighter glyph-hugging casing (a white `withStroke`). Path effects already
  reached plain characters through the keyword pass-through; mathtext runs draw
  their own path and previously skipped them.
- Fixed mathtext vertical alignment: a run now rides the curve on the
  surrounding text's x-height line rather than its own bounding box, so a
  superscript or tall delimiter no longer drops the body below the neighbouring
  plain characters.

## 0.2.0

- Mathtext support: a `$...$` run in the label is laid out by matplotlib's
  mathtext engine and bent through the curve's arc-length frame, mapping every
  glyph outline and rule box so radicals, fractions, and sized delimiters stay
  connected and follow the curve. Plain and math runs mix in one string. Pass
  `parse_math=False` to treat dollar signs literally; `text.usetex` is not
  supported.

## 0.1.1

- Fixed kinked letters on coarsely sampled curves: each glyph is now rotated to
  the chord across its own advance instead of the tangent of the single polyline
  segment under its midpoint, so rotation stays smooth across segment vertices.
  Glyph positions are unchanged.

## 0.1.0

Initial release.

- Draw a string along an arbitrary matplotlib curve, one character per
  `matplotlib.text.Text`, with the layout recomputed on every draw so the label
  follows the curve through layout, resizing, and interactive pan or zoom.
- Arc-length positioning (`pos`), label anchoring (`anchor`), and a perpendicular
  offset in typographic points (`offset`), each computed in display space.
- Labels that overrun a curve end ride the straight tangent extension rather than
  being clipped.
- Both a `curved_text` function and a `CurvedText` artist class.
