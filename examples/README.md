# Gallery

This page shows what [`curved-text`](https://github.com/thiebes/curved-text#readme)
does, one figure per feature. Each figure comes from a script in
the repository's
[`examples/`](https://github.com/thiebes/curved-text/tree/main/examples)
directory, and the link under each figure points to that script. To run the
scripts, see [Running the scripts](#running-the-scripts).

The short calls below show the placement and styling options. They assume
the imports, axes and data from the linked script. In a panel comparison,
use the value printed under the panel for the corresponding variable.

## The case for the tool

### Contour labels on a topographic map

The figure shows real terrain: elevation from matplotlib's
`jacksboro_fault_dem.npz` sample data, a digital elevation model (a grid of
ground heights) near the Jacksboro fault in Tennessee, with contours every 50 m.
A contour label is the classic label along a curve, and it needs the curve to
be smooth. The script therefore smooths the terrain with a Gaussian filter
(standard deviation six cells) before it contours it, and maps the escarpment,
where the contours run long and simple. Each contour is a path whose direction
`ax.contour` chooses, and many paths run from right to left on screen, so the
script passes `upright=True` and every label reads left to right.

The map is dark, and the labels and contour lines are white. The script places
each label on the straightest stretch of its contour that has no other contour
near its center and where the shading sampled along the contour is dark enough
for white text to reach the 4.5:1 contrast of the Web Content Accessibility
Guidelines (WCAG). It skips a contour with no such stretch, a label that would
come too close to one already placed, and a second label for an elevation
already labeled, and it labels each elevation on the contour with the most room.
Each label sits on its own contour line, which runs through the text, so the
reader sees which line it names. A `box` casing would hide the ends of that
line, and a halo drawn on each glyph would overlap its neighbors.

![Dark shaded relief map of the terrain near the Jacksboro fault, with longitude from 84.30 to 84.08 degrees west and latitude from 36.48 to 36.70 degrees north. Pale contour lines every 50 meters run from the upper right to the lower left along an escarpment between high ground at the left and a dark basin at the right. Nine contours carry a white label placed on the contour line itself, one for each of 300, 350, 400, 500, 550, 650, 750, 800, and 850 meters. The labels at 750, 800, and 850 meters sit on the winding contours of the ridge at the left. Every label reads left to right.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/20_topographic_map.png)

[example_20_topographic_map.py](https://github.com/thiebes/curved-text/blob/main/examples/example_20_topographic_map.py)

### Direct labeling replaces the legend

Each curve carries its own label, so the reader needs no legend. In (a), a
legend maps colors to curves, and the eye must move between the key and the
data. In (b), each curve is labeled along its own curve.

![Two panels with the same three cooling curves. In (a), a legend decodes each line by color. In (b), each curve carries its own label, tau = 1.5 s, 3 s, or 6 s, along the curve, so no legend is needed.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/01_direct_labeling.png)

[example_01_direct_labeling.py](https://github.com/thiebes/curved-text/blob/main/examples/example_01_direct_labeling.py)

### Hello, curve

One label follows one curve. It is centered, with a small perpendicular offset.

![A sine wave with the text 'text that follows the curve' placed along its falling part, each character turned to match the curve under it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/02_sine_hello.png)

[example_02_sine_hello.py](https://github.com/thiebes/curved-text/blob/main/examples/example_02_sine_hello.py)

### Mathtext follows the curve too

A `$...$` run is laid out by matplotlib's mathtext engine and bent along the
curve in the same way as plain text. Plain and math runs mix in one string. On
this gentle curve, the radical (square-root sign), the parentheses, and the
superscripts stay joined.

![A mathtext expression, E = square root of ((pc) squared + (mc squared) squared), as a label above an arch-shaped curve. The square-root bar and the superscripts bend with the curve and stay connected.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/10_mathtext.png)

[example_10_mathtext.py](https://github.com/thiebes/curved-text/blob/main/examples/example_10_mathtext.py)

On a bend tighter than the height of the expression, the label rides a rounded
copy of the curve, so the expression does not fold. The
[README](https://thiebes.github.io/curved-text/index.html#mathtext) explains
the rounding, and [Labels on the inside of a tight bend](#labels-on-the-inside-of-a-tight-bend)
shows it.

### Plain words and math share one baseline

Plain words and math runs in one label share a single baseline. The math
symbols sit level with the surrounding words, and a superscript lifts only the
exponent, not the body.

![The label 'mass m and speed c give E = mc squared' along an arch with valign 'baseline'. The math symbols sit level with the plain words, and only the exponent 2 is raised.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/15_mixed_alignment.png)

[example_15_mixed_alignment.py](https://github.com/thiebes/curved-text/blob/main/examples/example_15_mixed_alignment.py)

### LaTeX typesets the labels under usetex

Under LaTeX typesetting (usetex), LaTeX sets the curved labels in the same
typeface as the tick labels and axis labels. The figure is the direct-labeling
figure drawn this way, with the `text.usetex` rcParam (a matplotlib runtime
setting) set to true and the serif font family. This script checks for both
`latex` and `dvipng` and skips the figure if either is missing. The page
[LaTeX typesetting (usetex)](https://thiebes.github.io/curved-text/usetex.html)
explains plain text, Greek letters, the preamble, and caching.

![Three cooling curves, temperature T in degrees Celsius against time t in seconds from 0 to 10, with tau = 1.5 s, 3 s, and 6 s, each labeled along its own curve. The tick labels, axis labels, and curve labels are all set in the same serif LaTeX typeface.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/16_usetex.png)

[example_16_usetex.py](https://github.com/thiebes/curved-text/blob/main/examples/example_16_usetex.py)

## The placement controls

`pos`, `anchor`, `offset`, and `valign` are independent. Each multi-panel
figure in this section varies one of them and holds the others fixed.

### `pos`: where the label is anchored, as a fraction of arc length

The ring marks the anchor point. `pos` runs from the first point of the curve
(0.0) to the last point (1.0). The default is 0.5.

Every panel makes this call, with the argument its caption names:

```python
curved_text(ax, x, y, "label", pos=pos, anchor="center", offset=7.0)
```

![Five panels of one arch-shaped curve with the word 'label' at pos = 0.0, 0.25, 0.5, 0.75, and 1.0. A ring marks the anchor point. It moves from the left end of the arch to the right end, and the label follows it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/03_pos_sweep.png)

[example_03_pos_sweep.py](https://github.com/thiebes/curved-text/blob/main/examples/example_03_pos_sweep.py)

### `anchor`: which part of the label lands at `pos`

The ring stays at `pos=0.5` in every panel. The start, the middle, or the end
of the word sits on it. The default is `"center"`.

Every panel makes this call, with the argument its caption names:

```python
curved_text(ax, x, y, "anchored", pos=0.5, anchor=anchor, offset=7.0)
```

![Three panels of the same arch with the word 'anchored' and a ring at the top. With anchor 'start' the word begins at the ring and runs to the right. With 'center' it is centered on the ring. With 'end' it ends at the ring.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/04_anchor_triptych.png)

[example_04_anchor_triptych.py](https://github.com/thiebes/curved-text/blob/main/examples/example_04_anchor_triptych.py)

### `offset`: a perpendicular shift off the curve

`offset` shifts the label at a right angle to the curve, in points (1/72
inch). A positive value moves the label to the left of the direction of
travel, which is above a curve that runs from left to right. The default is
0.0. The ring marks the anchor point on the curve. In the middle panel,
the ring covers part of the word because the offset is zero.

Every panel makes this call, with the argument its caption names:

```python
curved_text(ax, x, y, "offset", pos=0.5, anchor="center", offset=offset)
```

![Three panels of an arch with the word 'offset' and a ring on the curve. At offset -14 the word sits below the curve. At 0 it is centered on the curve and crosses it. At 14 it sits above the curve.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/05_offset_ladder.png)

[example_05_offset_ladder.py](https://github.com/thiebes/curved-text/blob/main/examples/example_05_offset_ladder.py)

### `valign`: which line of the text lies on the curve

By default the text straddles the curve (`valign="center"`). With `"baseline"`,
the text baseline lies on the curve: the body sits above the curve and the
descenders below it. With `"ascender"` or `"descender"`, the top or the bottom
of the text lies on the curve. The shift is one font metric applied to the
whole label, so it does not change the spacing or the alignment of plain text
with mathtext.

Every panel makes this call, with the argument its caption names:

```python
curved_text(ax, x, y, "Amplitude", pos=0.5, anchor="center", valign=valign)
```

![Four panels with the word 'Amplitude' on an arc, one for each valign value. With 'center' the word straddles the arc. With 'baseline' it sits above the arc. With 'ascender' it hangs below the arc. With 'descender' it sits above the arc, clear of it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/14_valign.png)

[example_14_valign.py](https://github.com/thiebes/curved-text/blob/main/examples/example_14_valign.py)

## Common problems and edge cases

### Why a label reads upside down: direction of travel

A label reads in the order of the points of its curve as they appear on screen.
The arrowhead at the end of each curve marks that direction. The figure shows
four ways to label the same sine curve.

- (a) The points run from left to right, so the label is upright.
- (b) The arrays are reversed, so the points run from right to left and the
  label is upside down.
- (c) The x axis is inverted, so the points also run from right to left on
  screen, with the same result.
- (d) The x axis is inverted and `upright=True` is passed, so the label turns
  over and reads left to right.

`pos` counts from the first point, and `offset` is measured to the left of the
direction of travel. Reversing the arrays therefore also moves the label along
the curve and to its other side. With `upright=True`, the label covers the same
stretch of the curve and turns over, and a positive `offset` is toward the tops
of the letters. In each caption, `...` stands for the same arguments:
`pos=0.4, anchor="center", offset=7.0`.

![Four panels of one sine curve, each with an arrowhead at the end of the curve and the label 'reads this way'. In (a), the call is the plain one, the points run left to right, and the label is upright. In (b), the call uses x[::-1], y[::-1], and the label is upside down. In (c), the call follows ax.invert_xaxis(), and the label is upside down. In (d), the call follows ax.invert_xaxis() and passes upright=True, and the label is upright.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/17_direction_of_travel.png)

[example_17_direction_of_travel.py](https://github.com/thiebes/curved-text/blob/main/examples/example_17_direction_of_travel.py)

### An overrun follows the end tangent

A label that is longer than its curve is not clipped. The curve is extended
along its end tangent (dashed), and the glyphs that overrun the end lie on that
straight line.

![A curve that ends on a falling slope, with a dashed straight line continuing in the end direction. The label 'this label overruns the curve end' follows the curve and then continues along the dashed line.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/06_overrun_tangent.png)

[example_06_overrun_tangent.py](https://github.com/thiebes/curved-text/blob/main/examples/example_06_overrun_tangent.py)

### The label follows the curve when the aspect ratio changes

The same curve and the same call are drawn at two aspect ratios. The layout is
recomputed on every draw, in display space, so the spacing and the offset stay
correct. The label is not stretched or sheared. The next section animates the
interactive case, pan and zoom.

Both panels make this call:

```python
curved_text(ax, x, y, "same call, any shape", pos=0.5, anchor="center", offset=8.0)
```

![The same sine curve and the label 'same call, any shape' in a wide panel (a), captioned wide aspect, and a narrow panel (b), captioned narrow aspect. In both, the characters keep their shape and follow the curve; the label is not stretched or sheared.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/07_aspect_ratio.png)

[example_07_aspect_ratio.py](https://github.com/thiebes/curved-text/blob/main/examples/example_07_aspect_ratio.py)

### The label follows the curve through pan and zoom

One call draws the label. After that, only the axis limits change, on every
frame, as interactive zooming and panning change them. The view zooms in
toward the label, pans along the curve, and zooms back out to the start. The
label stays on its curve through every change of scale and position. The axes
box and the width of the tick labels are fixed, so nothing else on the figure
moves. The label lies on the rising slope after the first trough. The script
passes only that piece of the curve, so the label stays in view throughout:

```python
curved_text(ax, x[stretch], y[stretch], "stays on the curve", pos=0.5,
            anchor="center", offset=7.0)
```

![Animation of a damped oscillation with the label 'stays on the curve' on one rising slope. The view zooms in, pans along the curve, and zooms out, and the label stays on the curve throughout.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/25_pan_zoom.gif)

[example_25_pan_zoom.py](https://github.com/thiebes/curved-text/blob/main/examples/example_25_pan_zoom.py)

### Even spacing on a tight bend

`crowding="curvature"` keeps glyphs from colliding on the inside of a tight
bend. Characters are placed one after another by their own widths, so on a
sharp bend the glyphs come close together on the inside of the curve. The
option adds an even gap, a space added between every pair of
characters, that grows with the local curvature. The inside edges then stop
colliding. A deadband (a range below which no gap is added) applies: a gentle
bend stays below it. Panels (c) and (d), a gentle bend, are therefore
identical. Only the tight bend, panels (a) and (b), changes.

Every panel makes this call, with the argument its caption names:

```python
curved_text(ax, x, y, "winds", pos=0.5, anchor="center", offset=-13.0,
            crowding=crowding)
```

![Four panels with the word 'winds'. In (a) and (b), a tight semicircle: with crowding 'none' the characters crowd on the inside of the bend, and with 'curvature' they are spaced apart. In (c) and (d), a gentle arc, with 'none' and 'curvature': the two look the same.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/13_crowding.png)

[example_13_crowding.py](https://github.com/thiebes/curved-text/blob/main/examples/example_13_crowding.py)

### Labels on the inside of a tight bend

`min_radius` keeps a label from folding on the inside of a bend tighter than the
label is tall. The curve is a valley whose radius at the bottom is smaller than
the text. Without the rounding, in (a) the expression folds over itself and in
(c) the letters of an offset label overlap and change order. By default, in (b)
and (d), the label rides a rounded copy of the curve, a path whose radius is at
least 1.5 times the height of the label's ink on the inside of the bend. The
label then leaves the curve a little at the tightest part of the bend. Panels
(a) and (b) are the math label, and (c) and (d) are plain text with an `offset`
toward the inside of the bend.

Every panel makes this call, with the label and the argument its caption names.
Panels (c) and (d) add `offset=22.0`:

```python
curved_text(ax, x, y, text, fontsize=14, min_radius=min_radius)
```

![Four panels of a label on a valley whose bend is tighter than the text. In (a), with min_radius None, a math expression with a fraction, a radical, and a sum folds over itself at the bottom of the valley. In (b), with 'auto', it rides a rounded path and stays whole. In (c), with None, the letters of 'Temperature' offset toward the inside of the bend overlap. In (d), with 'auto', the letters keep their order.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/27_tight_bends.png)

[example_27_tight_bends.py](https://github.com/thiebes/curved-text/blob/main/examples/example_27_tight_bends.py)

### Labels on measured data

`smooth` smooths the path a label rides, so a label on a line of measured data
does not tilt and step with the line's wiggles. The line is monthly closing
prices of Microsoft from the `Stocks.csv` sample data, averaged over six
months, which still wiggles at about the width of a letter. Without `smooth`, in
(a), the letters of the label tilt and step with those wiggles. With
`smooth="auto"`, in (b), the label rides a smoothed copy of the path, where
the path wiggles under the label, and the letters sit evenly. The line is drawn
as it is in both panels, and the label has an offset of 14 points, larger than
the wiggles, so the line does not touch the letters.

Every panel makes this call, with the argument its caption names:

```python
curved_text(ax, dates[span], prices[span], "Microsoft", offset=14, fontsize=16,
            smooth=smooth)
```

![Two panels of a label on a rising line of monthly Microsoft prices, 2012 to 2017, on a log axis. In (a), with smooth None, the letters of 'Microsoft' tilt and step with the line's small wiggles. In (b), with 'auto', the letters sit evenly along a smoothed path.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/28_smooth.png)

[example_28_smooth.py](https://github.com/thiebes/curved-text/blob/main/examples/example_28_smooth.py)

### Gaps in the curve

A curve has gaps where it has no value to draw. Panel (a) has NaN (not a
number) points. Panel (b) has masked points, which a NumPy masked array hides.
Panel (c) has zeros on a log axis, which cannot show them. A stretch is a
connected piece of the curve between gaps. The label follows only the stretch
that holds its anchor, and `pos` is measured along the drawn length. In (c),
the log axis masks the zeros (`nonpositive="mask"`), so the plotted line
breaks where the stretch does. The label treats the zeros as gaps whatever
that setting is. To run a label across gaps, pass a smooth curve that follows
the data instead.

Every panel makes this call, on the curve its caption builds:

```python
curved_text(ax, x, y, "a stretch", pos=0.5, anchor="center", offset=6.0)
```

![Three curves with gaps: NaN points in (a), masked points in (b), and zeros on a log axis in (c), where the plotted curve runs between about 0.3 and 10. Each curve breaks into separate stretches, and the label 'a stretch' follows only the middle stretch, the one that holds its anchor.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/26_gaps.png)

[example_26_gaps.py](https://github.com/thiebes/curved-text/blob/main/examples/example_26_gaps.py)

## Styling and integration

### Styling every character

In this figure, one call sets the color, size, weight and font family of
every character. To change the color later, use `label.set_color()`. To
change the font, replace the label. The
[API reference](https://thiebes.github.io/curved-text/api.html#public-api-contract)
lists which properties affect the glyphs and which apply to the whole artist.

![The label 'styled per character' in bold, blue, serif type along a falling curve. It shows that color, size, weight, and font family apply to every character.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/08_styling_passthrough.png)

[example_08_styling_passthrough.py](https://github.com/thiebes/curved-text/blob/main/examples/example_08_styling_passthrough.py)

### Clear the lines behind the label

`box=True` draws a casing: a band that follows the curve at the label's height,
under the glyphs. The label stays legible where it crosses other lines. The
casing is a single fill, so it covers plain text and mathtext alike. A lighter
alternative is a halo: a thin white `withStroke` that closely follows each
glyph, passed through `path_effects`.

Every panel makes this call, with the argument its caption names:

```python
curved_text(ax, x, y, r"signal $s(t) = A\,e^{-t/\tau}$", pos=0.5,
            anchor="center", offset=0.0, box=box)
```

![Two panels with the same label over three gray lines. In (a), without box, the lines pass through the text. In (b), with box=True, a white band behind the label hides the lines under it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/11_box.png)

[example_11_box.py](https://github.com/thiebes/curved-text/blob/main/examples/example_11_box.py)

### Box versus a path-effects stroke

A wide stroke fails where a casing succeeds. The same plain-text label is drawn
over the same lines two ways. A wide `withStroke` is applied to each glyph
separately, so the strokes of neighboring glyphs overlap and the lines show
through small gaps. `box` is a single fill under the whole label, so it covers
plain text cleanly. For solid coverage under plain text, use `box`.

In (a), use a six-point white stroke. For (b), replace the
`path_effects` argument with `box=True`.

```python
from matplotlib.patheffects import withStroke

curved_text(ax, x, y, "crossing the gridlines", pos=0.5, anchor="center",
            offset=0.0, fontsize=18,
            path_effects=[withStroke(linewidth=6, foreground="white")])
```

![Two panels with the label 'crossing the gridlines' over gray lines. In (a), a white stroke of linewidth 6 on each character leaves small gaps where the lines show through between characters. In (b), one white band under the whole label hides the lines completely.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/12_box_vs_stroke.png)

[example_12_box_vs_stroke.py](https://github.com/thiebes/curved-text/blob/main/examples/example_12_box_vs_stroke.py)

### A halo or a box

A thin halo and a casing clear thin lines in different ways. The same label is
drawn over a family of thin lines that cross it. In (a), the halo hides the
lines only where they touch the glyphs, so the lines stay readable between and
around the glyphs. In (b), the casing, here in its color-string form (white, to
match the page), is one band under the whole label. It clears heavy lines
completely but erases every line inside the band. Use the halo for thin lines
and dense figures, and the casing where the lines behind the label are heavy. A
wide stroke blurs the glyphs together, as the section
[Box versus a path-effects stroke](#box-versus-a-path-effects-stroke) shows.

For the thin halo in (a), reduce the stroke to two points. For (b), replace
the `path_effects` argument with `box="white"`.

```python
from matplotlib.patheffects import withStroke

curved_text(ax, x, y, "legible over thin lines", pos=0.5, anchor="center",
            offset=10.0, fontsize=16, zorder=3,
            path_effects=[withStroke(linewidth=2, foreground="white")])
```

![Two panels with the label 'legible over thin lines' over a dense field of thin diagonal gray lines. In (a), a thin white halo around each character clears the lines only next to the characters. In (b), a white band clears all lines behind the label.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/19_halo_or_box.png)

[example_19_halo_or_box.py](https://github.com/thiebes/curved-text/blob/main/examples/example_19_halo_or_box.py)

### Several labels on one curve

One call per label, each at its own `pos`, repeats a curve's name along the
curve, as inline contour labels do. Each label clears the thin reference lines
behind it with a casing in its dict form. `color` sets the color of the band
(white, to match the page), and `pad` sets its height relative to the tallest
glyph. The reference lines show where the band cuts them.

![A damped oscillation over horizontal gray lines, labeled 'damped response' three times along its length. Each label has a white band that cuts the gray lines behind it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/18_repeated_labels.png)

[example_18_repeated_labels.py](https://github.com/thiebes/curved-text/blob/main/examples/example_18_repeated_labels.py)

### Any matplotlib-backed axes (seaborn, pandas)

Pass the individual Matplotlib axes returned by `sns.lineplot` or
`pandas.DataFrame.plot`. Here pandas reads the `Stocks.csv` sample data
and seaborn draws a 12-month rolling mean for each index. Each label follows
a further smoothed section of its line. The script sets the `whitegrid`
theme and Matplotlib's bundled DejaVu Sans inside a temporary style context
so that a system font such as Arial cannot change the spacing. See
[Running the scripts](#running-the-scripts) for dependencies and sample data.

![Line chart of two stock market indexes from 1990 to 2022, drawn by seaborn. The label 'NASDAQ Composite' runs along the upper line, which rises steeply after 2016. The label 'S&P 500' runs along the lower line. There is no legend.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/09_seaborn_pandas.png)

[example_09_seaborn_pandas.py](https://github.com/thiebes/curved-text/blob/main/examples/example_09_seaborn_pandas.py)

## Applications

### Blackbody spectra

Planck's law gives the spectral radiance of a blackbody. The figure shows four
temperatures, from a cool star to the Sun's effective temperature, 5772 K, on a
logarithmic radiance axis. Each label follows its own curve, just past the peak.
Wien's law puts the peak at the wavelength 2898 μm K / T. The script passes
`curved_text` only that piece of each curve. On this axis, most of a curve's
length is its steep rising part at short wavelengths, which lies far below the
axes. A `pos` along the whole curve would count length that the reader never
sees.

![Four blackbody spectra on a logarithmic radiance axis, wavelength 0.1 to 3 micrometers, labeled 5772 K (the Sun), 5000 K, 4000 K, and 3000 K. Hotter bodies give higher curves with peaks at shorter wavelengths, near 0.5, 0.6, 0.7, and 1.0 micrometers. Each label sits just past the peak of its curve.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/21_blackbody.png)

[example_21_blackbody.py](https://github.com/thiebes/curved-text/blob/main/examples/example_21_blackbody.py)

### Text around a circle and along a spiral

(a) Each half of the circle is traced from the left side to the right side: the
top half clockwise and the bottom half counterclockwise. Both labels therefore
run from left to right on screen and read upright, outside the circle. (b) A
sentence winds outward along the inside of an Archimedean spiral, r = aθ. Here
r is the distance from the center, θ is the angle, and a is a constant. The
turns keep an even spacing. Along the bottom of each turn, the text runs from
right to left on screen and reads upside down, as
[the direction-of-travel section](#why-a-label-reads-upside-down-direction-of-travel)
explains. `upright=True` does not help here: it turns a whole label, and this
one winds around.

Both panels use Cartesian axes with the curves expressed as `x, y` pairs.
For a polar plot, pass angles in radians and radii directly. For example,
this draws the top half of a circle from right to left and turns the
label upright.

```python
import matplotlib.pyplot as plt
import numpy as np
from curved_text import curved_text

fig, ax = plt.subplots(subplot_kw={"projection": "polar"})
theta = np.linspace(0, np.pi, 200)
radius = np.ones_like(theta)
ax.set_ylim(0, 1.5)
ax.plot(theta, radius)
curved_text(ax, theta, radius, "upper arc", upright=True, offset=8)
plt.show()
```

![In (a), a circle with 'its circumference is 2πr' upright above it and 'and its area is πr²' upright below it. In (b), the sentence 'an Archimedean spiral, r = aθ, keeps the same distance between its turns, so a long sentence can wind out from its center at an even spacing' winds outward along a spiral, upside down where the spiral runs from right to left.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/22_circle_spiral.png)

[example_22_circle_spiral.py](https://github.com/thiebes/curved-text/blob/main/examples/example_22_circle_spiral.py)

### Stock prices on real dates

The figure plots monthly values from the `Stocks.csv` sample data on a log
axis. It shows adjusted closing prices for three stocks, which include
reinvested dividends, and the Standard & Poor's 500 (S&P 500) price index,
which does not include dividends. Each series is relative to January 1990 and
smoothed with a 12-month rolling mean. The dates go to `plot` and
`curved_text` as `datetime64` values. Even after smoothing, a monthly line has
small bends at the scale of one character, which would tilt neighboring glyphs
toward each other. Each label therefore follows a smoothed copy of its line,
filtered once more by a Gaussian filter about one character wide. The copy
follows the line without the small bends and is never drawn. The seaborn
figure labels its lines the same way.

![Line chart on a logarithmic axis, 1990 to 2022, relative to January 1990, for Microsoft, IBM, Xerox, and the S&P 500. Microsoft ends near 740 times its 1990 value, the S&P 500 near 13, IBM near 12, and Xerox near 2. Each line carries its own label.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/23_stocks.png)

[example_23_stocks.py](https://github.com/thiebes/curved-text/blob/main/examples/example_23_stocks.py)

### Streamlines past a cylinder

In potential flow, a uniform stream of speed U passes a cylinder of radius a.
The stream function is psi = U (r - a²/r) sin θ, where r is the distance from
the cylinder's axis and θ is the angle from the direction of the flow. A
streamline is a curve of constant psi, so `ax.contour` of psi gives each one as
one continuous path. (`streamplot` splits its output into short pieces.) Lengths
are in units of a, and psi is in units of U a. Each label sits where its
streamline passes over the cylinder. The paths from `ax.contour` happen to run
from left to right here, and the script still passes `upright=True`, which keeps
the labels upright if a contouring routine returns a path the other way.

![Eight streamlines of flow from left to right past a gray cylinder of radius 1 centered at the origin, for x and y from minus 4 to 4 and minus 2.6 to 2.6. Four streamlines pass above the cylinder, labeled psi = 0.5, 1, 1.5, and 2, and four pass below it, labeled psi = minus 0.5, minus 1, minus 1.5, and minus 2. Each streamline bends to pass the cylinder and straightens to level far from it.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/24_streamlines.png)

[example_24_streamlines.py](https://github.com/thiebes/curved-text/blob/main/examples/example_24_streamlines.py)

## Running the scripts

From the root of a repository clone, install the `examples` extra and
run the generator. It writes the figures it can render into
[images/](https://github.com/thiebes/curved-text/tree/main/examples/images):

```bash
python -m pip install -e ".[examples]"
python examples/generate_all.py
```

Check the printed filenames. A skipped script leaves any old file in
place. A complete run currently writes 27 PNGs and one animated GIF.
To run one script, use the same environment.

```bash
python examples/example_02_sine_hello.py
```

Most scripts need only matplotlib and numpy, which the package installs. Five
scripts have further requirements:

- The seaborn figure (09) needs seaborn and pandas, which the `examples` extra
  installs.
- The usetex figure (16) needs LaTeX with `dvipng`, which pip does not install.
  Without them the script skips its figure.
- The seaborn figure (09), the stock price figure (23), and the measured data
  figure (28) read the `Stocks.csv` sample data. matplotlib 3.5 does not
  include it, and all three scripts skip their figures there.
- The topographic map (20) reads the `jacksboro_fault_dem.npz` sample data and
  skips its figure where matplotlib does not include it.

## House style

The scripts share these conventions:

- The palette comes from the author's Diffusion Insight Computation Engine
  ([DICE](https://github.com/thiebes/DICE)) project. Its shades meet the Web
  Content Accessibility Guidelines (WCAG) 4.5:1 contrast minimum for text.
- Each data series draws its line and its label in the same shade. Every label
  is placed along its own line, so the figures do not depend on color.
- The background is white, sizes are in centimeters, and the resolution is an
  explicit number of dots per inch (dpi).
- Most panels hide their axes on purpose. The subject is the geometry of text
  on a curve, and numeric ticks would distract from it.
- The figures that plot data keep their axes and units: direct labeling, its
  usetex version, the seaborn figure, and the applications. So do the log-axis
  panel of the gaps figure, whose subject is the scale, and the pan-and-zoom
  animation, whose moving ticks show the view changing.
- The caption under a panel gives the call that drew it. Where every panel of
  a figure makes the same call, its section gives that call once, and each
  caption shows only what differs. The applications have no captions; their
  paragraphs explain them.
