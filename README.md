# curved-text

[![Continuous integration status](https://github.com/thiebes/curved-text/actions/workflows/ci.yml/badge.svg)](https://github.com/thiebes/curved-text/actions/workflows/ci.yml)
[![Documentation build status](https://github.com/thiebes/curved-text/actions/workflows/docs.yml/badge.svg)](https://thiebes.github.io/curved-text/)
[![Digital Object Identifier (DOI) of the archived release on Zenodo](https://zenodo.org/badge/DOI/10.5281/zenodo.20725006.svg)](https://doi.org/10.5281/zenodo.20725006)

Draw text that follows an arbitrary curve in [matplotlib](https://matplotlib.org/).

A label along its own curve replaces a legend, so the reader does not look away
from the data to decode a color key. In (a) below, a legend identifies the
lines. In (b), the same lines carry labels along the curves.

![Two panels with the same three cooling curves. In (a), a legend decodes each line by color. In (b), each curve carries its own label, tau = 1.5 s, 3 s, or 6 s, along the curve, so no legend is needed.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/01_direct_labeling.png)

The label is recomputed every time the figure is drawn, so it keeps following
the curve through layout changes, resizing, and interactive panning or zooming.

## Install

**This guide describes the upcoming 1.0.0 API.** The current PyPI release
handles label text and updates differently. See the
[0.9.3 README](https://github.com/thiebes/curved-text/blob/v0.9.3/README.md) and
[migration guide](https://thiebes.github.io/curved-text/api.html#migration-from-09x).

To install the latest release from PyPI, run

```bash
python -m pip install curved-text
```

On Linux, Windows and macOS, use mutually compatible versions of Python
(3.9 or later), Matplotlib (3.5 or later) and NumPy (1.20 or later).
The [compatibility policy](https://thiebes.github.io/curved-text/compatibility.html#supported-installations)
lists the combinations tested in CI. Ordinary labels and mathtext work
without a TeX installation.

To use the API documented here, install the development version from
`main` in a fresh virtual environment. From an existing clone of `main`,
run just the last command.

```bash
git clone --branch main https://github.com/thiebes/curved-text.git
cd curved-text
python -m pip install -e .
```

For the seaborn and pandas example, install the extras with
`python -m pip install -e ".[examples]"` from the clone or
`python -m pip install "curved-text[examples]"` for the PyPI release. See
[Running the scripts](https://thiebes.github.io/curved-text/gallery.html#running-the-scripts)
for the sample data and LaTeX requirements.

## Usage

```python
import numpy as np
import matplotlib.pyplot as plt
from curved_text import curved_text

x = np.linspace(0, 2 * np.pi, 400)
y = np.sin(x)

fig, ax = plt.subplots()
ax.plot(x, y)
curved_text(ax, x, y, "text that follows the curve",
            pos=0.5, anchor="center", offset=8.0,
            color="#b06306", fontsize=13)
plt.show()
```

The label follows the curve, and each character turns to match the curve under
it:

![A sine wave with the text 'text that follows the curve' placed along its falling part, each character turned to match the curve under it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/02_sine_hello.png)

More figures: [Gallery](https://thiebes.github.io/curved-text/gallery.html).
Every parameter: [application programming interface (API) reference](https://thiebes.github.io/curved-text/api.html).
Known limits (3D axes, text in vector files, and what cannot change after
creation) are listed under [Limits](#limits).

The shorter examples below reuse these imports. To try a different label,
replace the `curved_text(...)` call above and keep the same axes and curve
unless the example supplies its own.

### Choosing a curve

- The curve `(x, y)` must be ordered along its length: each point comes after
  the one before it. Supply two one-dimensional arrays of equal length
  with at least two consecutive finite points after unit conversion.
- The curve should be smooth relative to the text size: it should have no bend
  smaller than one character, or the glyphs overlap. Label a fitted or smoothed
  copy of the data and leave that copy unplotted. A polynomial fit
  (`numpy.polyfit`) works, and so does a Gaussian filter about one character
  wide. A short running mean usually does not. For measured data, `smooth`
  (see [Labels on measured data](#labels-on-measured-data-smooth)) smooths the
  path the label rides and leaves the line as it is.
- The label reads in the order of the points on screen. A curve that runs from
  right to left reads upside down unless `upright=True`: see Placement.
- The curve is in data coordinates, and the `transform` keyword is ignored. To
  place a label with axes fractions, convert the points to data coordinates
  first: `ax.transData.inverted().transform(ax.transAxes.transform(points))`.

### Placement

Five independent parameters control where the label sits:

- `pos` sets where the label is anchored, as a fraction of arc length measured
  on screen. `0.0` is the start of the curve and `1.0` is its end. The
  default is `0.5`.
- `anchor` sets which part of the label lands at `pos`: `"start"`, `"center"`,
  or `"end"`. The default is `"center"`.
- `offset` shifts the label perpendicular to the curve, in points (1/72 inch).
  A positive value sits above a left-to-right curve. The default is `0.0`.
- `valign` sets which line of the text lies on the curve: `"center"`,
  `"baseline"`, `"ascender"`, or `"descender"`. The default is `"center"`. See
  [Vertical alignment (`valign`)](#vertical-alignment-valign) below.
- `upright` turns the label over where it would read upside down. It is off by
  default. The paragraph after the next figure describes it.

The next figure sweeps `pos` from the first point to the last. The ring marks
the anchor point in each panel.

![Five panels of one arch-shaped curve with the word 'label' at pos = 0.0, 0.25, 0.5, 0.75, and 1.0. A ring marks the anchor point. It moves from the left end of the arch to the right end, and the label follows it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/03_pos_sweep.png)

The label reads in the order of the points as they appear on screen. If the
points run from right to left, the text is upside down. Pass `upright=True` to
turn the label over wherever it would read upside down, such as for contour
labels and curves on an inverted axis. The label keeps its place on the curve,
and a positive `offset` is then toward the tops of the letters. The decision is
for the whole label, so one that winds around, as along a spiral, still reads
upside down where it turns. `pos` counts from the first point. The Gallery
section [Why a label reads upside down: direction of
travel](https://thiebes.github.io/curved-text/gallery.html#why-a-label-reads-upside-down-direction-of-travel)
shows the cases.

Beyond either end of the curve, the extra glyphs follow a straight extension
of the end tangent. The axes can still [clip the label](#text-cut-off-at-the-axes-edge).

### Curves with gaps and log axes

A curve with NaN (not a number), infinite, or masked points (points hidden by a
NumPy masked array) has gaps, as `plot` draws it. So does a curve with points
the axes cannot show. These are values of 0 or less on a log axis, and values
of 0 or less or 1 or more on a logit axis, whatever the `nonpositive` setting.

A stretch is a connected piece of the curve between gaps. `pos` counts only the
drawn length. The label follows the stretch that holds its anchor. It continues
straight past the ends of that stretch, over a gap if there is one, and never
continues onto another stretch. Lengths are measured on screen, so zooming can
move the anchor onto another stretch.

To label a curve with gaps, or scattered points, pass `curved_text` a smooth
curve that follows their overall shape, such as a fit or a smoothed copy. Leave
that curve unplotted: the label never draws the curve it follows.

In the next figure, the label follows one stretch of three curves with gaps: NaN
points in (a), masked points in (b), and zeros on a log axis in (c).

![Three curves with gaps: NaN points in (a), masked points in (b), and zeros on a log axis in (c), where the plotted curve runs between about 0.3 and 10. Each curve breaks into separate stretches, and the label 'a stretch' follows only the middle stretch, the one that holds its anchor.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/26_gaps.png)

### Text cut off at the axes edge

A label is clipped to the axes, as lines are. Glyphs that run past the edge of
the axes are cut there. matplotlib's own `ax.text` is not clipped by default.
Pass `clip_on=False` to draw the whole label wherever its curve goes. A tight
bounding box (`bbox_inches="tight"`) and constrained layout then make room for
it.

### Dates, categories, and units

The curve takes the same data `plot` does: dates (`datetime64`, `datetime`,
pandas dates), category strings, and values with units. The axes convert them
as they convert the plotted line, so the label stays on it.

```python
days = np.arange("2024-01-01", "2025-01-01", dtype="datetime64[D]")
# Day length at 40° N, from the sun's declination on each day of the year.
n = np.arange(days.size)
declination = np.radians(23.44) * np.sin(2 * np.pi * (n - 80) / 365)
hours = 24 / np.pi * np.arccos(-np.tan(np.radians(40)) * np.tan(declination))

fig, ax = plt.subplots()
ax.plot(days, hours)
curved_text(ax, days, hours, "day length at 40° N", pos=0.3, offset=6.0)
```

A label created before anything is plotted sets up the axis for its data, as
`plot` does. Category strings not yet on an axis are added to it, as ticks.
Data an axis cannot convert, such as strings on a date axis, raises
matplotlib's `ConversionError` when the label is made.

### The function and the class

The class form of the same call is [`CurvedText`](https://thiebes.github.io/curved-text/api.html):

```python
from curved_text import CurvedText

CurvedText(x, y, "along the curve", ax, pos=0.2, anchor="start", offset=4.0)
```

The function takes the axes first, `curved_text(ax, x, y, text)`. The
class takes it fourth, `CurvedText(x, y, text, ax)`. Calling the function
as `curved_text(x, y, text, ax)` raises `TypeError` because the fourth
argument must be a string.

Extra keyword arguments are `Text` properties, such as `color`, `alpha`,
`fontsize`, `fontfamily`, and `path_effects`. The font ones apply to every glyph
when the label is made. Color, alpha and path effects pass to the glyphs on
every draw. The `box` casing keeps its own color and alpha. Properties such as
`ha`, `va`, `bbox` and `wrap` have no effect on the glyphs. The constructor
ignores `transform` and rejects `rotation` and `position` with `ValueError`.
Use `pos` and `anchor` for placement. A `gid` of `"lab"` becomes `"lab-0"`, `"lab-1"`, and
so on, numbered in order along the label, one number for each character and
each math run, so a saved SVG has each id once; select the parts by prefix,
for example `[id^=lab-]`. The
[API reference](https://thiebes.github.io/curved-text/api.html)
lists every property.

## Features

### Mathtext

A `$...$` run (a math run) in the label is laid out by matplotlib's
[mathtext](https://matplotlib.org/stable/users/explain/text/mathtext.html)
engine and then bent along the curve the way plain text is. Every part of the
expression follows the curve, including the bars of fractions and the overlines
of radicals (square-root signs). Plain and math runs mix freely in one string:

```python
curved_text(ax, x, y, r"$E = \sqrt{(pc)^2 + (mc^2)^2}$",
            pos=0.5, anchor="center", offset=14.0,
            color="#b06306", fontsize=16)
```

The whole expression bends with the curve:

![A mathtext expression, E = square root of ((pc) squared + (mc squared) squared), as a label above an arch-shaped curve. The square-root bar and the superscripts bend with the curve and stay connected.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/10_mathtext.png)

The default `min_radius="auto"` helps keep fractions, radicals and large
brackets joined. It uses 1.5 times the height of the ink on the inside of a
bend. Where the path bends toward the expression, its inside edge is squeezed
along the curve, to a third of its natural length at the tightest bend the path
allows. A curve that bends more tightly is rounded: the label leaves it to ride
the rounded path, so the expression does not fold over itself. See
[Labels on the inside of a tight bend](#labels-on-the-inside-of-a-tight-bend-min_radius).

Pass `parse_math=False` to treat dollar signs literally.

Plain words and math runs in one label share a single baseline. The math
symbols sit level with the surrounding plain text, and a superscript lifts only
the exponent, not the body. The alignment is built in, with no tuning:

```python
curved_text(ax, x, y, r"mass $m$ and speed $c$ give $E = mc^2$",
            valign="baseline")
```

The Gallery section [Plain words and math share one baseline](https://thiebes.github.io/curved-text/gallery.html#plain-words-and-math-share-one-baseline)
shows the symbols level with the words, with only the exponent raised.

### LaTeX typesetting (usetex)

LaTeX (a typesetting system built on TeX) can typeset the label, so it matches
the other usetex text in the figure. Set matplotlib's `text.usetex` rcParam (a
matplotlib runtime setting), or pass `usetex=True` to `curved_text`.
This requires a working LaTeX installation. For the gallery example, install
`dvipng` as well. See the [TeX requirements](https://thiebes.github.io/curved-text/usetex.html#requirements).

```python
curved_text(ax, x, y, r"yield 50% at $\sqrt{\bar{\sigma}_G}$", usetex=True)
```

Math runs go to LaTeX as written, so they can run TeX commands, including ones
that read local files. Do not pass untrusted text with usetex on.

The page [LaTeX typesetting (usetex)](https://thiebes.github.io/curved-text/usetex.html)
covers plain text, Greek letters, the preamble, caching, and `valign`.

### Background box and halo (`box`, `path_effects`)

Set `box` to add a casing behind the label: a band that follows the curve under
the glyphs, at the label's height. It keeps the label readable where it crosses
other lines. A single fill covers plain text and mathtext alike:

```python
curved_text(ax, x, y, r"signal $s(t) = A\,e^{-t/\tau}$", box=True)
```

Use `box=True` for a white band, a color string for a different fill, or a
dict to override one or more settings. `False` (the default) and an empty
dict both turn the casing off.

| Key | Meaning | Default |
| ------- | ------------- | ------------- |
| `color` | Fill color of the band | white |
| `pad` | Band height, as a multiple of the tallest glyph's height | `1.1` |
| `alpha` | Opacity of the band | `None` (use the fill color's opacity) |

In (b) below, the white casing hides the lines under the label. In (a), without
`box`, the lines pass through the text.

![Two panels with the same label over three gray lines. In (a), without box, the lines pass through the text. In (b), with box=True, a white band behind the label hides the lines under it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/11_box.png)

For a lighter effect that outlines each glyph (a halo), pass a white
`withStroke` through matplotlib's
[`path_effects`](https://matplotlib.org/stable/users/explain/artists/patheffects_guide.html).
Path effects reach every glyph and every math run, as they do on any `Text`.
Each glyph is stroked on its own, so a wide stroke makes neighboring glyphs blur
together. Use `box` for solid coverage under plain text:

```python
import matplotlib.patheffects as pe

curved_text(ax, x, y, r"signal $s(t) = A\,e^{-t/\tau}$",
            path_effects=[pe.withStroke(linewidth=4, foreground="white")])
```

A wide stroke per character leaves gaps, and one `box` fill does not. A thin
halo has its own use. Over thin lines and dense figures it hides the lines only
where they touch the glyphs. The Gallery sections
[Box versus a path-effects stroke](https://thiebes.github.io/curved-text/gallery.html#box-versus-a-path-effects-stroke) and
[A halo or a box](https://thiebes.github.io/curved-text/gallery.html#a-halo-or-a-box) show both cases.

### Tight bends (`crowding`)

Glyphs are placed one after another as ordinary text places them, by width and
kerning. On a sharp
bend they crowd together on the inside of the bend, where each rigid glyph
overlaps its neighbor. Set `crowding="curvature"` to add an even gap between
glyphs that grows with the local curvature, so the inside edges stop colliding:

```python
curved_text(ax, x, y, "winds", pos=0.5, anchor="center", offset=-13.0,
            crowding="curvature", color="#b06306", fontsize=20)
```

The gap is the same between every pair of glyphs, so the spacing stays even.
The correction has a deadband (a range below which no gap is added). A gentle
bend or a straight run stays below it and is unchanged, so only crowded text is
spaced out. The default `crowding="none"` leaves the spacing as ordinary text
sets it.

The Gallery section [Even spacing on a tight bend](https://thiebes.github.io/curved-text/gallery.html#even-spacing-on-a-tight-bend)
shows a sharp bend, where the correction visibly separates the glyphs. It also
shows a gentle bend of the same word, unchanged because it falls below the
deadband.

### Labels on the inside of a tight bend (`min_radius`)

On the inside of a bend tighter than the label is tall, the ink would fold over
itself: a fraction bar or a radical's overline would run backward, and ink past
the center of curvature would come out mirrored. An `offset` toward the inside
of a bend larger than the bend's radius has the same cause. It lays the label
along a path that doubles back, so letters overlap or change order. By default
the label rides a rounded copy of the curve instead. A ball of a least radius is
rolled along each side of the curve, and where the curve bends more tightly than
the ball, the ball's arc replaces it:

```python
curved_text(ax, x, y, r"flux $\sqrt{\frac{a^2+b^2}{c^2}}$ out",
            min_radius="auto")
```

`"auto"` is the default. It takes 1.5 times the height of the label's ink on
each side of the path. Pass a number to set the least radius in points for both
sides, or `None` or zero to turn rounding off. A bend gentler than the ball is left
exactly as it is, so a label on a gentle curve is unchanged.

At a tight bend the label leaves the curve, by at most the least radius less the
curve's own radius. Two kinds of curve are outside the guarantee, and the label
fold there, as with `min_radius=None` or, near a narrow hairpin, more. One is a
hairpin whose arms are less than about 20 degrees apart, more for a larger
label: the ball fits only far along the curve, farther than six of its radii,
so the bend is blended instead of rounded, wherever the label sits on the arm.
The other is a jagged curve that changes direction at the scale of the label's
ink, such as noisy data plotted point by point. Pass a smoothed curve for such
data, or ask for `smooth`.

The Gallery section [Labels on the inside of a tight bend](https://thiebes.github.io/curved-text/gallery.html#labels-on-the-inside-of-a-tight-bend)
shows a math label and an offset label on a tight valley, with and without the
rounding.

### Labels on measured data (`smooth`)

A line of measured data wiggles at about the width of a letter, even after the
data is averaged. Each letter is placed at its own point on the curve, so
neighboring letters tilt by different amounts and step up and down. `smooth`
smooths the path the label rides and leaves the line alone. Here is a
reproducible example with a small ripple on a sine wave.

```python
samples = y + 0.04 * np.sin(45 * x)
fig, ax = plt.subplots()
ax.plot(x, samples)
curved_text(ax, x, samples, "measured signal", offset=14, smooth="auto")
```

`None` (the default) and zero turn smoothing off. A positive number sets
the standard deviation of a Gaussian filter in points of arc length.
The filter preserves broad bends and rounds bends narrower than its width.
Use a numeric width for raw, unaveraged data. `"auto"` takes three
quarters of an em and smooths only where the path wiggles under the label:
where the chords across half an em, laid end to end along the label, turn one
way and then the other at least twice. A curve that turns the same way all
through the label, a tight bend included, is left as it is. The test is a
heuristic that switches on and off as the label or the view moves, so give a
number for a steadier result. The smoothing comes before the rounding of
`min_radius`.

The label rides the smoothed path, not the line. Where the line wiggles by more
than the label's `offset`, it can touch the letters, so give the label an offset
larger than the wiggles.

The Gallery section [Labels on measured data](https://thiebes.github.io/curved-text/gallery.html#labels-on-measured-data)
shows a label on a line of real monthly prices, with and without `smooth`.

### Vertical alignment (`valign`)

By default the text straddles the curve (`valign="center"`). `valign` selects
which line of the text lies on the curve. `"baseline"` puts the baseline on the
curve, so the body sits above it. `"ascender"` and `"descender"` put the top or
bottom line of the text on the curve, which places the label below or above the
curve:

```python
curved_text(ax, x, y, "Amplitude", valign="baseline")
```

The shift is a single font metric applied to the whole label, so it never
disturbs the spacing or the alignment of plain text with mathtext. Combine it
with `offset` to lift the chosen line clear of the curve.

With `valign`, the same word moves from straddling the arc to hanging below it
or sitting above it. The Gallery section [`valign`: which line of the text lies on the curve](https://thiebes.github.io/curved-text/gallery.html#valign-which-line-of-the-text-lies-on-the-curve)
shows the word on an arc for each value.

### Works with seaborn, pandas, and other matplotlib-backed libraries

Pass the Matplotlib `Axes` that contains the line. Seaborn's
`sns.lineplot()` returns it directly, and the pandas method
`DataFrame.plot()` does so by default. If `grid` is the `FacetGrid` returned
by `sns.relplot()`, select the relevant subplot from `grid.axes`. If
`grid` is the `JointGrid` returned by `sns.jointplot()`, use
`grid.ax_joint` for the central plot.

Here each series has one observation per date, in date order, so the
label follows the same points as the line.

```python
import pandas as pd
import seaborn as sns

df = pd.DataFrame({
    "date": pd.date_range("2025-01-01", periods=12, freq="MS"),
    "Series A": np.linspace(100, 145, 12),
    "Series B": np.linspace(100, 113, 12),
}).melt(id_vars="date", var_name="series", value_name="level")
palette = {"Series A": "#003f7f", "Series B": "#b06306"}
fig, ax = plt.subplots()
sns.lineplot(data=df, x="date", y="level", hue="series",
             palette=palette, legend=False, ax=ax)
for name, line in df.groupby("series"):
    curved_text(ax, line["date"], line["level"], name, color=palette[name],
                pos=0.6, anchor="center", offset=8.0)
```

The Gallery section [Any matplotlib-backed axes (seaborn, pandas)](https://thiebes.github.io/curved-text/gallery.html#any-matplotlib-backed-axes-seaborn-pandas)
labels two stock market indexes with similar calls, in seaborn's `whitegrid`
theme, with each label in place of a legend entry. It also passes
`curved_text` a smoothed copy of each line, which keeps the glyphs of a label
on monthly data from tilting into each other.

## Limits

Keep the returned artist to change its appearance. For example,
`label.set_color("navy")` recolors the glyphs and leaves the casing alone.
`label.get_text()` returns the original string, including delimiters and
escapes. Text, font, curve, placement and casing are fixed at construction.
Setters for fixed Text properties raise `ValueError`. To change them,
call `label.remove()` and create a replacement. See the
[public API contract](https://thiebes.github.io/curved-text/api.html#public-api-contract)
for supported operations and migration examples.

- **Output.** The supported backends include Agg (PNG), PDF, SVG and
  PostScript (PS and EPS). In vector files, curved labels use outline paths
  by default. The text cannot be searched, selected or edited as text.
  `rasterized=True` rasterizes the label as a unit on supporting backends.
- **Axes.** Cartesian and polar axes work. On a default polar axes, pass
  angles in radians and radii as the two arrays. A constant-radius arc from
  0 to π runs right to left over the top. Use `upright=True` to turn the
  label over. Passing a 3D axes raises `TypeError`.
- **Geometry.** Narrow hairpins and jagged data can still cause overlaps
  with [automatic rounding](#labels-on-the-inside-of-a-tight-bend-min_radius).
  [Smoothing](#labels-on-measured-data-smooth) can separate the label's
  path from the plotted line. Check the result at the intended figure size.
- **Animation.** `animated=True` and `ax.draw_artist(label)` work, so a label
  can be blitted. The label draws its casing and its glyphs itself, so a
  blitting loop that draws the label draws all of it.
- **One artist.** Each label has one entry in `ax.texts`. Its parts have no
  zorder of their own. The
  casing and then the glyphs draw at the label's zorder, so an artist between
  the label's zorder and the next one covers the whole label.
- **Lifecycle.** `label.remove()` removes the label. `ax.clear()` removes it
  with the other artists. Use the same software versions to unpickle a
  saved figure.
  `legend(loc="best")` avoids the label from matplotlib 3.9.
- **Axis limits:** The label does not change the data limits. Plot the curve
  first, or set the limits yourself.
- **Text.** Each label occupies one line. For multiple lines, create separate
  labels with different offsets.
- **Font features and language** apply to plain text outside usetex from
  matplotlib 3.11. For example, `fontfeatures=["-kern"]` turns off kerning.
  Each character has its own outline, so ligatures and contextual alternates
  that need neighboring characters do not apply. Feature subranges are
  unsupported.
- **Placement.** `pos` includes the parts of the curve outside the axes
  limits. To anchor within the view, pass just the visible stretch. A value outside
  0 to 1 places the anchor on the straight extension beyond an end; a value far
  outside can place it outside the figure. Use `clip_on=False` to see an anchor
  outside the axes.
- **Cost.** Each draw recomputes placement. If pan and zoom feel slow, try
  fewer curve points. With `usetex=True`, several labels at the same font size
  can share a LaTeX job for new plain text. Redraws can reuse cached runs
  even when the curve moves. Math runs are typeset separately. See
  [LaTeX typesetting and caching](https://thiebes.github.io/curved-text/usetex.html#how-runs-are-typeset-and-cached).

## How it works

Each character (and each `$...$` run) is a part of the label, drawn from its
glyph outline and placed so that one shared text baseline follows the curve. A plain
glyph is turned rigidly: the package draws a straight line across the width of
that one glyph and turns the glyph to match. Averaging over the width keeps
neighboring glyphs smooth even when the curve has only a few points.
Sharing one baseline keeps plain text and mathtext level. The
[design notes](https://thiebes.github.io/curved-text/design.html) describe how mathtext is bent along the
curve.

All of this is measured in display space: pixels on the final figure after every
scaling step. Spacing and perpendicular offset therefore stay correct at any
dots per inch (dpi) and figure size. The layout is redone on every draw, so the
label follows resizing and interactive panning and zooming.

## Related

[matplotlib-label-lines](https://github.com/cphyc/matplotlib-label-lines) labels
one or many lines inline at a chosen or automatically picked point, each label
rotated to the local slope. `curved-text` addresses a different problem: it
makes a single string (plain or mathtext) follow a curve character by character,
with arc-length placement and a perpendicular offset, redone on every draw. Use
label-lines to replace legend entries on several lines, and curved-text to make
text follow a curve. For R users,
[geomtextpath](https://github.com/AllanCameron/geomtextpath) provides similar
functions for text along a curve in ggplot2 (an R plotting package).

For matplotlib users coming from LaTeX: curved-text is matplotlib's counterpart
of the `text along path` decoration of TikZ (a LaTeX drawing package), from
`decorations.text`. The mapping is close. `pos` and `anchor` play the role of
`text align` and the indents, and `offset` plays the role of `raise`. Text that
overruns the path follows the straight tangent extension. It is not cut off at
the end of the path.

## Documentation

Full documentation, including the API reference and the design notes, is at
[thiebes.github.io/curved-text](https://thiebes.github.io/curved-text/).
See the [example gallery](https://thiebes.github.io/curved-text/gallery.html)
for worked examples and the
[compatibility policy](https://thiebes.github.io/curved-text/compatibility.html)
for supported installations and deprecation notices starting with 1.0.0.

## Citing curved-text

If you use curved-text in research, please cite the software in your
references. The [citation file](https://github.com/thiebes/curved-text/blob/main/CITATION.cff)
contains the project's citation metadata; GitHub also provides formatted
citations through its "Cite this repository" link.

For reproducible research, cite the particular release you used. The
[Zenodo concept DOI](https://doi.org/10.5281/zenodo.20725006) links to the
archive across versions. Select the corresponding release in Zenodo's
version list and use its citation, including the version-specific DOI.

## Contributing

Bug reports, feature requests, and pull requests are welcome. See
[CONTRIBUTING.md](https://github.com/thiebes/curved-text/blob/main/CONTRIBUTING.md)
for the development install, how to run the tests, linting, and the rest of the
workflow. By participating you agree to the
[Code of Conduct](https://github.com/thiebes/curved-text/blob/main/CODE_OF_CONDUCT.md).
The [authorship policy](https://github.com/thiebes/curved-text/blob/main/AUTHORSHIP.md)
describes how authorship is determined, and the
[contributor list](https://github.com/thiebes/curved-text/blob/main/CONTRIBUTORS.md)
acknowledges contributions to the project.

## Development and AI use

Generative AI tools have assisted the development and maintenance of this
package. The project maintainer directs the project and is responsible for
reviewing and accepting changes, testing releases, and publishing them.
Other contributors have made substantive technical contributions of their own.
Human contributions, including AI-assisted work, are recognized according to
the [authorship policy](https://github.com/thiebes/curved-text/blob/main/AUTHORSHIP.md).

- **Design and direction.** The maintainer established the original
  architecture, including chord-across-width placement, the `_CurveFrame`
  display-space geometry, tangent-extension overflow, and the choice to support
  mathtext by bending glyph outlines along the curve. The mathtext feature was
  iterated against real problems found in use, including the baseline-alignment
  fix and the move from a per-character stroke to a single box casing once the
  per-letter halo was found to leave gaps. AI assisted in drafting the design
  documents and the implementation against these decisions.
- **Code.** Much of the original implementation in `src/curved_text/` was
  drafted with substantial AI assistance against that design, then reviewed
  and revised by the maintainer. Contributors have since extended the
  implementation, including its LaTeX rendering and font shaping support.
  The maintainer oversees cross-version compatibility (the test suite runs
  against a matplotlib floor and a pre-release), packaging, and releases.
- **Tests.** The test suite in `tests/` was drafted with AI assistance and
  reviewed by the maintainer, and is run in CI on every change.
- **Documentation.** The README, API reference, and example gallery prose were
  drafted with AI assistance and edited by the maintainer.
- **How AI was used.** The maintainer has primarily used Anthropic's Claude for
  conversational and agentic drafting, and OpenAI's ChatGPT for code review,
  testing, and documentation work. Human contributors provide the problem
  framing, make design decisions, and evaluate the results of AI-assisted work.

AI-generated contributions are subject to human review before acceptance into
the project.

## License

MIT
