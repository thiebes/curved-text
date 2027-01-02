# LaTeX typesetting (usetex)

LaTeX (a typesetting system built on TeX, a program that sets type) can typeset
a curved label, so the label matches the other LaTeX text in the figure. This
page covers how to turn it on, what it requires, how plain text and Greek
letters behave, how to set up the preamble, and how `valign` changes. The
[README](https://thiebes.github.io/curved-text/index.html) has a short summary,
and the [API reference](https://thiebes.github.io/curved-text/api.html) lists
every parameter.

## Enable usetex

Set matplotlib's `text.usetex` rcParam (a matplotlib runtime setting), or pass
`usetex=True` to `curved_text`:

```python
import matplotlib.pyplot as plt
import numpy as np
from curved_text import curved_text

x = np.linspace(0, 2 * np.pi, 400)
y = np.sin(x)
fig, ax = plt.subplots()
ax.plot(x, y)
curved_text(ax, x, y, r"yield 50% at $\sqrt{\bar{\sigma}_G}$", usetex=True)
plt.show()
```

The usetex setting is fixed when the label is created, as matplotlib fixes it
for each text. Set the rcParam or pass `usetex=True` before you create the
label.

In the next figure, the rcParam and the serif font family make the tick labels,
the axis labels, and the curve labels share one LaTeX typeface. With the
default sans-serif family, words in text mode are set in Computer Modern Sans,
while math stays in the serif Computer Modern.

![Three cooling curves, temperature T in degrees Celsius against time t in seconds from 0 to 10, with tau = 1.5 s, 3 s, and 6 s, each labeled along its own curve. The tick labels, axis labels, and curve labels are all set in the same serif LaTeX typeface.](https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/16_usetex.png)

## Requirements

For curved labels, install `latex` and the fonts and packages needed by
matplotlib's preamble. The library reads the glyph outlines from LaTeX's DVI
file. On Debian or Ubuntu, `texlive-latex-extra` and `cm-super` provide
`type1cm` and `type1ec`. Check that `latex` and `kpsewhich` are on your
search path and that the two package lookups print file paths.

```bash
latex --version
kpsewhich type1cm.sty
kpsewhich type1ec.sty
```

Ordinary matplotlib text, such as the tick labels in the figure above,
can require additional tools depending on the backend and matplotlib
version. The [gallery script](https://github.com/thiebes/curved-text/blob/main/examples/example_16_usetex.py)
checks for both `latex` and `dvipng` so it also works with Agg versions
that use `dvipng` to render those ticks. Installing the Python `examples`
extra does not install TeX or `dvipng`.

## Plain text and Greek letters

A plain run is a piece of plain text between math runs, or between a math run
and an end of the string. Math runs are the `$...$` parts.

Plain text is typeset literally. The characters `%`, `#`, `&`, and the other
TeX markup characters print as themselves. TeX commands work only inside
`$...$`. matplotlib's own usetex text differs: it needs `r"50\%"` for a percent
sign. A straight `"` is typeset as a closing curly quote, as in matplotlib's
own usetex text.

Plain text is limited to characters that the LaTeX preamble (the setup commands
that come before the text) can typeset. By default, a Greek letter in plain
text is a LaTeX error, as it is in matplotlib's own usetex text. A Greek letter
in a math run (`$\lambda$`) is italic, as a variable should be. An upright
Greek letter in plain text, such as a name or a unit, needs a LaTeX package and
one declaration per letter. The next section shows a recipe.

## The preamble and the order of setup

The library leaves the preamble to you. It does not load packages, because the
preamble is one global setting for every usetex text in the figure, including
the layout passes that measure the label. A package loaded only during the
library's own draws would measure and draw with different preambles. A package
loaded globally would change your other usetex text.

To print an upright Greek letter in plain text, install the `upgreek`
package and declare each letter in your preamble. Reuse the imports and
curve from the first example, but create a fresh figure.

```python
import matplotlib as mpl

mpl.rcParams["text.latex.preamble"] = (
    r"\usepackage{upgreek}"
    r"\DeclareUnicodeCharacter{03BB}{\ensuremath{\uplambda}}"
)
fig, ax = plt.subplots()
ax.plot(x, y)
curved_text(ax, x, y, r"plain λ, math $\lambda$", usetex=True)
plt.show()
```

Set the LaTeX preamble and the font family and font lists before the figure is
first drawn. matplotlib caches text measurements per figure without the
preamble.

If you change these settings after a draw, a redraw of the same
figure keeps the old measurements of math runs and of text typeset one
character at a time. Plain runs follow the change, so one label can mix two
fonts. matplotlib's own usetex text also keeps the old measurements. After you
change the settings, create the figure again.

LaTeX takes the font family from the `font.family` rcParam, as for matplotlib's
own usetex text. The `fontfamily` keyword therefore has no effect.

## How runs are typeset and cached

LaTeX typesets each plain run in one pass, with kerning (adjustment of the
space between particular pairs of characters) as TeX sets it. Each space is one
interword space, without the extra space that TeX adds after a period. A tab
counts as a space.

Some plain runs are typeset one character at a time, without kerning. This
happens when a run holds a character that TeX builds from several pieces, such
as an accented letter in the default encoding. It also happens for a character
that can print nothing, such as a soft hyphen.

**First draw with an empty cache.** Starting LaTeX can take much longer
than placing the glyphs. With the default empty user preamble, curved-text
can batch uncached plain runs at a common font size across labels, even on
different axes in one figure. For example, the three labels in the figure
above can share a job for the plain text after each `$\tau$`. LaTeX handles
math runs and font measurements separately. Different sizes and limits on
batch size can also require more jobs.

A nonempty `text.latex.preamble` keeps runs separate because commands in
one run could affect another. If a batch fails, curved-text tries smaller
groups and can retry a run on its own. It also reuses existing standalone
DVI files. The per-character fallback described above still applies.

**Redraws and new figures.** Each plain run has its own cache entry, keyed
by text, size and font and preamble settings. You can reuse a run without
recreating its original group of labels. A redraw still computes placement,
but can use the in-memory layouts. After eviction, a saved DVI may avoid
another LaTeX invocation.

When timing a figure, report the first draw separately from redraws and
say whether matplotlib's disk cache was empty. Restarting Python clears the
in-memory cache but can leave the DVI files available.

## Vertical alignment (`valign`)

Under usetex, the `valign` lines come from the TeX font as LaTeX draws it, not
from the matplotlib font named by the font properties. The ascender and
descender lines are the height and depth that TeX measures for the text `()gy`
in the font it sets the label in.

The ascender line is the one that `valign="ascender"` puts on the curve. Under
usetex, it lies about 0.06 em above the tops of capital letters (1 em is the
font size). Without usetex, it lies about 0.2 em above them in the default
font, DejaVu Sans, on the line that the font reserves for line spacing. Other
fonts differ, from about 0.02 em to about 0.4 em.

The
[README](https://thiebes.github.io/curved-text/index.html#vertical-alignment-valign)
describes the four `valign` values.

## Safety

Math runs go to LaTeX as written, so they can run TeX commands, including ones
that read local files. Do not pass untrusted text with usetex on.
