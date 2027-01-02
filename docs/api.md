# API reference

This reference describes the 1.0.0 API. For changes since 0.9.x, see
[Migration from 0.9.x](#migration-from-09x).

`curved_text(ax, x, y, text)` and `CurvedText(x, y, text, ax)` create the
same artist. The function takes the axes first and the class takes it fourth.

## Public API contract

The [compatibility policy](compatibility.md) explains how this contract can
change from 1.0.0 onward.

Both constructors accept the same inputs and defaults. They attach one artist
without changing data limits. The curve follows the axes' current limits, scales,
units and layout; mutation of the original curve arrays is not a supported way
to update the label. The constructor reference below documents accepted values
and exceptions. `get_text()` returns the original string, including delimiters
and escapes, rather than the individual rendered glyphs. `get_position()` returns
the first finite curve point in the caller's coordinate types, and
`get_transform()` reports the axes' data transform. Neither is the position of
a particular glyph. Measure the rendered label with `get_window_extent()`.

| Category | Properties and operations |
| --- | --- |
| Fixed at construction | `text`, font properties (family, name, size, stretch, style, variant, weight and math font family), `parse_math`, `usetex`, `fontfeatures` and `language` (where supported by matplotlib), curve coordinates, `pos`, `anchor`, `offset`, `box`, `crowding`, `valign`, `upright`, `min_radius`, `smooth`. |
| Mutable appearance | `color`, `alpha`, `path_effects`, `visible`, `zorder`, `animated`, `clip_on`, `clip_box`, `clip_path`, `gid`, `url`, `snap`, `rasterized`, `sketch_params`. Set these directly or through `set(**kwargs)` or `update(mapping)`; aliases such as `c` work. `agg_filter` is applied to the whole artist on supporting raster backends. |
| Artist operations | `remove()`, clearing the axes, drawing and blitting, picking (`picker`, `contains`), layout (`in_layout`, `get_window_extent`, `get_tightbbox`), and same-version figure pickling. Ordinary Artist metadata and callbacks work. A label does not provide a legend handle. |
| Accepted without affecting glyph layout or rendering | `ha`/`horizontalalignment`, `va`/`verticalalignment`, `ma`/`multialignment`, `rotation_mode`, `wrap`, `bbox`, `backgroundcolor`, `linespacing`, `antialiased` (where available), and `transform_rotates_text` at construction. The constructor also ignores `transform`; the curve is always in data coordinates. Inherited getters for these no-op properties describe the container, not the glyphs. |
| Unsupported | Constructor `rotation` and `position`; post-construction setters for fixed Text properties, `position`, `x`, `y`, `transform`, `rotation` and `transform_rotates_text`; `update_from()`; manually moving the label between axes or figures. |

The casing's color, alpha and width are fixed by `box`. Color, alpha, and path
effects on the label affect its glyphs only; clipping, URL, snapping and sketch
parameters are shared with the casing. Font getters return independent font
properties or family lists, so editing the returned object does not mutate the
label. Global matplotlib settings that affect font resolution or TeX still
apply as documented by matplotlib.

For example, to recolor a label and then change its text, reuse the curve
and placement when you construct the replacement.

```python
from matplotlib import pyplot as plt
from curved_text import curved_text

fig, ax = plt.subplots()
x, y = [0, 1, 2], [0, 1, 1.5]
ax.plot(x, y)
label = curved_text(ax, x, y, "estimate", offset=8, box=True)
label.set_color("navy")  # The casing stays white.
label.remove()
label = curved_text(ax, x, y, "revised estimate", offset=8, box=True, color="navy")
```

With matplotlib 3.11 and later, `language` ranges use zero-based, half-open
indices. When `parse_math=True`, the indices count math delimiters but count
an escaped dollar sign (`\$`) in a plain run as a single character. For example,
`language=[("en", 1, 2)]` applies to the `A` in `r"\$A"`. The original string
returned by `get_text()` retains the backslash. When `parse_math=False`, ranges
instead index the original string, so the `A` is at index 2.

### Migration from 0.9.x

In 0.9.3, `get_text()` on a new label returned a single space. In 1.0.0 it
returns the original string, including math delimiters and escapes.
The constructor now rejects `position` with `ValueError`. Use `pos` and
`anchor` for placement and supply a finite `offset`.

In 0.9.x, some inherited Text setters changed only the container, leaving the
segments and their metrics unchanged. These setters now raise `ValueError`,
including aliases (`size`, `font`, `family`, etc.). A `set` or `update` call that
contains a fixed property is rejected before applying any other property.
`update_from()` raises `ValueError`. To copy selected properties, use
`label.set(color=other.get_color(), alpha=other.get_alpha())`.
To change the text, font, curve or placement, remove the existing label and
construct a replacement.

## Constructor reference

```{eval-rst}
.. autofunction:: curved_text.curved_text

.. autoclass:: curved_text.CurvedText
   :members:
   :show-inheritance:
   :exclude-members: set
```
