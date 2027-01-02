"""Smoke and behaviour tests for curved_text.

The Agg backend is selected in conftest.py before pyplot is imported.
"""
# Developed with AI assistance under maintainer review; see the
# "Development and AI use" section of the README.
import csv
import datetime
import functools
import inspect
import io
import math
import os
import pickle
import re
import subprocess
import uuid
import warnings
from pathlib import Path as FilePath

import matplotlib as mpl
import matplotlib.cbook as cbook
import matplotlib.dates as mdates
import matplotlib.font_manager as font_manager
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import matplotlib.text as mtext
import matplotlib.ticker as mticker
import matplotlib.units as munits
import numpy as np
import pandas as pd
import pytest
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.backends.backend_pdf import FigureCanvasPdf, PdfFile, RendererPdf
from matplotlib.backends.backend_ps import RendererPS
from matplotlib.backends.backend_svg import RendererSVG
from matplotlib.path import Path
from matplotlib.testing import jpl_units
from matplotlib.texmanager import TexManager
from matplotlib.transforms import Affine2D, Bbox

from curved_text import CurvedText, _core, curved_text
from curved_text._core import (
    _font_lines, _layout_units, _MathRun, _PlainGlyph, _px_per_unit, _split_runs,
    _tex_source, _tex_to_path, _text_to_path, _valign_datum)

needs_latex = pytest.mark.latex

needs_shaping = pytest.mark.skipif(
    not _core._LAYOUT_TAKES_FEATURES, reason="needs matplotlib 3.11")

# TeX's ten special characters, plus the three that the default OT1 encoding
# typesets as other glyphs ("<" as an inverted "!"). Listed here, not read from
# the escape table, so a special character missing from the table makes the
# literal test fail. Unescaped, the three OT1 characters still draw, but as the
# wrong glyphs, so the literal test cannot catch a missing entry for them; the
# relation-sign and bar tests do.
_TEX_MARKUP = r"#$%&~_^\{}<>|"


def _strongly_red(image):
    """How many pixels of an RGBA ``image`` are strongly red."""
    red, green, blue = image[..., :3].astype(int).transpose(2, 0, 1)
    return int(((red > 200) & (green < 80) & (blue < 80)).sum())


def _strongly_blue(image):
    """How many pixels of an RGBA ``image`` are strongly blue."""
    red, green, blue = image[..., :3].astype(int).transpose(2, 0, 1)
    return int(((blue > 200) & (red < 80) & (green < 80)).sum())


def _red_pixels(fig):
    """Draw the figure and count its strongly red pixels."""
    _draw(fig)
    return _strongly_red(np.asarray(fig.canvas.buffer_rgba()))


def _draw(fig):
    """Force a draw so CurvedText positions its glyphs."""
    fig.canvas.draw()


def _math_runs(ct):
    return [t for t in ct._segments if isinstance(t, _MathRun)]


def _place_of(ct, seg):
    """The place the label gave ``seg`` at its last placement: a draw, or a
    measurement, which replaces it. Read it right after a draw."""
    return ct._placement.segments[ct._segments.index(seg)]


def _path(ct, seg, renderer):
    """``seg``'s outline mapped onto the curve at its last placement, in
    display pixels; None for a blank segment."""
    return seg._placed_path(renderer, _place_of(ct, seg))


def _anchor_px(ct, seg):
    """The point on the (offset) curve a segment is centered on -- its baseline
    datum at mid-advance -- in display pixels. This is the placement analog of the
    superseded per-character ``Text.get_position`` and is valid after a draw."""
    place = _place_of(ct, seg)
    x, y, _ = place.frame.points_and_angles(place.s_left + place.width_px / 2.0)
    return np.array([float(x), float(y)])


def _anchor_xy(ct):
    """Per-segment curve anchors in data coordinates."""
    inv = ct.axes.transData.inverted()
    return np.array([inv.transform(_anchor_px(ct, s)) for s in ct._segments])


def _rotation_deg(ct, seg):
    """The rigid rotation a plain glyph takes: the chord across its advance."""
    place = _place_of(ct, seg)
    return float(np.degrees(place.frame.chord_angles(place.s_left,
                                                     place.width_px)))


def test_places_one_artist_per_character():
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 50)
    ct = curved_text(ax, x, np.sin(x), "abc", pos=0.5, anchor="center")
    assert len(ct._segments) == 3
    _draw(fig)
    assert all(t.get_visible() for t in ct._segments)
    plt.close(fig)


@pytest.mark.parametrize("ws", [" ", "\t", "\n"])
def test_whitespace_glyph_draws_nothing(ws):
    # A whitespace glyph advances the cursor but contributes no outline; without
    # the guard a tab or newline would render a visible ".notdef" box.
    verts, _ = _PlainGlyph(ws, ws, 0)._outline_units()
    assert len(verts) == 0
    assert len(_PlainGlyph("x", "x", 0)._outline_units()[0]) > 0


def test_plain_glyphs_share_one_baseline_on_a_slope():
    # The headline invariant: on a straight slanted guide every plain glyph rides
    # one baseline, so the cap tops are collinear -- there is no per-glyph
    # perpendicular "step". Alternating the two worst-case shapes (F and T differ
    # most in where their ink sits) the spread of the cap-top perpendicular
    # position across the whole label is sub-pixel. The superseded per-character
    # ``Text`` placement scattered these tops by ~4 px.
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.set_xlim(0.1, 0.9)
    ax.set_ylim(0.1, 0.9)
    ax.set_aspect("equal")
    ax.axis("off")
    curved_text(ax, [0.1, 0.9], [0.1, 0.9], "FTFTFT", fontsize=44, color="black")
    fig.canvas.draw()
    buf = np.asarray(fig.canvas.buffer_rgba())[:, :, :3].mean(axis=2)
    H, _ = buf.shape
    ys, xs = np.where(buf < 100)
    px = xs.astype(float)
    py = (H - ys).astype(float)
    th = np.radians(45.0)
    d = np.array([np.cos(th), np.sin(th)])
    n = np.array([-np.sin(th), np.cos(th)])
    along = px * d[0] + py * d[1]
    perp = px * n[0] + py * n[1]
    # The cap-top perpendicular position per bin along the label; constant if the
    # baselines are collinear. Drop the partial leading/trailing bins.
    bins = np.linspace(along.min(), along.max(), 14)
    tops = []
    for i in range(13):
        m = (along >= bins[i]) & (along < bins[i + 1])
        if m.sum() > 40:
            tops.append(float(np.percentile(perp[m], 98)))
    tops = tops[1:-1]
    assert max(tops) - min(tops) < 1.5
    plt.close(fig)


def test_anchor_shifts_label_along_curve():
    # A straight horizontal curve so arc length maps to x directly.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 1)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 0.5)
    start = curved_text(ax, x, y, "word", pos=0.5, anchor="start")
    end = curved_text(ax, x, y, "word", pos=0.5, anchor="end")
    _draw(fig)
    # "start" puts the text to the right of "end" at the same pos.
    sx = _anchor_xy(start)[:, 0].mean()
    ex = _anchor_xy(end)[:, 0].mean()
    assert sx > ex
    plt.close(fig)


def test_offset_moves_perpendicular():
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    flat = curved_text(ax, x, y, "word", pos=0.5, anchor="center", offset=0.0)
    lifted = curved_text(ax, x, y, "word", pos=0.5, anchor="center", offset=10.0)
    _draw(fig)
    fy = _anchor_xy(flat)[:, 1].mean()
    ly = _anchor_xy(lifted)[:, 1].mean()
    # Positive offset is above a left-to-right curve.
    assert ly > fy
    plt.close(fig)


def test_offset_is_dpi_invariant_in_points():
    # The offset is specified in typographic points, so the same point value must
    # produce the same data-space displacement regardless of figure DPI.
    def displacement(dpi):
        fig, ax = plt.subplots(dpi=dpi)
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)
        x = np.linspace(0, 10, 100)
        y = np.full_like(x, 5.0)
        flat = curved_text(ax, x, y, "word", pos=0.5, anchor="center", offset=0.0)
        lifted = curved_text(ax, x, y, "word", pos=0.5, anchor="center",
                             offset=10.0)
        _draw(fig)
        fy = _anchor_xy(flat)[:, 1].mean()
        ly = _anchor_xy(lifted)[:, 1].mean()
        plt.close(fig)
        return ly - fy

    assert displacement(72) == pytest.approx(displacement(144), rel=0.02)


def _fit_circle(xy):
    """Least-squares circle through points; returns (center, radius, rms)."""
    x, y = xy[:, 0], xy[:, 1]
    A = np.column_stack([x, y, np.ones_like(x)])
    cx2, cy2, c = np.linalg.lstsq(A, x**2 + y**2, rcond=None)[0]
    cx, cy = cx2 / 2.0, cy2 / 2.0
    r = np.sqrt(c + cx**2 + cy**2)
    rms = np.sqrt(np.mean((np.hypot(x - cx, y - cy) - r) ** 2))
    return (cx, cy), r, rms


def _clearance_px(ax, ct, gx, gy):
    """Perpendicular distance, in display pixels, from each glyph center to the
    guide polyline."""
    pts = ax.transData.transform(np.column_stack([gx, gy]))
    seg = pts[1:] - pts[:-1]
    seg2 = np.einsum("ij,ij->i", seg, seg)
    out = []
    for s in ct._segments:
        p = _anchor_px(ct, s)
        t = np.clip(np.einsum("ij,ij->i", p - pts[:-1], seg) / seg2, 0.0, 1.0)
        proj = pts[:-1] + t[:, None] * seg
        out.append(np.hypot(*(p - proj).T).min())
    return np.asarray(out)


def test_offset_is_parallel_curve_on_circle():
    # A perpendicular offset of a circular guide must be a concentric arc:
    # the fitted radius shifts by the offset while the center stays put. The
    # superseded single-chord offset translated the label instead, leaving the
    # radius at 1.0 and moving the center.
    t = np.linspace(np.pi, 0, 400)
    gx, gy = np.cos(t), np.sin(t)
    fig, ax = plt.subplots(dpi=150)
    ax.set_aspect("equal")
    ax.set_xlim(-1.7, 1.7)
    ax.set_ylim(-0.4, 1.9)
    ax.plot(gx, gy)
    _draw(fig)

    radii = {}
    gaps = {}
    for off in (0.0, 40.0, -40.0):
        ct = curved_text(ax, gx, gy, "ABCDEFGHIJKLMNOP", offset=off, fontsize=14)
        _draw(fig)
        centers = _anchor_xy(ct)
        center, radii[off], rms = _fit_circle(centers)
        # Glyph centers lie on a circle (concentric, not translated)...
        assert rms < 0.01
        # ...sharing the guide's center.
        assert center == pytest.approx((0.0, 0.0), abs=0.02)
        gaps[off] = np.hypot(*np.diff(centers, axis=0).T).mean()
    # Outward and inward offsets are symmetric about the unit radius.
    d = radii[40.0] - 1.0
    assert d > 0.05
    assert radii[-40.0] == pytest.approx(1.0 - d, abs=0.01)
    # Laying the label along the offset curve keeps the letter spacing even:
    # the mean center-to-center gap is unchanged by the offset (the label
    # occupies a smaller angular span on the larger arc, not a stretched one).
    assert gaps[40.0] == pytest.approx(gaps[0.0], rel=0.02)
    assert gaps[-40.0] == pytest.approx(gaps[0.0], rel=0.02)
    plt.close(fig)


def test_offset_clearance_is_uniform_on_asymmetric_curve():
    # On a steep, asymmetrically curved guide (a Gaussian flank) the offset must
    # hold a constant perpendicular clearance end to end. The single-chord
    # offset crowded the gentler end and floated the steeper one.
    gx = np.linspace(86, 126, 140)
    gy = 10.0 * np.exp(-0.5 * ((gx - 127) / 20) ** 2)
    fig, ax = plt.subplots(dpi=150)
    ax.set_xlim(0, 255)
    ax.set_ylim(-3.3, 11)
    ax.plot(gx, gy)
    _draw(fig)
    ct = curved_text(ax, gx, gy, "recovered signal", offset=10.0, fontsize=12)
    _draw(fig)
    clear = _clearance_px(ax, ct, gx, gy)
    expected = 10.0 * fig.dpi / 72.0
    assert clear.mean() == pytest.approx(expected, rel=0.02)
    # Uniform to a small fraction of the clearance, not the ~30% the single
    # global offset vector produced here.
    assert (clear.max() - clear.min()) / clear.mean() < 0.03
    plt.close(fig)


def test_offset_anchor_is_measured_on_base_curve():
    # pos/anchor are given against the original curve, so an offset label must
    # sit perpendicularly off the spot pos marks on the bare curve -- not off
    # the spot at the same arc fraction of the longer/shorter offset curve. A
    # parabola sampled asymmetrically makes the two fractions differ.
    x = np.linspace(-1.2, 0.8, 200)
    y = x**2
    fig, ax = plt.subplots(dpi=150)
    ax.set_aspect("equal")
    ax.set_xlim(-1.6, 1.2)
    ax.set_ylim(-0.4, 1.8)
    ax.plot(x, y)
    _draw(fig)
    pos = 0.35
    ct = curved_text(ax, x, y, "o", pos=pos, anchor="center", offset=14.0,
                     fontsize=14)
    _draw(fig)
    center = _anchor_px(ct, ct._segments[0])
    # Foot of the perpendicular from the glyph center onto the base curve, as an
    # arc-length fraction; it must land at pos.
    base = ax.transData.transform(np.column_stack([x, y]))
    seg = base[1:] - base[:-1]
    seg2 = np.einsum("ij,ij->i", seg, seg)
    t = np.clip(np.einsum("ij,ij->i", center - base[:-1], seg) / seg2, 0.0, 1.0)
    feet = base[:-1] + t[:, None] * seg
    j = int(np.argmin(np.hypot(*(center - feet).T)))
    arc = np.insert(np.cumsum(np.hypot(*seg.T)), 0, 0.0)
    foot_arc = arc[j] + t[j] * (arc[j + 1] - arc[j])
    assert foot_arc / arc[-1] == pytest.approx(pos, abs=0.01)
    plt.close(fig)


def test_offset_on_straight_guide_is_rigid_translation():
    # Where the guide is straight the local normal is the chord normal
    # everywhere, so the parallel-curve offset must still shift every glyph by
    # one identical vector -- numerically unchanged from the prior behaviour.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    flat = curved_text(ax, x, y, "word", pos=0.5, anchor="center", offset=0.0)
    lifted = curved_text(ax, x, y, "word", pos=0.5, anchor="center", offset=8.0)
    _draw(fig)
    shifts = _anchor_xy(lifted) - _anchor_xy(flat)
    # Every glyph moves by the same displacement, purely vertical (the curve
    # runs horizontally, so the normal is +y).
    assert shifts[:, 0] == pytest.approx(0.0, abs=1e-9)
    assert shifts[:, 1] == pytest.approx(shifts[0, 1], abs=1e-9)
    assert shifts[0, 1] > 0.0
    plt.close(fig)


def test_math_run_offset_rides_offset_curve():
    # The math run rides the same offset curve as the plain glyphs. Centered at
    # the top of a circular guide, the run's outline centroid sits directly
    # above the guide center; offsetting moves it radially out (or in) by the
    # offset distance, holding its horizontal position. A rigid translation (the
    # superseded behaviour) would shift it by a fixed vector regardless of where
    # on the curve the run sat.
    t = np.linspace(np.pi, 0, 400)
    gx, gy = np.cos(t), np.sin(t)
    fig, ax = plt.subplots(dpi=150)
    ax.set_aspect("equal")
    ax.set_xlim(-1.7, 1.7)
    ax.set_ylim(-0.4, 1.9)
    ax.plot(gx, gy)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    center_px = ax.transData.transform((0.0, 0.0))

    def centroid(off):
        ct = curved_text(ax, gx, gy, "$x^2+y^2$", offset=off, fontsize=18)
        _draw(fig)
        return _path(ct, _math_runs(ct)[0], renderer).vertices.mean(axis=0)

    c0, cup, cdn = centroid(0.0), centroid(40.0), centroid(-40.0)
    expected = 40.0 * fig.dpi / 72.0
    # Radial distance from the guide center grows by the offset outward and
    # shrinks by it inward (concentric, not a fixed translation).
    r0 = np.hypot(*(c0 - center_px))
    assert np.hypot(*(cup - center_px)) - r0 == pytest.approx(expected, rel=0.05)
    assert np.hypot(*(cdn - center_px)) - r0 == pytest.approx(-expected, rel=0.05)
    # At the top of the circle the move is vertical: horizontal drift stays small.
    assert abs(cup[0] - c0[0]) < 0.05 * expected
    plt.close(fig)


def test_overrun_is_not_clipped():
    # Anchor the start of a long label past the right end of a short curve; the
    # overrunning glyphs should ride the tangent extension, all still visible.
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 20)
    ct = curved_text(ax, x, np.zeros_like(x), "a long label", pos=1.0,
                     anchor="start")
    _draw(fig)
    assert all(t.get_visible() for t in ct._segments)
    plt.close(fig)


def test_left_overrun_is_not_clipped():
    # The symmetric case: anchor the end of a long label before the left end of a
    # short curve so the label rides the left tangent extension.
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 20)
    ct = curved_text(ax, x, np.zeros_like(x), "a long label", pos=0.0,
                     anchor="end")
    _draw(fig)
    assert all(t.get_visible() for t in ct._segments)
    plt.close(fig)


def test_glyph_rotation_smooths_across_vertices():
    # A coarse polyline with one sharp vertex: flat, then rising. A glyph whose
    # advance straddles the vertex must take the angle of the chord across its
    # own advance -- strictly between the two segment tangents -- rather than
    # snapping to whichever segment its midpoint falls in.
    fig, ax = plt.subplots(figsize=(8, 6), dpi=100)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.array([0.0, 5.0, 10.0])
    y = np.array([0.0, 0.0, 5.0])
    # Wide glyphs centered near the vertex so one of them straddles it.
    ct = curved_text(ax, x, y, "mmmm", pos=0.5, anchor="center", fontsize=24)
    _draw(fig)
    pts = ax.transData.transform(np.column_stack([x, y]))
    rising = np.degrees(np.arctan2(pts[2, 1] - pts[1, 1], pts[2, 0] - pts[1, 0]))
    rots = [_rotation_deg(ct, t) for t in ct._segments]
    # The flat segment's tangent is 0; every rotation stays within the two
    # segment tangents, and the straddling glyph lands strictly between them.
    assert all(-0.1 <= r <= rising + 0.1 for r in rots)
    assert any(1.0 < r < rising - 1.0 for r in rots)
    plt.close(fig)


def test_degenerate_curve_does_not_raise():
    # A curve whose points are all identical has zero arc length; drawing must
    # short-circuit cleanly rather than raising.
    fig, ax = plt.subplots()
    x = np.full(10, 3.0)
    y = np.full(10, 3.0)
    ct = curved_text(ax, x, y, "abc", pos=0.5, anchor="center")
    _draw(fig)
    assert len(ct._segments) == 3
    plt.close(fig)


def test_wrapper_matches_class():
    # curved_text is a thin wrapper; for the same inputs the two forms must place
    # glyphs identically despite the different argument order.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 1)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 0.5)
    via_fn = curved_text(ax, x, y, "word", pos=0.5, anchor="center")
    via_cls = CurvedText(x, y, "word", ax, pos=0.5, anchor="center")
    _draw(fig)
    for a, b in zip(_anchor_xy(via_fn), _anchor_xy(via_cls)):
        assert a == pytest.approx(b)
    plt.close(fig)


def _line_over_label(line_zorder, label_zorder=None):
    """The strongly red pixels left when a wide white line, at ``line_zorder``,
    runs through a red label with a red casing, at its default zorder or at
    ``label_zorder`` set after it is made."""
    fig, ax = plt.subplots(figsize=(4, 3))
    ax.set_axis_off()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    ax.plot(x, y, color="white", linewidth=60, zorder=line_zorder)
    ct = curved_text(ax, x, y, "label", fontsize=30, color="red", box="red")
    if label_zorder is not None:
        ct.set_zorder(label_zorder)
    count = _red_pixels(fig)
    plt.close(fig)
    return count


def test_the_label_draws_its_casing_and_glyphs_at_one_zorder():
    # The label draws as one artist, casing then glyphs, at its own zorder, so
    # a line above it covers both and a line below it covers neither.
    fig, ax = plt.subplots()
    default = curved_text(ax, [0, 1], [0, 1], "a").get_zorder()
    plt.close(fig)
    # The line is wide enough to cover the label wherever it is above it, so a
    # count of red pixels left over is the label's own, in the hundreds.
    assert _line_over_label(default - 1) > 1000
    assert _line_over_label(default + 0.25) == 0
    assert _line_over_label(default + 0.75) == 0


def test_set_zorder_sets_the_zorder_of_the_whole_label():
    assert _line_over_label(4, label_zorder=5) > 1000
    assert _line_over_label(6, label_zorder=5) == 0


def test_the_axes_holds_only_the_label_not_its_parts():
    # The glyphs and the casing belong to the label, so the axes lists one
    # text, which is the label, and no artist or line for a part.
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 10)
    ct = curved_text(ax, x, np.zeros_like(x), r"ab $x$", box=True)
    assert list(ax.texts) == [ct]
    assert ax.get_children().count(ct) == 1
    assert not ax.get_lines()
    assert not any(part in ax.get_children() for part in ct._parts())
    plt.close(fig)


def test_remove_drops_the_label():
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 10)
    ct = curved_text(ax, x, np.zeros_like(x), "ab", pos=0.5, anchor="center")
    ct.remove()
    assert ct not in ax.get_children()
    assert not ax.texts
    plt.close(fig)


def test_redraw_is_idempotent():
    # Layout is recomputed every draw; two draws of an unchanged figure must yield
    # the same glyph positions.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    ct = curved_text(ax, x, np.sin(x) + 5.0, "stable", pos=0.5, anchor="center",
                     offset=8.0)
    _draw(fig)
    first = _anchor_xy(ct)
    _draw(fig)
    second = _anchor_xy(ct)
    for a, b in zip(first, second):
        assert a == pytest.approx(b)
    plt.close(fig)


def test_validates_inputs():
    fig, ax = plt.subplots()
    with pytest.raises(ValueError):
        CurvedText([0.0], [0.0], "x", ax)            # too few points
    with pytest.raises(ValueError):
        CurvedText([0, 1], [0, 1], "x", ax, anchor="middle")  # bad anchor
    with pytest.raises(ValueError, match="pos"):
        CurvedText([0, 1], [0, 1], "x", ax, pos=np.nan)  # pos not finite
    with pytest.raises(ValueError, match="pos"):
        CurvedText([0, 1], [0, 1], "x", ax, pos=np.inf)
    with pytest.raises(ValueError):
        CurvedText([0, 1, 2], [0, 1], "x", ax)       # unequal lengths
    with pytest.raises(ValueError):
        CurvedText(np.zeros((2, 3)), np.zeros((2, 3)), "x", ax)  # 2-D
    plt.close(fig)


@pytest.mark.parametrize("text", [
    pytest.param(5, id="int"),
    pytest.param(None, id="None"),
    pytest.param(["a"], id="list"),
    pytest.param(b"a", id="bytes"),
])
def test_non_string_text_raises_and_leaves_the_axes_empty(text):
    # The string is checked before the label is added, so a non-string raises
    # TypeError and leaves ax.texts empty. None, a list, and bytes fail the
    # same way an int does.
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 200)
    y = np.sin(x)
    with pytest.raises(TypeError) as caught:
        curved_text(ax, x, y, text)
    assert str(caught.value) == f"text must be a str, got {type(text).__name__!r}"
    assert not ax.texts
    _draw(fig)
    plt.close(fig)


@pytest.mark.parametrize("x, y", [
    pytest.param([0.0, np.nan, 1.0], [0.0, 0.0, 0.0], id="NaN between"),
    pytest.param([0.0, 1.0], [0.0, np.inf], id="infinite"),
    pytest.param([0.0, np.nan, 1.0, np.nan, 2.0], [0.0] * 5, id="isolated"),
    pytest.param(np.ma.masked_array([0.0, 1.0, 2.0, 3.0], mask=[0, 1, 0, 1]),
                 [0.0, 1.0, 2.0, 3.0], id="masked"),
])
def test_rejects_curve_without_two_consecutive_finite_points(x, y):
    # A gap is allowed, as in plot, but a line draws nothing at an isolated
    # point, so the curve needs one stretch of two consecutive finite points.
    fig, ax = plt.subplots()
    with pytest.raises(ValueError, match="consecutive finite"):
        CurvedText(x, y, "x", ax)
    plt.close(fig)


def test_split_runs_mixed_string():
    assert _split_runs(r"flux $\propto D$ end") == [
        (False, "flux "), (True, r"$\propto D$"), (False, " end")]


def test_split_runs_odd_dollar_count_is_literal():
    # matplotlib renders strings with an odd number of unescaped dollar signs
    # as literal text; the tokenizer must not split them.
    assert _split_runs("cost $5") == [(False, "cost $5")]


def test_split_runs_unescapes_dollar_in_plain_text():
    # matplotlib renders \$ in non-math text as a dollar sign.
    assert _split_runs(r"cost \$5") == [(False, "cost $5")]
    assert _split_runs(r"$a$ \$ $b$") == [
        (True, "$a$"), (False, " $ "), (True, "$b$")]


def test_split_runs_adjacent_and_math_only():
    # No empty plain run between adjacent math runs, and a math-only string
    # yields exactly one run.
    assert _split_runs("$a$$b$") == [(True, "$a$"), (True, "$b$")]
    assert _split_runs("$a$") == [(True, "$a$")]


def test_math_run_becomes_single_segment():
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 50)
    ct = curved_text(ax, x, np.sin(x), r"ab $x^2$ c")
    # "ab " and " c" stay per-character; the run is one segment.
    assert len(ct._segments) == 6
    runs = _math_runs(ct)
    assert len(runs) == 1
    assert runs[0].get_text() == r"$x^2$"
    _draw(fig)
    assert all(t.get_visible() for t in ct._segments)
    plt.close(fig)


def test_parse_math_false_disables_math_runs():
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 50)
    ct = curved_text(ax, x, np.sin(x), "$x$", parse_math=False)
    assert len(ct._segments) == 3
    assert not _math_runs(ct)
    plt.close(fig)


@pytest.mark.parametrize("dpi", [72, 100, 200])
def test_px_per_unit_is_the_em_in_pixels_over_a_hundred(dpi):
    # Layout units are 1/100 em, and the em of text ``size`` points high is
    # ``size * dpi / 72`` pixels. The expected value is written out from those
    # definitions, so it pins the helper that placement, kerning, size, and the
    # casing all share.
    fig = plt.figure(dpi=dpi)
    renderer = fig.canvas.get_renderer()
    for size in (6.0, 12.0, 30.5):
        assert _px_per_unit(renderer, size) == pytest.approx(
            size * dpi / 72.0 / 100.0)
    plt.close(fig)


def test_math_run_straight_line_reduces_to_affine():
    # On a straight horizontal curve every tangent angle is zero, so the bend
    # map must collapse to a plain affine: the layout scaled by the per-unit
    # pixel size, its left edge at the cursor, and its centre datum on the
    # curve. Reconstructing that affine from the run's own layout and matching
    # it vertex for vertex pins the unit scale, the datum, and the left anchor.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    s = r"$\propto\sqrt{D_{\mathrm{eff}}}$"
    ct = curved_text(ax, x, y, s, pos=0.5, anchor="center", fontsize=14)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    run, = ct._segments
    verts, _ = run._outline_units()
    lines = _font_lines(run.get_fontproperties(), usetex=False)
    datum = _valign_datum(ct._valign, lines)
    per_unit = renderer.points_to_pixels(14.0) / 100.0
    # A horizontal curve maps data x to pixels linearly, so arc length s lands
    # at first_px + s; the run's left edge is at arc length ``s_left``.
    first_px = ax.transData.transform((0.0, 5.0))[0]
    cy = ax.transData.transform((5.0, 5.0))[1]
    expected = np.column_stack([
        first_px + _place_of(ct, run).s_left + verts[:, 0] * per_unit,
        cy + (verts[:, 1] - datum) * per_unit])
    # A millionth of a pixel: both sides are the same arithmetic in float64.
    assert np.allclose(_path(ct, run, renderer).vertices, expected, atol=1e-6)
    plt.close(fig)


@pytest.mark.parametrize("usetex", [False, pytest.param(True, marks=needs_latex)])
def test_math_run_aligns_to_plain_baseline(usetex):
    # Plain glyphs and math runs share one baseline by construction (the v=0
    # datum), so a math "x" and a plain "x" placed identically land on the same
    # baseline. On a straight line their ink bottoms (the baseline, neither glyph
    # has a descender) coincide tightly -- the alignment is structural, not the
    # tuned 2px tolerance the superseded x-height datum needed. It holds for
    # LaTeX layout under usetex as it does for mathtext.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    math_x = curved_text(ax, x, y, "$x$", pos=0.5, anchor="center", fontsize=16,
                         usetex=usetex)
    plain_x = curved_text(ax, x, y, "x", pos=0.5, anchor="center", fontsize=16,
                          usetex=usetex)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    mb = _path(math_x, math_x._segments[0], renderer).get_extents()
    pb = _path(plain_x, plain_x._segments[0], renderer).get_extents()
    # Baselines (ink bottoms) coincide.
    assert mb.y0 == pytest.approx(pb.y0, abs=1.0)
    plt.close(fig)


def test_superscript_does_not_drop_math_body():
    # A raised exponent must not drag the body down (the bug that put the math
    # run below neighbouring plain text). The body shares its baseline with the
    # exponent-free run; only the top extends to carry the exponent.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    plain = curved_text(ax, x, y, "$x$", pos=0.5, fontsize=20)
    raised = curved_text(ax, x, y, "$x^2$", pos=0.5, fontsize=20)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    body = _path(plain, plain._segments[0], renderer).get_extents()
    with_exp = _path(raised, raised._segments[0], renderer).get_extents()
    assert with_exp.y0 == pytest.approx(body.y0, abs=1.5)
    assert with_exp.y1 > body.y1 + 2.0
    plt.close(fig)


def test_math_run_follows_tight_arc():
    # A wide expression on a tight half circle: every bent vertex must stay
    # within half the label height of the circle. The in-test sagitta check
    # proves the bound is discriminating: a rigid chord placement would sag
    # past it, so this can only pass if the outlines actually bend.
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.set_xlim(-1.5, 1.5)
    ax.set_ylim(-1.5, 1.5)
    ax.set_aspect("equal")
    theta = np.linspace(np.pi, 0, 300)
    ct = curved_text(ax, np.cos(theta), np.sin(theta),
                     r"$\sqrt{abcde}\,/\,\sqrt{vwxyz}$",
                     pos=0.5, anchor="center", fontsize=20)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    run, = ct._segments
    bent = _path(ct, run, renderer)
    center = ax.transData.transform((0.0, 0.0))
    radius = ax.transData.transform((1.0, 0.0))[0] - center[0]
    width, _ = run._size_px(renderer)
    # Derive the bound from the run's actual outline reach above and below the
    # baseline datum it rides on, mapped to pixels exactly as the bend map does.
    # Tying the bound to the same geometry the placement uses keeps it robust to
    # matplotlib mathtext metric changes; half the window-extent height is a
    # different reference frame (the box midpoint, not the baseline) and only
    # happened to sit just above the true reach.
    verts, _ = run._outline_units()
    lines = _font_lines(run.get_fontproperties(), usetex=False)
    datum = _valign_datum(ct._valign, lines)
    px_per_unit = _px_per_unit(renderer, run.get_fontsize())
    reach = np.abs(verts[:, 1] - datum).max() * px_per_unit
    bound = reach + 2.0
    half_span = width / 2.0 / radius  # half the label arc, radians
    sagitta = radius * (1.0 - np.cos(half_span))
    assert sagitta > bound + 4.0, "test geometry too gentle to discriminate"
    radii = np.hypot(*(bent.vertices - center).T)
    assert np.all(np.abs(radii - radius) <= bound)
    plt.close(fig)


def test_math_run_offset_moves_perpendicular_in_points():
    # The offset is in typographic points along the chord normal, identical to
    # the plain-character behaviour.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    flat = curved_text(ax, x, y, "$x^2$", pos=0.5, anchor="center", offset=0.0)
    lifted = curved_text(ax, x, y, "$x^2$", pos=0.5, anchor="center",
                         offset=10.0)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    fy = _path(flat, flat._segments[0], renderer).get_extents()
    ly = _path(lifted, lifted._segments[0], renderer).get_extents()
    expected = 10.0 * fig.dpi / 72.0
    assert ly.y0 - fy.y0 == pytest.approx(expected, abs=0.05)
    assert ly.x0 == pytest.approx(fy.x0, abs=0.05)
    plt.close(fig)


def test_math_run_geometry_is_dpi_invariant():
    # Layout happens in display space, so the data-space footprint of the bent
    # expression must not depend on figure DPI.
    def data_bbox(dpi):
        fig, ax = plt.subplots(dpi=dpi)
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)
        x = np.linspace(0, 10, 100)
        ct = curved_text(ax, x, np.sin(x) + 5.0, r"$\sqrt{x^2}$", pos=0.5,
                         anchor="center")
        _draw(fig)
        bent = _path(ct, ct._segments[0], fig.canvas.get_renderer())
        data = ax.transData.inverted().transform(bent.vertices)
        box = (data[:, 0].min(), data[:, 0].max(),
               data[:, 1].min(), data[:, 1].max())
        plt.close(fig)
        return box

    for a, b in zip(data_bbox(72), data_bbox(144)):
        assert a == pytest.approx(b, rel=0.02)


def test_math_run_orders_with_plain_characters():
    # On a straight left-to-right curve the run occupies exactly the gap
    # between its plain neighbours.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    ct = curved_text(ax, x, y, r"ab$x^2$cd", pos=0.5, anchor="center")
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    bent = _path(ct, ct._segments[2], renderer).get_extents()
    b_x = _anchor_px(ct, ct._segments[1])[0]
    c_x = _anchor_px(ct, ct._segments[3])[0]
    assert b_x < (bent.x0 + bent.x1) / 2.0 < c_x
    plt.close(fig)


def test_math_run_fontsize_scales_path():
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    small = curved_text(ax, x, y, "$x^2$", pos=0.5, fontsize=12)
    large = curved_text(ax, x, y, "$x^2$", pos=0.5, fontsize=24)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    hs = _path(small, small._segments[0], renderer).get_extents().height
    hl = _path(large, large._segments[0], renderer).get_extents().height
    assert hl / hs == pytest.approx(2.0, rel=0.1)
    plt.close(fig)


def test_math_run_overrun_rides_tangent_extension():
    # A math label anchored past the right end of a short straight curve rides
    # the tangent extension at the curve's height, like plain characters do. Under
    # the default centre alignment the run straddles the extension, so its vertical
    # centre sits at the curve's height.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 1, 20)
    y = np.full_like(x, 5.0)
    ct = curved_text(ax, x, y, r"$\propto D^2$", pos=1.0, anchor="start")
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    run, = ct._segments
    bent = _path(ct, run, renderer).get_extents()
    end_x, end_y = ax.transData.transform((1.0, 5.0))
    assert bent.x0 >= end_x - 1.0
    assert (bent.y0 + bent.y1) / 2.0 == pytest.approx(end_y, abs=3.0)
    plt.close(fig)


def test_math_run_redraw_is_idempotent():
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    ct = curved_text(ax, x, np.sin(x) + 5.0, r"a $\frac{x}{y}$ b", pos=0.5,
                     offset=6.0)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    first = _path(ct, _math_runs(ct)[0], renderer).vertices.copy()
    _draw(fig)
    second = _path(ct, _math_runs(ct)[0], renderer).vertices
    assert np.allclose(first, second)
    plt.close(fig)


def test_degenerate_curve_with_math_does_not_raise():
    # Zero arc length short-circuits before any frame is handed out; the run
    # must quietly draw nothing rather than raising.
    fig, ax = plt.subplots()
    x = np.full(10, 3.0)
    ct = curved_text(ax, x, x, "$x^2$", pos=0.5, anchor="center")
    _draw(fig)
    assert len(ct._segments) == 1
    plt.close(fig)


def test_math_run_path_effects_clears_line_behind_it():
    # A withStroke halo must reach the mathtext run, not only the per-character
    # glyphs (the run draws its own path and would otherwise skip path effects).
    # Draw a thick black line through a math run with and without the white
    # halo; the halo must whiten pixels along the line where the glyphs sit.

    def dark_pixels_under_label(use_halo):
        fig, ax = plt.subplots()
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)
        x = np.linspace(0, 10, 100)
        y = np.full_like(x, 5.0)
        ax.plot(x, y, color="black", linewidth=10)
        halo = [pe.withStroke(linewidth=10, foreground="white")]
        kw = {"path_effects": halo} if use_halo else {}
        ct = curved_text(ax, x, y, r"$\sqrt{xy}$", pos=0.5, anchor="center",
                         fontsize=22, color="red", **kw)
        fig.canvas.draw()
        bbox = _path(ct, ct._segments[0], fig.canvas.get_renderer()).get_extents()
        buf = np.asarray(fig.canvas.buffer_rgba())[:, :, :3]
        height = buf.shape[0]
        # Buffer rows run top-down; the path extent is bottom-up, so flip y.
        x0, x1 = int(bbox.x0), int(np.ceil(bbox.x1))
        y0, y1 = height - int(np.ceil(bbox.y1)), height - int(bbox.y0)
        region = buf[max(y0, 0):y1, max(x0, 0):x1]
        dark = int(np.all(region < 80, axis=-1).sum())
        plt.close(fig)
        return dark

    assert dark_pixels_under_label(use_halo=True) < \
        dark_pixels_under_label(use_halo=False)


def test_box_creates_and_removes_casing():
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 10)
    plain = curved_text(ax, x, np.zeros_like(x), "ab")
    assert plain._box is None
    boxed = curved_text(ax, x, np.zeros_like(x), "ab", box=True)
    assert boxed._box is not None and boxed._box not in ax.get_lines()
    boxed.remove()
    assert boxed not in ax.get_children()
    plt.close(fig)


def test_box_config_color_and_pad():
    import matplotlib.colors as mcolors

    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 10)
    red = curved_text(ax, x, np.zeros_like(x), "ab", box="red")
    assert mcolors.to_rgba(red._box.get_color()) == mcolors.to_rgba("red")
    tuned = curved_text(ax, x, np.zeros_like(x), "ab",
                        box=dict(color="yellow", pad=1.5))
    assert mcolors.to_rgba(tuned._box.get_color()) == mcolors.to_rgba("yellow")
    assert tuned._box_pad == 1.5
    plt.close(fig)


def test_box_rejects_unknown_keys():
    # An unknown dict key (a typo) must raise rather than silently vanish.
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 10)
    with pytest.raises(ValueError):
        curved_text(ax, x, np.zeros_like(x), "ab", box=dict(colour="red"))
    plt.close(fig)


def test_box_hidden_on_degenerate_redraw():
    # A box that drew once must not stay painted with stale geometry when a
    # later draw hits a degenerate curve (zero arc length in display space).
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 50)
    ct = curved_text(ax, x, np.full_like(x, 5.0), "label", pos=0.5,
                     box="red")
    assert _red_pixels(fig) > 0
    # Collapse the curve to a single point, then redraw. There is no public
    # setter for the curve, so drop its converted copy too.
    ct._cx = np.full_like(ct._cx, 5.0)
    ct._cy = np.full_like(ct._cy, 5.0)
    ct._forget_curve_floats()
    assert _red_pixels(fig) == 0
    plt.close(fig)


def test_box_is_drawn_before_the_glyphs():
    # A blue label on a red casing shows blue where the glyphs are, which it
    # could not if the casing drew over them.
    fig, ax = plt.subplots(figsize=(4, 3))
    ax.set_axis_off()
    x = np.linspace(0, 1, 10)
    curved_text(ax, x, np.full_like(x, 0.5), "label", fontsize=30,
                color="blue", box="red")
    _draw(fig)
    image = np.asarray(fig.canvas.buffer_rgba())
    # Blue ink in the hundreds of pixels, and more red casing than blue ink.
    assert _strongly_blue(image) > 100
    assert _strongly_red(image) > _strongly_blue(image)
    plt.close(fig)


def test_box_covers_line_behind_label():
    # The casing must mask the line the label rides, including behind plain
    # per-character text (where a wide path_effects stroke would fail). Draw a
    # thick black line through the label; with the box almost no dark line
    # pixels survive inside the label's footprint.
    def dark_pixels_under_label(use_box):
        fig, ax = plt.subplots()
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)
        x = np.linspace(0, 10, 100)
        y = np.full_like(x, 5.0)
        ax.plot(x, y, color="black", linewidth=8)
        ct = curved_text(ax, x, y, "coverage", pos=0.5, anchor="center",
                         fontsize=22, color="red", box=use_box)
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        # Footprint of the actually-drawn outlines (the segments render their own
        # paths, and their own window extents are empty).
        verts = np.vstack([p.vertices for p in
                           (_path(ct, s, renderer) for s in ct._segments)
                           if p is not None])
        x0 = int(verts[:, 0].min())
        x1 = int(np.ceil(verts[:, 0].max()))
        y0 = int(verts[:, 1].min())
        y1 = int(np.ceil(verts[:, 1].max()))
        buf = np.asarray(fig.canvas.buffer_rgba())[:, :, :3]
        height = buf.shape[0]
        region = buf[max(height - y1, 0):height - y0, max(x0, 0):x1]
        dark = int(np.all(region < 80, axis=-1).sum())
        plt.close(fig)
        return dark

    assert dark_pixels_under_label(use_box=True) < \
        dark_pixels_under_label(use_box=False) / 4


def test_a_math_run_is_drawn_and_removed_with_its_label():
    fig, ax = plt.subplots(figsize=(4, 3))
    ax.set_axis_off()
    x = np.linspace(0, 1, 10)
    ct = curved_text(ax, x, np.full_like(x, 0.5), r"$\sqrt{x}$", fontsize=40,
                     color="red")
    assert _red_pixels(fig) > 100
    ct.remove()
    assert ct not in ax.get_children()
    assert _red_pixels(fig) == 0
    plt.close(fig)


def test_valign_rejects_unknown_value():
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 10)
    with pytest.raises(ValueError, match="valign must be one of"):
        curved_text(ax, x, np.zeros_like(x), "ab", valign="middle")
    plt.close(fig)


# Ascender over units per em, from the font files matplotlib bundles.
@pytest.mark.parametrize("family, ascender_em", [
    ("DejaVu Sans", 1901 / 2048),
    ("STIXGeneral", 1055 / 1000),
])
def test_valign_shifts_label_perpendicular_uniformly(family, ascender_em):
    # valign picks which line rides the curve. On a straight horizontal guide,
    # "ascender" puts the label below "baseline" (its ascender line is pulled down
    # onto the curve), and the shift is the same constant for every glyph -- the
    # datum is a font metric, not a per-glyph box, so it introduces no step. The
    # shift is the ascender of the font the label names, which differs between
    # the default DejaVu Sans and STIXGeneral.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 5.0)
    kwargs = dict(pos=0.5, fontsize=20, fontfamily=family)
    base = curved_text(ax, x, y, "nnnn", valign="baseline", **kwargs)
    asc = curved_text(ax, x, y, "nnnn", valign="ascender", **kwargs)
    _draw(fig)
    r = fig.canvas.get_renderer()
    shifts = np.array([
        _path(asc, sa, r).vertices.mean(axis=0)[1]
        - _path(base, sb, r).vertices.mean(axis=0)[1]
        for sb, sa in zip(base._segments, asc._segments)])
    assert shifts.std() < 0.5          # identical shift per glyph: no step
    em_px = r.points_to_pixels(20)
    assert shifts.mean() == pytest.approx(-ascender_em * em_px, abs=0.005 * em_px)
    plt.close(fig)


@pytest.mark.parametrize("valign, box, measurements", [
    ("baseline", False, 0),
    ("baseline", True, 1),
    ("center", False, 1),
    ("ascender", True, 1),
])
def test_font_lines_are_measured_only_when_needed(monkeypatch, valign, box,
                                                  measurements):
    # Under usetex, measuring the font lines runs LaTeX. A draw therefore
    # measures them only when a line other than the baseline or the box casing
    # needs them, and then once, however many of the two need them.
    calls = []

    def counting(prop, *, usetex):
        calls.append(usetex)
        return _font_lines(prop, usetex=usetex)

    monkeypatch.setattr(_core, "_font_lines", counting)
    fig, _ = _flat_label("label", valign=valign, box=box)
    assert calls == [False] * measurements  # the label is not usetex
    plt.close(fig)


@pytest.mark.parametrize("family, pair, reference", [
    ("DejaVu Sans", "AV", "AB"),
    ("DejaVu Sans", "To", "Tx"),
    # STIXGeneral keeps its kerning only in the GPOS table, which matplotlib
    # reads from 3.11 on (through HarfBuzz) and ignores before.
    ("STIXGeneral", "AV", "AB"),
])
def test_plain_glyphs_are_kerned_as_matplotlib_lays_out_text(family, pair,
                                                              reference):
    # Each plain glyph's span includes the kern toward the next glyph, so the
    # second glyph of a pair starts where matplotlib's own layout puts it.
    # Comparing against a reference pair cancels the first glyph's own width,
    # which some matplotlib versions round to whole pixels.
    fontsize = 30

    def second_glyph_offsets(text):
        fig, ct = _flat_label(text, fontsize=fontsize, fontfamily=family)
        renderer = fig.canvas.get_renderer()
        first, second = ct._segments
        prop = first.get_fontproperties()
        font = font_manager.get_font(font_manager.findfont(prop))
        font.set_size(_text_to_path.FONT_SCALE, _text_to_path.DPI)
        glyphs = _text_to_path.get_glyphs_with_font(font, text)[0]
        px_per_unit = _px_per_unit(renderer, fontsize)
        plt.close(fig)
        return (_place_of(ct, second).s_left - _place_of(ct, first).s_left,
                glyphs[1][1] * px_per_unit)

    ours, matplotlibs = second_glyph_offsets(pair)
    ours_ref, matplotlibs_ref = second_glyph_offsets(reference)
    if family == "DejaVu Sans":  # kerned by every supported matplotlib
        assert ours - ours_ref < -1.0
    assert ours - ours_ref == pytest.approx(matplotlibs - matplotlibs_ref, abs=0.01)


@needs_shaping
@pytest.mark.parametrize("family, pair, feature", [
    ("DejaVu Sans", "AV", "-kern"),
    ("DejaVu Sans", "Ta", "salt"),
    (["STIXSizeOneSym", "DejaVu Sans"], "AV", "-kern"),
])
def test_plain_pair_kern_follows_fontfeatures(family, pair, feature):
    # In DejaVu Sans the stylistic alternate for "a" has no kern with "T".
    # Draw the ordinary pair first so its cached kern must not be reused.
    def kern(features):
        fig, ct = _flat_label(pair, fontsize=30, fontfamily=family,
                              fontfeatures=features)
        first = ct._kerns_px(fig.canvas.get_renderer())[0]
        plt.close(fig)
        return first

    assert kern(None) < -1.0
    assert kern([feature]) == 0.0


@needs_shaping
@pytest.mark.parametrize("char, kwargs", [
    ("a", {"fontfeatures": ["salt"]}),
    ("б", {"language": "sr"}),
])
def test_plain_outline_follows_fontfeatures_and_language(char, kwargs):
    # DejaVu Sans ships both a stylistic alternate and a Serbian form.
    fig, ct = _flat_label(char, fontfamily="DejaVu Sans", **kwargs)
    glyph, = ct._segments
    verts, codes = _text_to_path.get_text_path(
        glyph.get_fontproperties(), char, features=glyph.get_fontfeatures(),
        language=glyph.get_language())
    actual, actual_codes = glyph._outline_units()
    expected = np.asarray(verts) * _layout_units(_text_to_path)
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(actual_codes, codes)
    glyph.set_fontfeatures(None)
    glyph.set_language(None)
    _draw(fig)
    assert not np.array_equal(glyph._outline_units()[0], actual)
    plt.close(fig)


@needs_shaping
@pytest.mark.parametrize("char, family, kwargs", [
    ("J", "DejaVu Sans", {"fontfeatures": ["salt"]}),
    ("J", ["STIXSizeOneSym", "DejaVu Sans"], {"fontfeatures": ["salt"]}),
    ("г", "DejaVu Serif", {"fontstyle": "italic", "language": "sr"}),
])
def test_plain_advance_follows_fontfeatures_and_language(char, family, kwargs):
    # The alternate J is wider and the Serbian italic letter narrower.
    # Compare the distance between two copies with the whole pair's layout.
    fig, ct = _flat_label(char * 2, fontsize=30, fontfamily=family, **kwargs)
    renderer = fig.canvas.get_renderer()
    first, second = ct._segments
    prop = first.get_fontproperties().copy()
    if isinstance(family, list):
        prop.set_family(family[-1])  # STIXSizeOneSym has no J.
    font = font_manager.get_font(font_manager.findfont(prop))
    font.set_size(_text_to_path.FONT_SCALE, _text_to_path.DPI)
    glyphs = _text_to_path.get_glyphs_with_font(
        font, char * 2, features=ct.get_fontfeatures(), language=ct.get_language())[0]
    distance = _place_of(ct, second).s_left - _place_of(ct, first).s_left
    expected = (glyphs[1][1] - glyphs[0][1]) * _px_per_unit(renderer, 30)
    assert distance == pytest.approx(expected, abs=0.01)
    if char == "J":
        assert (_path(ct, first, renderer).get_extents().x1
                < _path(ct, second, renderer).get_extents().x0)
    plt.close(fig)


@needs_shaping
def test_fallback_search_is_reused_until_a_family_alias_changes(caplog):
    with mpl.rc_context({"font.sans-serif": ["DejaVu Sans"]}):
        fig, ct = _flat_label("AV", fontsize=30,
                              fontfamily=["MissingFace", "sans-serif"])
        renderer = fig.canvas.get_renderer()
        assert ct._kerns_px(renderer)[0] < -1.0
        caplog.clear()
        ct.get_window_extent(renderer)
        assert "MissingFace" not in caplog.text
        mpl.rcParams["font.sans-serif"] = ["DejaVu Sans Mono"]
        assert ct._kerns_px(renderer)[0] == 0.0
        plt.close(fig)


def _text_size(text, *, backend="agg"):
    """Measure an independent matplotlib Text on a fresh renderer."""
    fig = plt.figure(dpi=72 if backend != "agg" else 100)
    artist = mtext.Text(0, 0, text, fontsize=30, fontfamily="sans-serif")
    artist.set_figure(fig)
    if backend == "pdf":
        pdf = PdfFile(io.BytesIO())
        try:
            extent = artist.get_window_extent(RendererPdf(pdf, 72, 100, 100))
        finally:
            pdf.close()
    elif backend == "ps":
        extent = artist.get_window_extent(RendererPS(100, 100, io.StringIO()))
    else:
        extent = artist.get_window_extent(fig.canvas.get_renderer())
    plt.close(fig)
    return extent.width, extent.height


@needs_shaping
def test_plain_metrics_refresh_with_independent_text():
    # Alias switches refresh advances, heights, and placement without overlap
    # or leaving the proxy in _renderer.
    with mpl.rc_context({"figure.dpi": 100,
                         "font.sans-serif": ["DejaVu Sans Mono"],
                         "text.hinting": "auto"}):
        fig, ct = _flat_label("mmm", fontsize=30, fontfamily="sans-serif")
        renderer = fig.canvas.get_renderer()
        mono = _text_size("m")
        assert ct._segments[0]._size_px(renderer) == pytest.approx(mono)

        mpl.rcParams["font.sans-serif"] = ["DejaVu Sans"]
        measured = ct.get_window_extent(renderer)
        _draw(fig)
        sans = _text_size("m")
        assert sans[0] > mono[0]
        assert ct._segments[0]._size_px(renderer) == pytest.approx(sans)
        assert not isinstance(ct._segments[0]._renderer, _core._MetricsRenderer)
        boxes = [_path(ct, seg, renderer).get_extents() for seg in ct._segments]
        assert boxes[0].x1 < boxes[1].x0 and boxes[1].x1 < boxes[2].x0
        ref_fig, ref_ct = _flat_label("mmm", fontsize=30,
                                      fontfamily="sans-serif")
        np.testing.assert_allclose(
            measured.extents,
            ref_ct.get_window_extent(ref_fig.canvas.get_renderer()).extents)
        plt.close(ref_fig)

        # Hinting changes invalidate cached placement and glyph metrics too.
        mpl.rcParams["text.hinting"] = "none"
        ct.get_window_extent(renderer)
        unhinted = _text_size("m")
        assert unhinted[0] != sans[0]
        assert ct._segments[0]._size_px(renderer) == pytest.approx(unhinted)
        assert _place_of(ct, ct._segments[0]).width_px == pytest.approx(
            unhinted[0])
        plt.close(fig)

    # Tall glyphs keep height in sync with independent Text after alias switch.
    with mpl.rc_context({"figure.dpi": 100, "font.sans-serif": ["DejaVu Sans"]}):
        fig, ct = _flat_label("Åm", fontsize=30, fontfamily="sans-serif",
                              box=True)
        renderer = fig.canvas.get_renderer()
        mpl.rcParams["font.sans-serif"] = ["STIXGeneral"]
        _draw(fig)
        for ch, seg in zip("Åm", ct._segments):
            assert seg._size_px(renderer) == pytest.approx(_text_size(ch))
        plt.close(fig)

    # PDF and PS AFM backends keep AFM line metrics and AFM alias fallback.
    with mpl.rc_context({"pdf.use14corefonts": True, "ps.useafm": True,
                         "font.sans-serif": ["DejaVu Sans", "Helvetica"]}):
        fig, ct = _flat_label("m", fontsize=30, fontfamily="sans-serif")
        seg = ct._segments[0]
        assert seg._size_px(RendererPS(100, 100, io.StringIO())) == pytest.approx(
            _text_size("m", backend="ps"))
        pdf = PdfFile(io.BytesIO())
        try:
            r_pdf = RendererPdf(pdf, 72, 100, 100)
            helv = _text_size("m", backend="pdf")
            assert seg._size_px(r_pdf) == pytest.approx(helv)
            ct.get_window_extent(r_pdf)
            mpl.rcParams["font.sans-serif"] = ["DejaVu Sans", "Courier"]
            cour = _text_size("m", backend="pdf")
            assert cour[0] < helv[0]
            assert seg._size_px(r_pdf) == pytest.approx(cour)
            ct.get_window_extent(r_pdf)
            assert _place_of(ct, seg).width_px == pytest.approx(cour[0])
        finally:
            pdf.close()
        plt.close(fig)


@pytest.fixture
def decomposing_family(monkeypatch, tmp_path):
    """A first face that builds accented letters from several glyphs."""
    from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
    from fontTools.ttLib import TTFont

    path = tmp_path / "decomposing.ttf"
    source = FilePath(mpl.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
    with TTFont(source) as font:
        for table in font["cmap"].tables:
            for char in "ΎÀŴ":
                table.cmap.pop(ord(char), None)
        for tag in ("GSUB", "GPOS", "kern"):
            if tag in font:
                del font[tag]
        for name in font["name"].names:
            if name.nameID == 6:  # Glyph identities include the PostScript name.
                name.string = "DecomposingSans".encode(name.getEncoding())
        # Only TV kerns. In the pair AV the A is replaced by a T.
        addOpenTypeFeaturesFromString(font, """
            feature calt { sub A' V by T; } calt;
            feature kern { pos T V -200; } kern;
        """)
        font.save(path)

    manager = font_manager.fontManager
    entry = font_manager.FontEntry(fname=str(path), name="Decomposing Sans",
                                   size="scalable")
    # Include the temporary font even in a run restricted to bundled fonts.
    monkeypatch.delenv("MPL_IGNORE_SYSTEM_FONTS", raising=False)
    monkeypatch.setattr(manager, "ttflist", [*manager.ttflist, entry])
    yield [entry.name, "DejaVu Sans"]
    manager._findfont_cached.cache_clear()
    font_manager._get_font.cache_clear()  # Release the temporary file on Windows.
    _core._fallback_paths.cache_clear()


@needs_shaping
def test_decomposed_advance_preserves_renderer_rounding(decomposing_family):
    # Only the second face has a wider alternate for this character. The
    # first face supplies both outlines by composing an upsilon and an accent.
    def width(family, features):
        fig, ct = _flat_label("Ύ", fontsize=30, fontfamily=family,
                              fontfeatures=features)
        glyph, = ct._segments
        result = glyph._size_px(fig.canvas.get_renderer())[0]
        plt.close(fig)
        return result

    reverse = decomposing_family[::-1]
    assert width(reverse, ["aalt"]) != width(reverse, None)
    assert width(decomposing_family, ["aalt"]) == width(decomposing_family, None)


@needs_shaping
@pytest.mark.parametrize("pair", ["ÀŴ", "AV"])
def test_pair_kern_requires_the_individually_drawn_glyphs(decomposing_family, pair):
    def kern(text, family):
        fig, ct = _flat_label(text, fontsize=30, fontfamily=family)
        result = ct._kerns_px(fig.canvas.get_renderer())[0]
        plt.close(fig)
        return result

    if pair == "ÀŴ":
        # The second face kerns the two precomposed letters. The first
        # resolves both by decomposition, so its layout has four glyphs.
        assert kern(pair, decomposing_family[::-1]) < -1.0
    else:
        # Even two glyphs can differ from those drawn separately.
        assert kern("TV", decomposing_family) < -1.0
    assert kern(pair, decomposing_family) == 0.0


@needs_shaping
@pytest.mark.parametrize("text, language, expected", [
    ("aб", [("en", 0, 1), ("sr", 1, 2)], ["sr"]),
    ("aб", [("sr", 1, 2)], ["sr"]),
    ("бб", [("sr", 0, 1)], ["sr", None]),
    ("бб", [("sr", 0, 2), ("ru", 1, 2)], ["sr", "ru"]),
    ("a$x$б", [("sr", 4, 5)], ["sr"]),
    (r"\$б", [("sr", 1, 2)], ["sr"]),
])
def test_language_ranges_choose_the_glyph_at_each_position(text, language, expected):
    fig, ct = _flat_label(text, fontfamily="DejaVu Sans", language=language)
    glyphs = [seg for seg in ct._segments if seg.get_text() == "б"]
    assert len(glyphs) == len(expected)
    for glyph, lang in zip(glyphs, expected):
        verts, _ = _text_to_path.get_text_path(
            glyph.get_fontproperties(), "б", language=lang)
        np.testing.assert_array_equal(glyph._outline_units()[0], verts)
    plt.close(fig)


@needs_shaping
@pytest.mark.parametrize("text, language, kerned", [
    ("XAV", [("sr", 0, 1)], True),
    ("XAV", [("en", 0, 1), ("sr", 1, 3)], True),
    ("AV", [("sr", 0, 1), ("en", 1, 2)], False),
    ("AV", [("sr", 0, 1), ("sr", 1, 2)], True),
    ("AV", [("en", 0, 1), ("EN", 1, 2)], True),
])
def test_language_ranges_split_kerning_only_at_a_change(text, language, kerned):
    fig, ct = _flat_label(text, fontsize=30, fontfamily="DejaVu Sans",
                          language=language)
    kern = ct._kerns_px(fig.canvas.get_renderer())[-2]
    if kerned:
        assert kern < -1.0
    else:
        assert kern == 0.0
    plt.close(fig)


@needs_shaping
def test_bad_language_range_leaves_no_label():
    fig, ax = plt.subplots()
    with pytest.raises(ValueError, match="language"):
        curved_text(ax, [0, 1], [0, 0], "AV", language=[("sr", 1, 3)])
    assert not ax.texts
    plt.close(fig)


@pytest.mark.parametrize("text, kwargs", [
    ("A$V$", {}),
    ("$A$V", {}),
    # matplotlib 3.11 shapes text through HarfBuzz: it attaches the accent over
    # the "q", forms an "fi" ligature, hides the soft hyphen, reorders the
    # Hebrew pair, and rounds every advance. None of that is a kern, and cmr10
    # has no kerning at all, so its pair must come out exactly zero.
    ("q\u0301V", {}),
    ("fi", {}),
    ("A\u00adV", {}),
    ("\u05d0\u05d1", {}),
    ("Ba", {"fontfamily": "cmr10"}),
])
def test_kern_is_zero_where_no_plain_pair_is_kerned(text, kwargs):
    # Only two consecutive plain glyphs set by matplotlib are kerned, and only
    # by the font's kerning. A math run and every other effect of shaping take
    # no kern, so the label spaces exactly as without kerning.
    fig, ct = _flat_label(text, **kwargs)
    kerns = ct._kerns_px(fig.canvas.get_renderer())
    plt.close(fig)
    assert kerns == [0.0] * len(ct._segments)


@pytest.mark.parametrize("axis, scale, kwargs", [
    ("y", "logit", {}),
    ("y", "log", {"nonpositive": "mask"}),
    ("x", "log", {"nonpositive": "mask"}),
], ids=["logit", "log_y_mask", "log_x_mask"])
def test_label_draws_on_scales_without_a_data_origin(axis, scale, kwargs):
    # The container measures each glyph at its unused Text position. On a
    # logit axis, and on a log axis that masks non-positive values, the data
    # origin has no pixel, so a position there gave every glyph a NaN width
    # and the label was not drawn. Every point of the curve is valid for the
    # scale, so the label draws inside the axes, its glyphs as wide as on a
    # linear axis.
    def label(set_scale):
        fig, ax = plt.subplots()
        x = np.linspace(1, 100, 50)
        y = np.linspace(0.1, 0.9, 50)
        ax.plot(x, y)
        if set_scale:
            getattr(ax, f"set_{axis}scale")(scale, **kwargs)
        ct = curved_text(ax, x, y, "label text")
        _draw(fig)
        return fig, ct

    fig, ct = label(set_scale=True)
    linear_fig, linear_ct = label(set_scale=False)
    renderer = fig.canvas.get_renderer()
    linear_renderer = linear_fig.canvas.get_renderer()
    for seg, linear_seg in zip(ct._segments, linear_ct._segments):
        np.testing.assert_allclose(seg._size_px(renderer),
                                   linear_seg._size_px(linear_renderer))
    extent = ct.get_window_extent(renderer)
    axes_box = ct.axes.get_window_extent(renderer)
    assert np.isfinite(extent.get_points()).all()
    assert axes_box.contains(extent.x0, extent.y0)
    assert axes_box.contains(extent.x1, extent.y1)
    plt.close(fig)
    plt.close(linear_fig)


def test_label_draws_on_polar_axes_whose_radius_starts_above_zero():
    # On polar axes whose radial limits start above zero, the data origin lies
    # below the radial limit and has no pixel either, through a transform that
    # is not separable into x and y scales like those above.
    fig, ax = plt.subplots(subplot_kw={"projection": "polar"})
    ax.set_rlim(1, 10)
    theta = np.linspace(0.5, 2.5, 50)
    ct = curved_text(ax, theta, np.full_like(theta, 5.0), "label text")
    _draw(fig)
    flat_fig, flat_ct = _flat_label("label text", fontsize=ct.get_fontsize())
    renderer = fig.canvas.get_renderer()
    flat_renderer = flat_fig.canvas.get_renderer()
    for seg, flat_seg in zip(ct._segments, flat_ct._segments):
        np.testing.assert_allclose(seg._size_px(renderer),
                                   flat_seg._size_px(flat_renderer))
    extent = ct.get_window_extent(renderer)
    axes_box = ax.get_window_extent(renderer)
    assert np.isfinite(extent.get_points()).all()
    assert axes_box.contains(extent.x0, extent.y0)
    assert axes_box.contains(extent.x1, extent.y1)
    plt.close(fig)
    plt.close(flat_fig)


def test_rotation_raises_and_leaves_the_axes_unchanged():
    # Each glyph's own rotation widens its box and spreads the characters, so
    # it is rejected before the label touches the axes.
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 50)
    with pytest.raises(ValueError, match="rotation"):
        curved_text(ax, x, np.sin(x), "hello world", rotation=45)
    assert not ax.artists and not ax.texts
    _draw(fig)
    plt.close(fig)


def test_3d_axes_raises_and_leaves_the_axes_unchanged():
    # A 3D axes has no single display-space path, so the call is refused
    # instead of drawing nothing.
    fig = plt.figure()
    ax = fig.add_subplot(projection="3d")
    x = np.linspace(0, 10, 50)
    with pytest.raises(TypeError, match="3D axes"):
        curved_text(ax, x, np.sin(x), "label")
    assert not ax.artists and not ax.texts
    _draw(fig)
    plt.close(fig)


def test_gid_is_written_once_for_each_part_in_a_saved_svg():
    # Every part draws in its own SVG group and an id must be unique in the
    # file, so the label's gid takes each part's number.
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 200)
    ct = curved_text(ax, x, np.sin(x), "ab $x^2$", gid="lab")
    buffer = io.StringIO()
    fig.savefig(buffer, format="svg")
    ids = re.findall(r'id="(lab[^"]*)"', buffer.getvalue())
    # A space has no outline, so it draws no group.
    drawn = [seg.get_gid() for seg in ct._segments if seg.get_text().strip()]
    assert drawn == ["lab-0", "lab-1", "lab-3"]
    assert sorted(ids) == drawn
    plt.close(fig)


def test_gid_numbers_the_parts_in_order_not_by_character_offset():
    # A math run is one part however many characters it spans, so the
    # characters after it follow it in the numbering, not in the string.
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 50)
    ct = curved_text(ax, x, np.sin(x), "$x^2$ab", gid="lab")
    _draw(fig)
    assert [seg.get_gid() for seg in ct._segments] == [
        "lab-0", "lab-1", "lab-2"]
    plt.close(fig)


@pytest.mark.parametrize("gid", ["", 0])
def test_a_falsy_gid_is_left_as_it_is_on_every_part(gid):
    # A falsy gid names nothing (the SVG backend writes no id for it), so no
    # part gets a suffix such as "-0".
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 50)
    ct = curved_text(ax, x, np.sin(x), "ab", gid=gid)
    assert [seg.get_gid() for seg in ct._segments] == [gid, gid]
    plt.close(fig)


# A curve of 50 daily dates, the values a time series plots against them, and
# 50 category strings.
_DAYS = np.datetime64("2017-09-24") + np.arange(50) * np.timedelta64(1, "D")
_WAVE = np.sin(np.linspace(0, 2 * np.pi, 50))
_CATEGORIES = [f"c{i}" for i in range(50)]
# The label every unit test draws, and its float twin draws to match it.
_UNIT_LABEL = {"text": "unit-typed curve", "offset": 6, "box": True}


def _unit_label(x, y, **kwargs):
    """A boxed label on the curve ``x, y``, over the line ``plot`` draws from
    the same data, with the axes' limits fixed where autoscaling put them;
    return the figure, the label, and the line. ``kwargs`` go to the label."""
    fig, ax = plt.subplots(figsize=(6, 4))
    (line,) = ax.plot(x, y)
    ax.set_xlim(ax.get_xlim())
    ax.set_ylim(ax.get_ylim())
    ct = curved_text(ax, x, y, **_UNIT_LABEL, **kwargs)
    return fig, ct, line


def _float_twin(line):
    """The same label on ``line``'s data as its axes converted it, in a float
    figure of the same size, dpi, and limits; return the figure and label."""
    ax = line.axes
    fig, ref_ax = plt.subplots(figsize=ax.figure.get_size_inches(),
                               dpi=ax.figure.dpi)
    ref_ax.set_xlim(ax.get_xlim())
    ref_ax.set_ylim(ax.get_ylim())
    xy = line.get_xydata()
    ct = curved_text(ref_ax, xy[:, 0], xy[:, 1], **_UNIT_LABEL)
    return fig, ct


def _assert_same_placement(fig, ct, ref_fig, ref_ct):
    """Draw both figures and check that both labels place every glyph and
    their casings at the same display pixels."""
    _draw(fig)
    _draw(ref_fig)
    renderer = fig.canvas.get_renderer()
    ref_renderer = ref_fig.canvas.get_renderer()
    assert len(ct._segments) == len(ref_ct._segments)
    for seg, ref_seg in zip(ct._segments, ref_ct._segments):
        path = _path(ct, seg, renderer)
        ref_path = _path(ref_ct, ref_seg, ref_renderer)
        if ref_path is None:
            assert path is None
            continue
        # A millionth of a pixel: the same curve in two types, to float64.
        np.testing.assert_allclose(path.vertices, ref_path.vertices, atol=1e-6)
    np.testing.assert_allclose(
        ct._box.get_transform().transform(ct._box.get_xydata()),
        ref_ct._box.get_transform().transform(ref_ct._box.get_xydata()),
        atol=1e-6)


_UNIT_CURVES = [
    pytest.param(_DAYS.astype("datetime64[s]"), _WAVE, id="datetime64[s]"),
    pytest.param(_DAYS.astype("datetime64[us]"), _WAVE, id="datetime64[us]"),
    pytest.param(_DAYS.astype("datetime64[ns]"), _WAVE, id="datetime64[ns]"),
    pytest.param(list(_DAYS.astype("datetime64[us]").astype(datetime.datetime)),
                 _WAVE, id="datetime list"),
    pytest.param(pd.DatetimeIndex(_DAYS), _WAVE, id="DatetimeIndex"),
    pytest.param(pd.DatetimeIndex(_DAYS).tz_localize("Europe/Madrid"), _WAVE,
                 id="aware DatetimeIndex"),
    pytest.param(pd.Series(_DAYS, index=np.arange(100, 150)), _WAVE,
                 id="date Series"),
    pytest.param(_CATEGORIES, _WAVE, id="categories on x"),
    pytest.param(_WAVE, _DAYS.astype("datetime64[us]"), id="dates on y"),
    pytest.param(_WAVE, _CATEGORIES, id="categories on y"),
]


@pytest.mark.parametrize("x, y", _UNIT_CURVES)
def test_unit_typed_curve_matches_float_curve(x, y):
    # The axes convert the curve as they convert the plotted line, so a label
    # on dates, categories, or pandas data draws exactly as one on the line's
    # own converted data, casing included. Cast straight to float, datetime64
    # gives raw counts since 1970, and datetime objects and strings raise.
    fig, ct, line = _unit_label(x, y)
    ref_fig, ref_ct = _float_twin(line)
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


@pytest.mark.parametrize("x", [_DAYS.astype("datetime64[us]"), _CATEGORIES],
                         ids=["dates", "categories"])
def test_label_before_any_plot_sets_up_the_axis_units(x):
    # A label made on empty axes sets up the axis units itself, as plot does:
    # the axis formats dates or categories, not plain numbers, and a line
    # plotted afterwards shares its units. Without the setup, categories on
    # empty axes cannot be converted at all.
    fig, ax = plt.subplots(figsize=(6, 4))
    ct = curved_text(ax, x, _WAVE, **_UNIT_LABEL)
    assert not isinstance(ax.xaxis.get_major_formatter(), mticker.ScalarFormatter)
    (line,) = ax.plot(x, _WAVE)
    ax.set_xlim(ax.get_xlim())
    ax.set_ylim(ax.get_ylim())
    ref_fig, ref_ct = _float_twin(line)
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


@pytest.mark.parametrize("drawn_first", [True, False],
                         ids=["after a draw", "before the first draw"])
def test_label_follows_a_change_of_axis_units(monkeypatch, drawn_first):
    # A change of axis units drops the converted curve, so after the axis
    # switches from kilometres to metres the label stays on the line. The
    # label keeps the curve converted at construction, so this holds before
    # its first draw too.
    monkeypatch.setitem(munits.registry, jpl_units.UnitDbl,
                        jpl_units.UnitDblConverter())
    x = [jpl_units.UnitDbl(value, "km") for value in np.linspace(1, 9, 50)]
    fig, ct, line = _unit_label(x, _WAVE)
    if drawn_first:
        _draw(fig)
    ct.axes.xaxis.set_units("m")
    ct.axes.set_xlim(600, 9400)
    ref_fig, ref_ct = _float_twin(line)
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_label_converts_its_curve_once_until_the_units_change(monkeypatch):
    # Drawing and measuring reuse the converted curve, as matplotlib's lines
    # do, so a long curve of datetime objects is not converted again on every
    # measurement; a change of the axis units converts it again.
    monkeypatch.setitem(munits.registry, jpl_units.UnitDbl,
                        jpl_units.UnitDblConverter())
    x = [jpl_units.UnitDbl(value, "km") for value in np.linspace(1, 9, 50)]
    fig, ct, _ = _unit_label(x, _WAVE)
    axis = ct.axes.xaxis
    convert_units = axis.convert_units
    conversions = []

    def counting_convert_units(values):
        if values is ct._cx:
            conversions.append(values)
        return convert_units(values)

    monkeypatch.setattr(axis, "convert_units", counting_convert_units)
    _draw(fig)
    _draw(fig)
    ct.get_window_extent(fig.canvas.get_renderer())
    assert not conversions
    axis.set_units("m")
    _draw(fig)
    assert len(conversions) == 1
    plt.close(fig)


def test_unpickled_label_follows_a_change_of_axis_units(monkeypatch):
    # A pickled figure drops the label's unit callbacks, so the unpickled
    # label connects them again and still follows the axis from kilometres
    # to metres, as the plotted line does.
    monkeypatch.setitem(munits.registry, jpl_units.UnitDbl,
                        jpl_units.UnitDblConverter())
    x = [jpl_units.UnitDbl(value, "km") for value in np.linspace(1, 9, 50)]
    fig, _, _ = _unit_label(x, _WAVE)
    _draw(fig)
    fig = pickle.loads(pickle.dumps(fig))
    ax = fig.axes[0]
    (ct,) = [text for text in ax.texts if isinstance(text, CurvedText)]
    # Placed once after unpickling, the label converts its curve again and
    # keeps it, so only reconnected callbacks can tell it of the change.
    _draw(fig)
    ax.xaxis.set_units("m")
    ax.set_xlim(600, 9400)
    ref_fig, ref_ct = _float_twin(ax.lines[0])
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_removed_label_disconnects_only_its_own_unit_callbacks():
    # Removing a label disconnects its unit callbacks and no others, even
    # after the axes' callback registries were replaced, as clearing the axes
    # replaces them; the new registries' ids start again and can repeat the
    # removed label's.
    def units_callbacks(ax):
        return [len(axis.callbacks.callbacks.get("units", {}))
                for axis in (ax.xaxis, ax.yaxis)]

    fig, ax = plt.subplots()
    x = np.linspace(1, 9, 50)
    before = units_callbacks(ax)
    removed = curved_text(ax, x, _WAVE, "removed")
    assert units_callbacks(ax) == [count + 1 for count in before]
    for axis in (ax.xaxis, ax.yaxis):
        axis.callbacks = cbook.CallbackRegistry()
    kept = [curved_text(ax, x, _WAVE, f"kept {index}") for index in range(2)]
    removed.remove()
    assert units_callbacks(ax) == [2, 2]
    for label in kept:
        label.remove()
    assert units_callbacks(ax) == [0, 0]
    plt.close(fig)


def test_label_with_a_box_it_cannot_draw_leaves_the_axes_alone():
    # The casing is built before the label touches the axes, so a box color
    # matplotlib cannot draw raises without adding a half-made label or
    # setting up the axis units, and the figure still draws.
    fig, ax = plt.subplots()
    with pytest.raises(ValueError):
        curved_text(ax, _DAYS, _WAVE, "label", box="not-a-colour")
    assert not ax.texts
    assert not ax.lines
    assert not ax.xaxis.have_units()
    _draw(fig)
    plt.close(fig)


def test_day_dates_follow_the_date_epoch():
    # Days since 1970 match matplotlib's date numbers only under the default
    # epoch; the axis converter follows any epoch. matplotlib fixes the epoch
    # at its first date conversion, so the test resets it with matplotlib's
    # own test helper, before and after, where rc_context would not reach it.
    mdates._reset_epoch_test_example()
    mdates.set_epoch("2000-01-01T00:00:00")
    try:
        fig, ct, line = _unit_label(_DAYS, _WAVE)
        ref_fig, ref_ct = _float_twin(line)
        _assert_same_placement(fig, ct, ref_fig, ref_ct)
        plt.close(fig)
        plt.close(ref_fig)
    finally:
        mdates._reset_epoch_test_example()


def test_label_position_is_the_callers_first_point():
    # The label's own Text position is the curve's first point as given, and
    # its unitless position is that point on the axis, as for any Text.
    x = _DAYS.astype("datetime64[us]")
    fig, ct, _ = _unit_label(x, _WAVE)
    assert ct.get_position()[0] == x[0]
    assert ct.get_unitless_position()[0] == pytest.approx(mdates.date2num(x[0]))
    plt.close(fig)


def test_float_series_without_a_zero_index_draws():
    # The first point is taken by position; a pandas Series indexes by label.
    index = np.arange(10, 60)
    fig, ct, line = _unit_label(pd.Series(np.linspace(1, 9, 50), index=index),
                                pd.Series(_WAVE, index=index))
    ref_fig, ref_ct = _float_twin(line)
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_label_adds_only_new_categories_to_the_axis():
    # As for ax.text and plot, categories already on the axis keep their
    # places and new ones are added after them, as ticks.
    def tick_labels(ax):
        _draw(ax.figure)
        return [tick.get_text() for tick in ax.get_xticklabels()]

    fig, ax = plt.subplots()
    ax.plot(["a", "b", "c", "d"], [0, 1, 2, 3])
    curved_text(ax, ["b", "c"], [1, 2], "on plotted categories")
    assert tick_labels(ax) == ["a", "b", "c", "d"]
    curved_text(ax, ["d", "e"], [3, 4], "on a new category")
    assert tick_labels(ax) == ["a", "b", "c", "d", "e"]
    plt.close(fig)


def test_data_the_axis_cannot_convert_raises_and_keeps_the_axis_converter():
    # Strings on a date axis raise matplotlib's ConversionError when the label
    # is made. The label adds nothing to the axes, the date axis keeps its
    # converter, and the y axis, which comes after the x axis that raised, is
    # not set up for the label's strings.
    fig, ax = plt.subplots()
    (line,) = ax.plot(_DAYS, _WAVE)
    with pytest.raises(munits.ConversionError):
        curved_text(ax, _CATEGORIES, _CATEGORIES, "strings on dates")
    assert not ax.texts
    np.testing.assert_allclose(ax.xaxis.convert_units(_DAYS),
                               mdates.date2num(_DAYS))
    assert not ax.yaxis.have_units()
    _draw(fig)
    assert np.isfinite(line.get_xydata()).all()
    plt.close(fig)


def test_label_keeps_its_curve_when_the_callers_array_changes():
    # The label keeps a copy of the curve, as Line2D does, so changing the
    # caller's array after the label is made does not move it.
    x = np.linspace(1, 9, 50)
    fig, ct, line = _unit_label(x, _WAVE)
    ref_fig, ref_ct = _float_twin(line)
    x += 100.0
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_unit_typed_label_is_measured_and_picked_before_a_draw():
    # Figure layout measures the label, and a click picks it, before the first
    # draw has placed it; both place it through the same conversion as a draw.
    fig, ct, line = _unit_label(_DAYS.astype("datetime64[us]"), _WAVE,
                                picker=True)
    ref_fig, ref_ct = _float_twin(line)
    _draw(ref_fig)
    assert ct.contains(_click(fig, *_first_glyph_centre(ref_ct)))[0]
    np.testing.assert_allclose(
        ct.get_window_extent(fig.canvas.get_renderer()).get_points(),
        ref_ct.get_window_extent(ref_fig.canvas.get_renderer()).get_points(),
        atol=1e-6)
    plt.close(fig)
    plt.close(ref_fig)


# A curve sampled every 0.1 from 0 to 10, its points strictly between 4 and 6
# left out: two stretches of equal length on a flat curve.
_GAP_X = np.arange(101) / 10
_IN_GAP = (_GAP_X > 4) & (_GAP_X < 6)
_FIRST_STRETCH = ~_IN_GAP & (_GAP_X < 5)
_SECOND_STRETCH = ~_IN_GAP & (_GAP_X > 5)


def _gap_label(x, y, **kwargs):
    """A boxed label on the curve ``x, y`` in axes with fixed limits; return
    the figure and the label. ``kwargs`` go to the label."""
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.set_xlim(-1, 11)
    ax.set_ylim(0, 10)
    ct = curved_text(ax, x, y, "a stretch", box=True, **kwargs)
    return fig, ct


@pytest.mark.parametrize("pos, anchor, stretch, stretch_pos", [
    pytest.param(0.25, "center", _FIRST_STRETCH, 0.5, id="first stretch"),
    pytest.param(0.75, "center", _SECOND_STRETCH, 0.5, id="second stretch"),
    pytest.param(0.5, "end", _FIRST_STRETCH, 1.0, id="boundary, end"),
    pytest.param(0.5, "start", _SECOND_STRETCH, 0.0, id="boundary, start"),
    pytest.param(0.5, "center", _SECOND_STRETCH, 0.0, id="boundary, center"),
    pytest.param(-0.1, "center", _FIRST_STRETCH, -0.2, id="before the first"),
    pytest.param(1.1, "center", _SECOND_STRETCH, 1.2, id="past the last"),
])
def test_label_on_a_gapped_curve_rides_the_stretch_holding_its_anchor(
        pos, anchor, stretch, stretch_pos):
    # pos is a fraction of the drawn length, here of two stretches of equal
    # length, and the label rides the stretch that holds its anchor as a label
    # on that stretch alone does. Where the stretches meet, the label takes
    # the stretch it extends onto, so a label ending there sits on the curve.
    # pos below 0 or above 1 lies before the first stretch or past the last.
    y = np.where(_IN_GAP, np.nan, 5.0)
    fig, ct = _gap_label(_GAP_X, y, pos=pos, anchor=anchor)
    ref_fig, ref_ct = _gap_label(_GAP_X[stretch], y[stretch], pos=stretch_pos,
                                 anchor=anchor)
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_label_overrunning_its_stretch_follows_its_tangent_across_the_gap():
    # A label that runs past the end of its stretch follows that stretch's
    # end tangent over the gap, not the next stretch, which sits higher here,
    # and it is not shifted back into its stretch, so it stays at pos. Both
    # stretches are flat, so their lengths on screen are in the ratio of
    # their lengths in x.
    stretch_end = _GAP_X[_FIRST_STRETCH][-1]
    drawn_length = 2 * stretch_end
    anchor_x = stretch_end - 0.5
    y = np.where(_IN_GAP, np.nan, np.where(_GAP_X < 5, 5.0, 8.0))
    fig, ct = _gap_label(_GAP_X, y, pos=anchor_x / drawn_length,
                         anchor="start")
    ref_fig, ref_ct = _gap_label(_GAP_X[_FIRST_STRETCH], y[_FIRST_STRETCH],
                                 pos=anchor_x / stretch_end, anchor="start")
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    end_px = ct.axes.transData.transform((stretch_end, 5.0))
    last_glyph = _anchor_px(ct, ct._segments[-1])
    assert last_glyph[0] > end_px[0]
    assert last_glyph[1] == pytest.approx(end_px[1])
    plt.close(fig)
    plt.close(ref_fig)


@pytest.mark.parametrize("first_length", [1.3, 2.7, 3.1, 4.9])
def test_label_ending_at_a_boundary_ends_on_the_earlier_stretch(first_length):
    # pos at the point where two stretches of unequal length meet, computed
    # as one length over the total, rarely gives that point exactly in
    # floating point; anchor="end" must still end the label on the earlier
    # stretch, not start it a hair into the later one and run back over the
    # gap.
    first = np.linspace(0.0, first_length, 30)
    second = np.linspace(6.0, 10.0, 30)
    x = np.r_[first, np.nan, second]
    y = np.full_like(x, 5.0)
    pos = first_length / (first_length + 4.0)
    fig, ct = _gap_label(x, y, pos=pos, anchor="end")
    ref_fig, ref_ct = _gap_label(first, np.full_like(first, 5.0), pos=1.0,
                                 anchor="end")
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_label_ending_at_a_boundary_follows_a_curved_stretch_to_its_end():
    # The stretch a label rides keeps every point up to the gap: on a curved
    # stretch, losing its last point would bend the end of the label off it.
    # The two stretches have the same shape, so they have the same length and
    # pos 0.5 is the point where they meet.
    first = np.linspace(0.0, 4.0, 41)
    x = np.r_[first, np.nan, first + 6.0]
    y = np.r_[5 + 2 * np.sin(first), np.nan, 5 + 2 * np.sin(first)]
    fig, ct = _gap_label(x, y, pos=0.5, anchor="end")
    ref_fig, ref_ct = _gap_label(first, 5 + 2 * np.sin(first), pos=1.0,
                                 anchor="end")
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


_ZERO_STRETCH_X = _GAP_X[_FIRST_STRETCH]


@pytest.mark.parametrize("x, y, pos, anchor, stretch_pos", [
    pytest.param(np.r_[_ZERO_STRETCH_X, np.nan, 2.0, 2.0],
                 np.r_[np.full(41, 5.0), np.nan, 7.0, 7.0], 1.0, "center", 1.0,
                 id="after the last stretch"),
    pytest.param(np.r_[2.0, 2.0, np.nan, _ZERO_STRETCH_X],
                 np.r_[7.0, 7.0, np.nan, np.full(41, 5.0)], 0.0, "end", 0.0,
                 id="before the first stretch"),
    pytest.param(np.r_[_ZERO_STRETCH_X, np.nan, 2.0, 2.0, np.nan,
                       _ZERO_STRETCH_X + 6.0],
                 np.r_[np.full(41, 5.0), np.nan, 7.0, 7.0, np.nan,
                       np.full(41, 5.0)], 0.5, "end", 1.0,
                 id="between two stretches"),
])
def test_stretch_of_no_length_holds_no_point(x, y, pos, anchor, stretch_pos):
    # Two coincident points between gaps make a stretch of no length, which
    # holds no point: the label lands on the end of the first stretch with a
    # length, as on that stretch alone.
    fig, ct = _gap_label(x, y, pos=pos, anchor=anchor)
    ref_fig, ref_ct = _gap_label(_ZERO_STRETCH_X, np.full(41, 5.0),
                                 pos=stretch_pos, anchor=anchor)
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_label_overrunning_a_repeated_end_point_follows_the_tangent():
    # A curve that ends on a repeated point still ends along its last real
    # segment, so a label that overruns it follows that segment's tangent;
    # the repeated point's segment, of no length, gives no direction, and the
    # overrunning glyphs used to pile up on it.
    x = np.linspace(1.0, 4.0, 4)
    y = x + 1.0
    fig, ct = _gap_label(np.r_[x, x[-1]], np.r_[y, y[-1]], pos=0.9,
                         anchor="start")
    ref_fig, ref_ct = _gap_label(x, y, pos=0.9, anchor="start")
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


@pytest.mark.parametrize("make_gap", [
    pytest.param(lambda x, y: (x, np.where(_IN_GAP, np.inf, y)), id="infinite"),
    pytest.param(lambda x, y: (x, np.ma.masked_array(y, mask=_IN_GAP)),
                 id="masked y"),
    pytest.param(lambda x, y: (np.ma.masked_array(x, mask=_IN_GAP), y),
                 id="masked x"),
])
def test_infinite_and_masked_points_leave_the_gap_a_nan_does(make_gap):
    # As in plot, an infinite or masked point breaks the curve as a NaN does.
    # Cast straight to float, the value under a mask would place the label.
    wave = 5 + 2 * np.sin(_GAP_X)
    fig, ct = _gap_label(*make_gap(_GAP_X, wave), pos=0.6)
    ref_fig, ref_ct = _gap_label(_GAP_X, np.where(_IN_GAP, np.nan, wave),
                                 pos=0.6)
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_label_on_a_log_axis_that_masks_non_positive_values_skips_them():
    # A log axis with nonpositive="mask" gives x <= 0 no pixel, so those points
    # leave a gap and the label rides the rest, as on the curve without them.
    def label(x, y):
        fig, ct = _gap_label(x, y)
        ct.axes.set_xscale("log", nonpositive="mask")
        ct.axes.set_xlim(0.1, 10)
        return fig, ct

    x = np.linspace(-2, 10, 121)
    y = 5 + np.sin(x)
    fig, ct = label(x, y)
    ref_fig, ref_ct = label(x[x > 0], y[x > 0])
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def _scaled_label(x, y, axis, scale, limits, scale_first=False,
                  **scale_kwargs):
    """A boxed label on the curve ``x, y`` with ``axis`` ("x" or "y") on
    ``scale`` at ``limits``, the scale set before the label is made or after,
    and the other axis at the limits ``_gap_label`` uses; return the figure
    and the label. ``scale_kwargs`` go to the scale."""
    fig, ax = plt.subplots(figsize=(6, 4))
    if axis == "x":
        ax.set_ylim(0, 10)
    else:
        ax.set_xlim(-1, 11)

    def set_scale():
        getattr(ax, f"set_{axis}scale")(scale, **scale_kwargs)
        getattr(ax, f"set_{axis}lim")(*limits)

    if scale_first:
        set_scale()
    ct = curved_text(ax, x, y, "a stretch", box=True)
    if not scale_first:
        set_scale()
    return fig, ct


@pytest.mark.parametrize("scale_first", [False, True],
                         ids=["scale set after", "scale set before"])
@pytest.mark.parametrize("axis", ["x", "y"])
def test_values_outside_a_log_axis_domain_leave_a_gap(axis, scale_first):
    # On a log axis with the default nonpositive="clip", 0 and below go to a
    # finite pixel far outside the axes. They leave a gap instead, so a curve
    # that starts at 0 places the label as the curve without that point does.
    # Measured along the clipped point, the label would sit tens of thousands
    # of pixels outside the axes.
    t = np.linspace(0.0, 10.0, 101)
    wave = 5 + 2 * np.sin(t)
    curve = (t, wave) if axis == "x" else (wave, t)
    kept = t > 0
    limits = (0.1, 11)
    fig, ct = _scaled_label(*curve, axis, "log", limits, scale_first)
    ref_fig, ref_ct = _scaled_label(curve[0][kept], curve[1][kept], axis,
                                    "log", limits, scale_first)
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_negative_values_inside_a_curve_on_a_log_axis_leave_a_gap():
    # Values of 0 or less inside the curve break it there, as a NaN does.
    x = np.linspace(0.0, 10.0, 101)
    y = 2 * np.sin(x) + 1.5
    fig, ct = _scaled_label(x, y, "y", "log", (0.1, 10))
    ref_fig, ref_ct = _scaled_label(x, np.where(y > 0, y, np.nan), "y", "log",
                                    (0.1, 10))
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


@pytest.mark.parametrize("y", [
    pytest.param(np.linspace(-0.1, 0.95, 101), id="below 0"),
    pytest.param(np.linspace(0.05, 1.2, 101), id="above 1"),
])
def test_values_outside_a_logit_axis_domain_leave_a_gap(y):
    # A logit axis shows values strictly between 0 and 1. With
    # nonpositive="clip", values at or beyond either bound go to a finite
    # pixel far outside the axes, as 0 does on a log axis, and leave a gap
    # instead. Each curve leaves the domain at one end only, since two
    # far-off ends of equal length would cancel at pos 0.5.
    x = np.linspace(0.0, 10.0, 101)
    inside = (y > 0) & (y < 1)
    limits = (0.01, 0.99)
    fig, ct = _scaled_label(x, y, "y", "logit", limits, nonpositive="clip")
    ref_fig, ref_ct = _scaled_label(x[inside], y[inside], "y", "logit", limits,
                                    nonpositive="clip")
    _assert_same_placement(fig, ct, ref_fig, ref_ct)
    plt.close(fig)
    plt.close(ref_fig)


def test_hidden_label_with_no_point_in_the_domain_has_no_extent_position():
    # With every point of the curve outside a log axis's domain, the label's
    # own position is outside it too, so a hidden label's empty extent is a
    # NaN box, which figure layout leaves out, not a finite point far outside
    # the axes where the clipped position would project.
    x = np.linspace(-5.0, 0.0, 30)
    fig, ct = _scaled_label(x, np.full_like(x, 5.0), "x", "log", (0.1, 10))
    ct.set_visible(False)
    extent = ct.get_window_extent(fig.canvas.get_renderer())
    assert np.isnan(extent.get_points()).all()
    plt.close(fig)


def test_symlog_axis_keeps_every_value():
    # A symlog axis places every value, negative and 0 included, so it leaves
    # no gap and the label rides the whole curve.
    x = np.linspace(-10.0, 10.0, 101)
    fig, ct = _scaled_label(x, 5 + np.sin(x), "x", "symlog", (-11, 11))
    _draw(fig)
    assert np.isfinite(ct._curve_px()).all()
    assert ct._placement is not None
    plt.close(fig)


def test_label_with_no_stretch_left_to_draw_is_hidden():
    # A switch to a log axis that masks non-positive values leaves a curve of
    # negative x no stretch to ride. The label and its casing are not drawn,
    # nothing raises, and figure layout is unaffected. If the glyphs kept
    # their last placement, the previous draw's glyphs would stay painted.
    fig, ax = plt.subplots()
    ax.set_xlim(-5, 5)
    ax.set_ylim(0, 10)
    x = np.linspace(-4, -1, 30)
    curved_text(ax, x, np.full_like(x, 5.0), "label", fontsize=20,
                color="red", box="red")
    assert _red_pixels(fig) > 0
    ax.set_xscale("log", nonpositive="mask")
    ax.set_xlim(0.1, 10)
    assert _red_pixels(fig) == 0
    assert np.isfinite(fig.get_tightbbox(fig.canvas.get_renderer()).bounds).all()
    plt.close(fig)


def test_label_position_is_the_first_finite_point():
    # The label's own Text position is the curve's first point with a value,
    # so it has a pixel wherever the curve does.
    x = np.arange(22.0)
    y = np.r_[np.nan, np.nan, np.linspace(1, 9, 20)]
    fig, ct = _gap_label(x, y)
    assert ct.get_position() == (2.0, 1.0)
    plt.close(fig)


def test_hidden_label_extent_sits_at_the_first_point_with_a_pixel():
    # A hidden label's extent is an empty box at its own position. When the
    # axes give that point no pixel, here a log axis that masks x = 0, the box
    # sits at the curve's first point that has one.
    x = np.linspace(0, 9, 10)
    y = np.full_like(x, 5.0)
    fig, ct = _gap_label(x, y)
    ct.set_visible(False)
    ax = ct.axes
    ax.set_xscale("log", nonpositive="mask")
    ax.set_xlim(0.5, 10)
    extent = ct.get_window_extent(fig.canvas.get_renderer())
    np.testing.assert_allclose(extent.get_points(),
                               [ax.transData.transform((1.0, 5.0))] * 2)
    plt.close(fig)


def test_unclipped_label_keeps_the_tight_bounding_box():
    # The container positions each glyph when it draws, so a glyph's own Text
    # position, the display origin, is not where it appears. An unclipped label
    # must leave figure layout alone; glyphs measured at the origin would
    # stretch a tight bounding box to the figure's lower left corner.
    def tight_bounds(label):
        fig, ax = plt.subplots(figsize=(4, 3))
        x = np.linspace(100, 110, 50)
        ax.plot(x, 100 + np.sin(x))
        if label:
            curved_text(ax, x, 100 + np.sin(x), "far from the origin",
                        clip_on=False)
        _draw(fig)
        bounds = fig.get_tightbbox(fig.canvas.get_renderer()).bounds
        plt.close(fig)
        return bounds

    np.testing.assert_allclose(tight_bounds(True), tight_bounds(False))


def _rising_label(clip_on, layout=None, label=True, **kwargs):
    """A figure whose label's curve rises past the top of the axes, beyond the
    curve's first point; return the figure and the label, or None with
    ``label=False`` for the same figure without it. ``kwargs`` go to the
    label."""
    fig, ax = plt.subplots(figsize=(4, 3), layout=layout)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    if not label:
        return fig, None
    x = np.linspace(1, 9, 50)
    ct = curved_text(ax, x, 10.5 + 0.6 * (x - 1), "a label rising above the axes",
                     fontsize=14, clip_on=clip_on, **kwargs)
    return fig, ct


def _tight_top_px(fig):
    """The top of the figure's tight bounding box, in display pixels."""
    bbox = fig.get_tightbbox(fig.canvas.get_renderer())
    return bbox.transformed(fig.dpi_scale_trans).y1


def test_unclipped_label_outside_the_axes_is_in_the_tight_bounding_box():
    # An unclipped label is drawn wherever its curve goes, so figure layout
    # must reach its ink, as it reaches matplotlib's own unclipped text. The
    # label is measured by its glyphs' control points, which can exceed the ink
    # but never fall short of it.
    fig, ct = _rising_label(clip_on=False)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    ink = Bbox.union([_path(ct, seg, renderer).get_extents()
                      for seg in ct._segments if not seg._char.isspace()])
    top = _tight_top_px(fig)
    assert ink.y1 <= top + 0.01
    assert top - ink.y1 < 2.0
    plt.close(fig)


def test_clipped_label_outside_the_axes_leaves_the_tight_bounding_box():
    # A clipped label is cut at the axes, as clipped text is, so figure layout
    # leaves it out, as matplotlib does for clipped artists.
    fig, _ = _rising_label(clip_on=True)
    plain, _ = _rising_label(clip_on=True, label=False)
    _draw(fig)
    _draw(plain)
    assert _tight_top_px(fig) == pytest.approx(_tight_top_px(plain))
    plt.close(fig)
    plt.close(plain)


def test_constrained_layout_makes_room_for_an_unclipped_label():
    # Constrained layout measures the label before the first draw has placed
    # it, so the label is placed to be measured, and the axes shrink for it on
    # the first draw. The label's top sits well above the figure's, so the axes
    # move down by a tenth of the figure or more.
    fig, ct = _rising_label(clip_on=False, layout="constrained")
    plain, _ = _rising_label(clip_on=False, layout="constrained", label=False)
    _draw(fig)
    _draw(plain)
    assert ct.axes.get_position().y1 < plain.axes[0].get_position().y1 - 0.1
    plt.close(fig)
    plt.close(plain)


def test_label_extent_scales_with_dpi():
    # The placement scales with the figure's dpi, so the extent asked for at
    # twice the dpi matches the label placed at twice the dpi, to within what
    # whole-pixel glyph widths add up to along the label (matplotlib 3.11
    # rounds each one), here 2% of its width.
    fig, ct = _rising_label(clip_on=False)
    _draw(fig)
    dpi = fig.dpi
    scaled = ct.get_window_extent(fig.canvas.get_renderer(), dpi=2 * dpi)
    fig.set_dpi(2 * dpi)
    _draw(fig)
    placed = ct.get_window_extent(fig.canvas.get_renderer())
    np.testing.assert_allclose(scaled.get_points(), placed.get_points(),
                               atol=0.02 * placed.width)
    plt.close(fig)


_EXPORTS = {
    "png": (RendererAgg, b"\x89PNG"),
    "svg": (RendererSVG, b"<?xml"),
    "pdf": (RendererPdf, b"%PDF-"),
    "ps": (RendererPS, b"%!PS-Adobe"),
    "eps": (RendererPS, b"%!PS-Adobe"),
}


def _check_label_export(tmp_path, fmt, monkeypatch):
    # Record only the red label paths at the backend, excluding the page fill.
    # Apply the transform before measuring and forward the original draw call.
    backend, signature = _EXPORTS[fmt]
    draw_path = backend.draw_path
    bounds = []

    def record(renderer, gc, path, transform, rgbFace=None):
        if rgbFace is not None and tuple(rgbFace[:3]) == (1, 0, 0):
            bounds.append(path.get_extents(transform))
        return draw_path(renderer, gc, path, transform, rgbFace)

    monkeypatch.setattr(backend, "draw_path", record)
    # At 72 dpi the raster and vector coordinate systems share the same scale.
    # Glyph advances may differ. The anchor must stay at the curve midpoint.
    fig, ax = plt.subplots(figsize=(4, 2), dpi=72)
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()
    label = curved_text(ax, [0, 1], [.5, .5], "A$B$C", pos=.5, anchor="center",
                        fontsize=18, fontfamily="DejaVu Sans", color="red",
                        gid="mixed")
    target = tmp_path / f"mixed label é.{fmt}"
    try:
        # Keep the exported paths in the figure's coordinate system even if
        # the user's matplotlibrc requests a different DPI or tight cropping.
        with mpl.rc_context({"savefig.dpi": "figure", "savefig.bbox": None}):
            # A transparent page contributes no background fill to PS or EPS.
            fig.savefig(target, facecolor="none",
                        metadata={"Creator": "curved-text export"})
        data = target.read_bytes()
        assert data.startswith(signature)
        assert b"curved-text export" in data
        assert len(bounds) == 3, "expected three glyph paths"
        a, b, c = label._placement.segments
        assert a.s_left < b.s_left < c.s_left
        assert all(p.width_px > 0 for p in (a, b, c))
        centre = (a.s_left + c.s_left + c.width_px) / 2
        assert centre == pytest.approx(ax.bbox.width / 2)
        y = ax.transData.transform((.5, .5))[1]
        for box, place in zip(bounds, (a, b, c)):
            # Each capital must cover its own advance midpoint on the guide.
            x = ax.bbox.x0 + place.s_left + place.width_px / 2
            assert box.contains(x, y), "glyph missed its guide position"
            assert ax.bbox.contains(box.x0, box.y0)
            assert ax.bbox.contains(box.x1, box.y1)

        if fmt == "png":
            # Flip image rows to display coordinates and check each glyph's ink.
            image = plt.imread(target)[::-1]
            red = (image[:, :, 0] > .8) & (image[:, :, 1] < .3) & (image[:, :, 3] > .5)
            for box in bounds:
                assert red[math.ceil(box.y0):int(box.y1),
                           math.ceil(box.x0):int(box.x1)].any()
        elif fmt == "svg":
            for i in range(3):
                assert f'id="mixed-{i}"'.encode() in data
        elif fmt in ("ps", "eps"):
            assert (b"EPSF" in data.splitlines()[0]) == (fmt == "eps")
            assert b"%%BoundingBox:" in data
            assert data.splitlines().count(b"fill") >= 3
    finally:
        plt.close(fig)


@pytest.mark.parametrize("fmt", _EXPORTS)
def test_export_preserves_label_placement_and_creator(tmp_path, fmt, monkeypatch):
    _check_label_export(tmp_path, fmt, monkeypatch)


@pytest.mark.parametrize("fmt", _EXPORTS)
def test_export_detects_missing_math_glyph(tmp_path, fmt, monkeypatch):
    monkeypatch.setattr(_MathRun, "_draw_at", lambda *args: None)
    with pytest.raises(AssertionError, match="expected three glyph paths"):
        _check_label_export(tmp_path, fmt, monkeypatch)


@pytest.mark.parametrize("fmt", _EXPORTS)
def test_export_detects_off_page_label(tmp_path, fmt, monkeypatch):
    original = _core._OutlineSegment._placed_path

    def off_page(self, renderer, place):
        path = original(self, renderer, place)
        return path.transformed(Affine2D().translate(1000, 1000))

    monkeypatch.setattr(_core._OutlineSegment, "_placed_path", off_page)
    with pytest.raises(AssertionError, match="glyph missed its guide position"):
        _check_label_export(tmp_path, fmt, monkeypatch)


def test_label_extent_without_a_renderer_matches_the_figure_dpi(tmp_path):
    # A canvas such as PDF makes a renderer only while drawing, at 72 dpi.
    # Measured without a renderer, the label is placed at the figure's own dpi,
    # so it measures as on an Agg canvas, before a draw and after one.
    fig, ct = _rising_label(clip_on=False)
    expected = ct.get_window_extent(fig.canvas.get_renderer()).get_points()
    FigureCanvasPdf(fig)
    np.testing.assert_allclose(ct.get_window_extent().get_points(), expected)
    fig.savefig(tmp_path / "label.pdf")
    np.testing.assert_allclose(ct.get_window_extent().get_points(), expected)
    plt.close(fig)


def test_label_extent_follows_the_axes_between_draws():
    # A measurement reuses the last placement only while the curve lands where
    # it did on the canvas. After the axes' limits change, the label is placed
    # again to be measured, and the extent matches the next draw's.
    fig, ct = _rising_label(clip_on=False)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    before = ct.get_window_extent(renderer).get_points()
    ct.axes.set_ylim(0, 20)
    measured = ct.get_window_extent(renderer).get_points()
    _draw(fig)
    drawn = ct.get_window_extent(renderer).get_points()
    assert not np.allclose(measured, before)
    np.testing.assert_allclose(measured, drawn)
    plt.close(fig)


_LEGEND_MEASURES_TEXT = pytest.mark.skipif(
    tuple(int(part) for part in mpl.__version__.split(".")[:2]) < (3, 10),
    reason="a legend placed at 'best' measures texts from matplotlib 3.10")


@_LEGEND_MEASURES_TEXT
def test_legend_measures_the_label_without_placing_it_again(monkeypatch):
    # A legend placed at "best" measures every text in the axes after the
    # labels have drawn. The measurement reuses each label's placement from
    # that draw, so each label is measured but placed once per draw.
    placements, measurements = [], []
    place = CurvedText._place_on_curve
    measure = CurvedText.get_window_extent

    def counting_place(self, renderer, curve_px, **kwargs):
        placements.append(self)
        return place(self, renderer, curve_px, **kwargs)

    def counting_measure(self, renderer=None, dpi=None):
        measurements.append(self)
        return measure(self, renderer, dpi)

    monkeypatch.setattr(CurvedText, "_place_on_curve", counting_place)
    monkeypatch.setattr(CurvedText, "get_window_extent", counting_measure)
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 50)
    for k in range(3):
        ax.plot(x, x + k, label=f"line {k}")
        curved_text(ax, x, x + k, f"label {k}")
    ax.legend(loc="best")
    _draw(fig)
    placements.clear()
    measurements.clear()
    _draw(fig)
    assert len(measurements) >= 3
    assert len(placements) == 3
    plt.close(fig)


@_LEGEND_MEASURES_TEXT
def test_legend_avoids_the_label_not_its_glyphs_unused_position():
    # A legend placed at "best" measures every text in the axes, the glyph
    # segments included. A segment counts as part of its label, not at its
    # unused Text position, the display origin, here the axes' lower left
    # corner, so with a line across the top the legend goes to the lower left,
    # the first free corner in matplotlib's order of preference.
    fig = plt.figure()
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(0, 10, 50)
    ax.plot(x, np.full_like(x, 9.5), label="line")
    curved_text(ax, np.linspace(4, 6, 20), np.full(20, 5.0), "label in the middle")
    legend = ax.legend(loc="best")
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    box = legend.get_window_extent(renderer)
    axes_box = ax.get_window_extent(renderer)
    assert box.x0 < axes_box.x0 + 0.25 * axes_box.width
    assert box.y0 < axes_box.y0 + 0.25 * axes_box.height
    plt.close(fig)


def test_label_extent_follows_a_change_to_its_glyphs_between_draws():
    # A measurement reuses the last placement only while the glyphs it placed
    # are unchanged. After their font size changes, the label is placed again
    # to be measured, and the extent matches the next draw's.
    fig, ct = _rising_label(clip_on=False)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    before = ct.get_window_extent(renderer)
    plt.setp(ct._segments, fontsize=20)
    measured = ct.get_window_extent(renderer)
    _draw(fig)
    drawn = ct.get_window_extent(renderer)
    assert measured.width > 1.2 * before.width
    np.testing.assert_allclose(measured.get_points(), drawn.get_points())
    plt.close(fig)


def _red_pixels_above_axes(fig, ax):
    """Draw the figure and count the strongly red pixels above its axes."""
    _draw(fig)
    image = np.asarray(fig.canvas.buffer_rgba())
    rows_above = image.shape[0] - int(np.ceil(ax.bbox.y1))
    return _strongly_red(image[:rows_above])


def test_hidden_label_hides_its_glyphs_and_takes_no_room():
    # The container draws nothing itself, so hiding it hides every part it
    # draws, and its extent is empty, as matplotlib's own hidden text takes no
    # room. Shown again, it draws and measures as before.
    fig, ct = _rising_label(clip_on=False)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    shown = ct.get_window_extent(renderer)
    assert _red_pixels_above_axes(fig, ct.axes) == 0 and shown.width > 0
    ct.set_visible(False)
    hidden = ct.get_window_extent(renderer)
    assert hidden.width == hidden.height == 0
    ct.set_visible(True)
    _draw(fig)
    np.testing.assert_allclose(ct.get_window_extent(renderer).get_points(),
                               shown.get_points())
    plt.close(fig)


@pytest.mark.parametrize("hide_at_construction", [False, True],
                         ids=["hidden_afterwards", "hidden_at_construction"])
def test_hidden_label_hides_its_casing(hide_at_construction):
    # Visibility reaches the casing whether the label is hidden when it is
    # made, through the keyword, or afterwards.
    kwargs = {"visible": False} if hide_at_construction else {}
    fig, ct = _flat_label("label", box="red", **kwargs)
    if not hide_at_construction:
        ct.set_visible(False)
    assert _red_pixels(fig) == 0
    ct.set_visible(True)
    assert _red_pixels(fig) > 0
    plt.close(fig)


def test_unclipped_label_keeps_its_casing_outside_the_axes():
    # The casing follows the label's clipping, so an unclipped label that
    # leaves the axes keeps its casing behind it there, and a clipped one has
    # it cut at the axes edge along with its glyphs.
    def red_above(clip_on):
        fig, ct = _rising_label(clip_on, box="red")
        count = _red_pixels_above_axes(fig, ct.axes)
        plt.close(fig)
        return count

    assert red_above(clip_on=False) > 1000
    assert red_above(clip_on=True) == 0


def test_clipping_set_after_construction_reaches_what_is_drawn():
    # The label's clipping applies to its glyphs and its casing as set now, so
    # a label made clipped and then unclipped draws outside the axes, and
    # clipped again, does not.
    fig, ct = _rising_label(clip_on=True, box="red")
    ax = ct.axes
    assert _red_pixels_above_axes(fig, ax) == 0
    ct.set_clip_on(False)
    assert _red_pixels_above_axes(fig, ax) > 1000
    ct.set_clip_on(True)
    assert _red_pixels_above_axes(fig, ax) == 0
    plt.close(fig)


def test_a_clip_box_and_a_clip_path_set_after_construction_cut_the_label():
    # Red glyphs, no casing: matplotlib 3.5 does not cut a line by a clip path
    # when the line is as wide as a casing, whoever sets it.
    fig, ct = _flat_label("label $x$", color="red")
    ax = ct.axes
    whole = _red_pixels(fig)
    right_half = int(ax.bbox.x0 + ax.bbox.width / 2)
    ct.set_clip_box(Bbox([[ax.bbox.x0, ax.bbox.y0], [right_half, ax.bbox.y1]]))
    _draw(fig)
    image = np.asarray(fig.canvas.buffer_rgba())
    assert 0 < _strongly_red(image) < whole
    # Two pixels of margin for the antialiased edge at the cut.
    assert _strongly_red(image[:, right_half + 2:]) == 0
    ct.set_clip_box(None)
    # A circle over the middle of the label, which is centered on the data
    # point (5, 5), keeps some of it and cuts the rest.
    ct.set_clip_path(plt.Circle((5, 5), 0.4, transform=ax.transData))
    inside = _red_pixels(fig)
    assert 0 < inside < whole
    plt.close(fig)


def test_label_out_of_layout_takes_its_casing_with_it():
    # The label measures its casing, so the casing never enters figure layout
    # on its own: a label taken out of layout leaves a tight bounding box as
    # it is without the label, casing and all.
    fig, ct = _rising_label(clip_on=False, box="red")
    ct.set_in_layout(False)
    plain, _ = _rising_label(clip_on=False, label=False)
    _draw(fig)
    _draw(plain)
    assert _tight_top_px(fig) == pytest.approx(_tight_top_px(plain))
    plt.close(fig)
    plt.close(plain)


def test_casing_is_part_of_the_label_extent():
    # A drawn casing is part of the label, so the extent reaches its band:
    # half its line width beyond its centreline, past the glyphs on every side.
    def extent(box):
        fig, ct = _flat_label("label", fontsize=14, box=box)
        bbox = ct.get_window_extent(fig.canvas.get_renderer())
        plt.close(fig)
        return bbox

    plain, cased = extent(False), extent({"pad": 2.0})
    assert cased.x0 < plain.x0 - 5 and cased.x1 > plain.x1 + 5
    assert cased.y0 < plain.y0 - 5 and cased.y1 > plain.y1 + 5


def _picking_label(picker):
    """A label with ``picker``; return the figure, the label, and the artists
    picked so far."""
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(1, 9, 50)
    ct = curved_text(ax, x, np.full_like(x, 5.0), "label", fontsize=20,
                     picker=picker)
    picked = []
    fig.canvas.mpl_connect("pick_event", lambda event: picked.append(event.artist))
    _draw(fig)
    return fig, ct, picked


def _click(fig, x_px, y_px):
    """A left-button press at display pixel ``(x_px, y_px)``."""
    return MouseEvent("button_press_event", fig.canvas, x_px, y_px, button=1)


def _first_glyph_centre(ct):
    """The display-pixel centre of the label's first placed glyph."""
    renderer = ct.figure.canvas.get_renderer()
    return _path(ct, ct._segments[0], renderer).get_extents().get_points().mean(
        axis=0)


def test_label_is_picked_on_its_glyphs():
    # Picking and hover test a point against the label's placed glyphs, so a
    # click on a glyph hits the label and a click in empty space does not. The
    # glyph segments are not artists of the axes, so a click at the display
    # origin, outside every axes, picks nothing.
    fig, ct, picked = _picking_label(picker=True)
    ax = ct.axes
    on_glyph = _click(fig, *_first_glyph_centre(ct))
    empty = _click(fig, *ax.transData.transform((1.0, 1.0)))
    inside_segment_text_box = _click(fig, 3.0, 3.0)
    assert ct.contains(on_glyph)[0]
    assert not ct.contains(empty)[0]
    fig.canvas.callbacks.process("button_press_event", on_glyph)
    assert picked == [ct]
    fig.canvas.callbacks.process("button_press_event", inside_segment_text_box)
    assert picked == [ct]
    ct.set_visible(False)
    assert not ct.contains(on_glyph)[0]
    plt.close(fig)


def test_label_picked_by_a_picker_function_is_never_a_glyph():
    # matplotlib asks a picker function without calling ``contains``, and the
    # label's picker reaches every glyph segment. A function that tests each
    # artist's own extent picks the label on its glyphs, and never a segment,
    # whose empty extent would otherwise answer every click.
    def by_extent(artist, mouseevent):
        hit = artist.get_window_extent().contains(mouseevent.x, mouseevent.y)
        return hit, {}

    fig, ct, picked = _picking_label(picker=by_extent)
    origin = _click(fig, 3.0, 3.0)
    fig.canvas.callbacks.process("button_press_event", origin)
    assert picked == []
    fig.canvas.callbacks.process("button_press_event",
                                 _click(fig, *_first_glyph_centre(ct)))
    assert picked == [ct]
    plt.close(fig)


def test_label_is_picked_where_it_moved_without_a_draw():
    # Panning moves the label before the next draw, and picking places it
    # again to test the click, so the glyph's new position hits and its old
    # one misses.
    fig, ct, _ = _picking_label(picker=True)
    ax = ct.axes
    old_centre = _first_glyph_centre(ct)
    data_point = ax.transData.inverted().transform(old_centre)
    ax.set_xlim(2, 12)
    new_centre = ax.transData.transform(data_point)
    assert not ct.contains(_click(fig, *old_centre))[0]
    assert ct.contains(_click(fig, *new_centre))[0]
    plt.close(fig)


def test_degenerate_curve_has_an_empty_extent():
    # A curve with no length cannot be laid out, so the label takes no room.
    fig, ax = plt.subplots()
    ct = curved_text(ax, [5.0, 5.0], [5.0, 5.0], "label", clip_on=False)
    _draw(fig)
    extent = ct.get_window_extent(fig.canvas.get_renderer())
    assert extent.width == extent.height == 0
    plt.close(fig)


def test_outline_is_cached_until_its_font_changes(monkeypatch):
    # Each segment caches its outline on its text, font, and usetex setting.
    # A redraw reuses every outline, and a change to one glyph's font rebuilds
    # that glyph alone. A broken cache key would either rebuild on every draw
    # or keep drawing the old outline. The change is to the weight: outlines
    # are in em units, so without usetex a size change leaves them identical
    # and could not show a stale one.
    builds = []
    build = _PlainGlyph._build_outline

    def counting(self, prop, text, usetex):
        builds.append(text)
        return build(self, prop, text, usetex)

    monkeypatch.setattr(_PlainGlyph, "_build_outline", counting)
    fig, ct = _flat_label("ab")
    assert builds == ["a", "b"]
    _draw(fig)
    assert builds == ["a", "b"]
    regular = ct._segments[0]._outline_units()[0]
    ct._segments[0].set_fontweight("bold")
    _draw(fig)
    assert builds == ["a", "b", "a"]
    bold = ct._segments[0]._outline_units()[0]
    assert bold.shape != regular.shape or not np.array_equal(bold, regular)
    plt.close(fig)


def test_crowding_rejects_unknown_value():
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 10)
    with pytest.raises(ValueError, match="crowding must be one of"):
        curved_text(ax, x, np.zeros_like(x), "abc", crowding="wedge")
    plt.close(fig)


def test_crowding_none_leaves_glyph_positions_unchanged():
    # The default mode must be byte-for-byte the un-widened layout, so the
    # curvature path is purely opt-in.
    fig, ax = plt.subplots()
    x = np.linspace(0, 2 * np.pi, 200)
    y = np.sin(x)
    default = curved_text(ax, x, y, "following", pos=0.5)
    explicit = curved_text(ax, x, y, "following", pos=0.5, crowding="none")
    _draw(fig)
    for a, b in zip(_anchor_xy(default), _anchor_xy(explicit)):
        assert a == pytest.approx(b)
    for a, b in zip(default._segments, explicit._segments):
        assert (_rotation_deg(default, a)
                == pytest.approx(_rotation_deg(explicit, b)))
    plt.close(fig)


def test_crowding_curvature_leaves_straight_line_unchanged():
    # A straight guide has zero curvature everywhere, so widening is a no-op and
    # the two modes must place glyphs identically.
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 1)
    x = np.linspace(0, 10, 100)
    y = np.full_like(x, 0.5)
    flat = curved_text(ax, x, y, "straight", pos=0.5, crowding="none")
    bent = curved_text(ax, x, y, "straight", pos=0.5, crowding="curvature")
    _draw(fig)
    for a, b in zip(_anchor_xy(flat), _anchor_xy(bent)):
        assert a[0] == pytest.approx(b[0])
    plt.close(fig)


def _end_to_end(ct):
    a = _anchor_xy(ct)
    return np.hypot(a[-1, 0] - a[0, 0], a[-1, 1] - a[0, 1])


def test_crowding_curvature_spreads_glyphs_on_a_tight_bend():
    # On a bend tight enough to crowd the letters (a small displayed radius next
    # to a large font), the curvature mode widens advances past the deadband, so
    # the label spans a longer stretch of curve: its first and last glyph sit
    # farther apart than in the un-widened layout.
    fig, ax = plt.subplots()
    ax.set_aspect("equal")
    ax.set_xlim(-10, 10)
    ax.set_ylim(-2, 10)
    th = np.linspace(np.pi, 0.0, 300)
    x, y = np.cos(th), np.sin(th)
    flat = curved_text(ax, x, y, "concave", pos=0.5, fontsize=26,
                       crowding="none")
    bent = curved_text(ax, x, y, "concave", pos=0.5, fontsize=26,
                       crowding="curvature")
    _draw(fig)
    assert _end_to_end(bent) > _end_to_end(flat)
    plt.close(fig)


def test_crowding_curvature_is_negligible_on_a_gentle_bend():
    # The deadband must keep a gentle bend (where the letters are not actually
    # crowded) essentially unchanged, so the correction does not spread text
    # that has no overlap to fix.
    fig, ax = plt.subplots()
    ax.set_aspect("equal")
    ax.set_xlim(-1.3, 1.3)
    ax.set_ylim(-0.1, 1.3)
    th = np.linspace(np.pi * 0.95, np.pi * 0.05, 400)
    x, y = np.cos(th), np.sin(th)
    flat = curved_text(ax, x, y, "Following Curve", pos=0.5, fontsize=14,
                       crowding="none")
    bent = curved_text(ax, x, y, "Following Curve", pos=0.5, fontsize=14,
                       crowding="curvature")
    _draw(fig)
    assert _end_to_end(bent) == pytest.approx(_end_to_end(flat), rel=0.01)
    plt.close(fig)


def _flat_label(text, fontsize=16, **kwargs):
    """Draw ``text`` centred on a flat line; return the figure and the label."""
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    # Under the text.usetex rcParam the tick labels would be usetex too, and
    # Agg rasterizes those through dvipng, which curved-text itself never needs.
    ax.set_axis_off()
    x = np.linspace(0, 10, 100)
    ct = curved_text(ax, x, np.full_like(x, 5.0), text, pos=0.5,
                     anchor="center", fontsize=fontsize, **kwargs)
    _draw(fig)
    return fig, ct


def _ink(ct, renderer, char):
    """Extents of the drawn outline of the plain glyph for ``char``."""
    seg = next(s for s in ct._segments
               if isinstance(s, _PlainGlyph) and s._char == char)
    return _path(ct, seg, renderer).get_extents()


@needs_latex
def test_usetex_outline_matches_measured_design_at_any_size():
    # TeX fonts change design with size, and matplotlib measures a usetex
    # advance at the label's own size. Laying the outline out at a fixed size
    # instead draws a different design than the one measured: thinner letters
    # with loose tracking on small labels. With both at the label size, the
    # ink-to-advance ratio is the same at every size.
    ratios = []
    for fontsize in (8, 30):
        fig, ct = _flat_label("m", fontsize=fontsize, usetex=True)
        seg = ct._segments[0]
        ink = _path(ct, seg, fig.canvas.get_renderer()).get_extents()
        ratios.append(ink.width / _place_of(ct, seg).width_px)
        plt.close(fig)
    assert ratios[0] == pytest.approx(ratios[1], rel=0.02)


@needs_latex
@pytest.mark.parametrize("fontsize", [8, 10, 30, 190])
def test_usetex_glyph_height_does_not_snap_to_the_pixel_grid(fontsize):
    # FreeType hints usetex glyphs on the converter's pixel grid. With a
    # 10-pixel em at 10 pt, the x-height snaps from 0.44 em to 0.50 em. With
    # the em spanning at least 100 pixels, the ink of "x" is as tall as the
    # height TeX gives it, which is the font's x-height at that size. At 190 pt
    # the exact DPI is 37.9, which FreeType would truncate to 37 and shrink the
    # glyph 2.8%, unless the DPI is a whole number.
    fig, ct = _flat_label("x", fontsize=fontsize, usetex=True)
    renderer = fig.canvas.get_renderer()
    ink = _ink(ct, renderer, "x")
    _, height, depth = TexManager().get_text_width_height_descent("x", fontsize)
    assert ink.height / renderer.points_to_pixels(fontsize) == pytest.approx(
        (height - depth) / fontsize, rel=0.015)
    plt.close(fig)


@needs_latex
@pytest.mark.parametrize("ws", [" ", "\t"])
def test_usetex_whitespace_advances_by_interword_space(ws):
    # matplotlib's DVI reader sizes its output from the glyphs and rules TeX
    # sets, so bare glue would advance zero and words would run together. TeX
    # reads a tab as a space, and its interword space is about a third of an em.
    fig, ct = _flat_label(f"a{ws}b", usetex=True)
    em_px = fig.canvas.get_renderer().points_to_pixels(16)
    assert _place_of(ct, ct._segments[1]).width_px == pytest.approx(em_px / 3, rel=0.1)
    plt.close(fig)


@needs_latex
def test_usetex_keyword_matches_rcparam():
    # A usetex keyword is forwarded to every segment and must select the same
    # layout, for both advance and outline, as the global rcParam. Paths are
    # read inside each label's own rcParam context, as a draw would.
    def placed(fig, ct):
        renderer = fig.canvas.get_renderer()
        paths = [_path(ct, seg, renderer) for seg in ct._segments]
        return [p.vertices for p in paths if p is not None]

    fig_kw, by_kwarg = _flat_label("ab $x$", usetex=True)
    kw_paths = placed(fig_kw, by_kwarg)
    with mpl.rc_context({"text.usetex": True}):
        fig_rc, by_rc = _flat_label("ab $x$")
        rc_paths = placed(fig_rc, by_rc)
    # "a", "b", and "$x$" draw; the space does not.
    assert len(kw_paths) == len(rc_paths) == 3
    for kw, rc in zip(kw_paths, rc_paths):
        np.testing.assert_allclose(kw, rc)
    plt.close(fig_kw)
    plt.close(fig_rc)


def test_container_set_usetex_is_rejected_without_moving_the_label():
    # The usetex setting is fixed when the segments are built. Calling
    # set_usetex on the container afterwards must fail without changing the
    # valign lines or glyphs.
    fig, ct = _flat_label("nnnn", fontsize=30, valign="ascender")
    renderer = fig.canvas.get_renderer()
    before = [_path(ct, seg, renderer).vertices for seg in ct._segments]
    with pytest.raises(ValueError, match="usetex is fixed at construction"):
        ct.set_usetex(True)
    assert not ct.get_usetex()
    _draw(fig)
    after = [_path(ct, seg, renderer).vertices for seg in ct._segments]
    for b, a in zip(before, after):
        np.testing.assert_allclose(a, b)
    plt.close(fig)


@needs_latex
def test_usetex_plain_text_is_literal():
    # A plain glyph is one literal character, so every TeX markup character
    # must advance and draw instead of vanishing as a comment or stopping the
    # LaTeX run. The label holds a single "$", so it stays plain text. A
    # dollar sign drawn from a fixed-size layout came out about a third of its
    # height, so its ink is also checked against a plain "S".
    fig, ct = _flat_label("S" + _TEX_MARKUP, usetex=True)
    for seg in ct._segments:
        assert _place_of(ct, seg).width_px > 0, seg._char
        assert len(seg._outline_units()[0]) > 0, seg._char
    renderer = fig.canvas.get_renderer()
    dollar, s = _ink(ct, renderer, "$"), _ink(ct, renderer, "S")
    assert dollar.height == pytest.approx(s.height, rel=0.25)
    plt.close(fig)


@needs_latex
@pytest.mark.parametrize("char, ot1_twin", [("<", "!"), (">", "?")])
def test_usetex_relation_sign_is_not_ot1_punctuation(char, ot1_twin):
    # In TeX's default OT1 encoding "<" and ">" typeset as an inverted "!" and
    # "?", as narrow as their twins; escaped, they are full-width relation signs.
    fig, ct = _flat_label(char + ot1_twin, usetex=True)
    sign, twin = ct._segments
    assert (_place_of(ct, sign).width_px
            > 1.3 * _place_of(ct, twin).width_px)
    plt.close(fig)


@needs_latex
def test_usetex_bar_is_not_ot1_dash():
    # In OT1 "|" typesets as an em dash, which is wide and flat; the escaped
    # \textbar is a tall vertical bar.
    fig, ct = _flat_label("|", usetex=True)
    ink = _ink(ct, fig.canvas.get_renderer(), "|")
    assert ink.height > 2 * ink.width
    plt.close(fig)


@needs_latex
def test_usetex_plain_run_is_typeset_in_one_latex_pass(monkeypatch, tmp_path):
    # LaTeX typesets each plain run once, not once per distinct character.
    # Figure layout must not measure the glyphs one at a time either, so saving
    # with a tight bounding box asks LaTeX for nothing more, even for an
    # unclipped label, whose glyphs layout would otherwise measure. What remains
    # does not grow with the label: the run, the "lp" line box, and the "()gy"
    # font lines the default valign reads. The container's own text, a single
    # space, is not measured either. The run cache is emptied first, so the
    # run is asked for here.
    _core._tex_run_cache.clear()
    _core._tex_batch_history.clear()
    sources = set()
    make_dvi = TexManager.make_dvi

    def recording(*args):
        sources.add(args[-2])
        if inspect.ismethod(make_dvi):  # a classmethod from matplotlib 3.6 on
            return make_dvi(*args[-2:])
        return make_dvi(*args)

    monkeypatch.setattr(TexManager, "make_dvi", recording)
    fig, _ = _flat_label("Typography AVA", usetex=True, clip_on=False)
    fig.savefig(tmp_path / "label.png", bbox_inches="tight")
    plt.close(fig)
    assert not {_tex_source(char) for char in "Typography AV"} & sources
    assert len(sources) == 3


@needs_latex
def test_usetex_batches_cold_runs_across_axes(monkeypatch):
    _core._tex_run_cache.clear()
    _core._tex_batch_history.clear()
    # The persistent cache may contain these runs from an earlier test session.
    monkeypatch.setattr(_core, "_tex_run_on_disk", lambda key: False)
    monkeypatch.setattr(_core, "_tex_batch_on_disk", lambda keys: False)
    sources = []
    make_dvi = TexManager.make_dvi

    def recording(*args):
        sources.append((args[-2], args[-1]))
        if inspect.ismethod(make_dvi):
            return make_dvi(*args[-2:])
        return make_dvi(*args)

    monkeypatch.setattr(TexManager, "make_dvi", recording)
    fig, axes = plt.subplots(1, 2)
    for ax in axes:
        ax.set_axis_off()
    labels = [("AV To", 16), ("office --- affluent", 16),
              ("  spaces  ", 16), ("AV To", 16),
              ("other size", 22), ("second size", 22)]
    for i, (chars, size) in enumerate(labels):
        curved_text(axes[i // 3], [0, 1], [0.2, 0.8], chars,
                    usetex=True, fontsize=size)
    curved_text(axes[1], [0, 1], [0, 1], "hidden run",
                usetex=True, visible=False)
    try:
        _draw(fig)
        assert _core._tex_batch_source([t for t, _ in labels[:3]]) in {
            t for t, _ in sources}
        assert _core._tex_batch_source([t for t, _ in labels[4:]]) in {
            t for t, _ in sources}
        assert not {_core._tex_run_source(t) for t, _ in labels} & {
            t for t, _ in sources}
        assert not any(_core._tex_run_source("hidden run") in t
                       for t, _ in sources)
        assert len(_core._tex_run_cache) == 5

        # A warm draw never gathers runs from peers or asks TeX for them.
        sources.clear()
        before = np.asarray(fig.canvas.buffer_rgba()).copy()
        _draw(fig)
        np.testing.assert_array_equal(fig.canvas.buffer_rgba(), before)
        assert not any(r"\mbox{" in t for t, _ in sources)

        # The same drawing without prefetching must be bit-identical.
        _core._tex_run_cache.clear()
        _core._tex_batch_history.clear()
        monkeypatch.setattr(CurvedText, "_prefetch_tex_runs",
                            lambda self, **kwargs: None)
        _draw(fig)
        np.testing.assert_array_equal(fig.canvas.buffer_rgba(), before)
    finally:
        plt.close(fig)


@needs_latex
@pytest.mark.parametrize("size", [12, 30, 72])
def test_usetex_batch_matches_individual_layouts(size):
    # Compare every metric and path exactly, including whitespace, kerning,
    # ligature suppression, a rule (underscore), and an unpairable accent.
    runs = ["AV To", "  spaces  ", "office --- affluent", "S_#%&",
            "   ", "(j) [q]", "a\tb", "caf\u00e9"]
    keys = [_core._TexRunKey(t, size, _core._tex_config()) for t in runs]
    layouts = _core._typeset_tex_batch(keys)
    for key in keys:
        alone = _core._typeset_tex_run(key.chars, key.size)
        batch = layouts.get(key)
        if alone is None:
            assert batch is None
            continue
        assert batch is not None, key
        assert batch.widths == alone.widths
        assert batch.spans == alone.spans
        assert batch.heights == alone.heights
        for (av, ac), (bv, bc) in zip(alone.outlines, batch.outlines):
            np.testing.assert_array_equal(av, bv)
            np.testing.assert_array_equal(ac, bc)


@needs_latex
def test_usetex_batch_isolates_a_bad_run(monkeypatch):
    _core._tex_run_cache.clear()
    _core._tex_batch_history.clear()
    monkeypatch.setattr(_core, "_tex_run_on_disk", lambda key: False)
    monkeypatch.setattr(_core, "_tex_batch_on_disk", lambda keys: False)
    fig, ax = plt.subplots()
    good = curved_text(ax, [0, 1], [0, 1], "valid sibling", usetex=True)
    bad = curved_text(ax, [0, 1], [0, 1], "\U0001f984", usetex=True)
    other = curved_text(ax, [0, 1], [0, 1], "another valid sibling", usetex=True)
    renderer = fig.canvas.get_renderer()
    try:
        assert good.get_window_extent(renderer).width > 0
        assert all(key in _core._tex_run_cache
                   for key in other._tex_run_keys(_core._tex_config()))
        with pytest.raises(RuntimeError):
            bad.get_window_extent(renderer)
    finally:
        plt.close(fig)


@needs_latex
def test_usetex_prefetch_reuses_existing_standalone_dvi(monkeypatch):
    _core._tex_run_cache.clear()
    _core._tex_batch_history.clear()
    text = "previously prepared run"
    key = _core._TexRunKey(text, 16.0, _core._tex_config())
    assert _core._typeset_tex_run(text, 16.0) is not None
    assert _core._tex_run_on_disk(key)

    # Even though the memory cache is empty, the individual DVI is available.
    # Record batch membership to verify it is not recompiled with novel peers.
    actual_on_disk = _core._tex_run_on_disk
    monkeypatch.setattr(_core, "_tex_run_on_disk",
                        lambda k: k == key and actual_on_disk(k))
    monkeypatch.setattr(_core, "_tex_batch_on_disk", lambda keys: False)
    batches = []
    actual = _core._typeset_tex_batch

    def recording(keys):
        batches.append(keys)
        return actual(keys)

    monkeypatch.setattr(_core, "_typeset_tex_batch", recording)
    fig, ax = plt.subplots()
    ax.set_axis_off()
    for chars in (text, "new run alpha", "new run beta"):
        curved_text(ax, [0, 1], [0, 1], chars, usetex=True, fontsize=16)
    try:
        _draw(fig)
        assert [[k.chars for k in group] for group in batches] == [
            ["new run alpha", "new run beta"]]
        assert key in _core._tex_run_cache
    finally:
        plt.close(fig)


def _record_latex_jobs(monkeypatch):
    """Record actual compiler invocations, not reads of cached DVI files."""
    jobs = []
    original = TexManager._run_checked_subprocess

    def recording(*args, **kwargs):
        command, tex = args[-2:]
        if command[0] == "latex":
            jobs.append(tex)
        if inspect.ismethod(original):
            return original(*args[-2:], **kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(TexManager, "_run_checked_subprocess", recording)
    return jobs


@needs_latex
@pytest.mark.parametrize("forget_history", [False, True])
def test_usetex_batch_dvi_reused_after_layout_eviction(monkeypatch, forget_history):
    # Six runs with room for only five reproduce the >1024-run case cheaply.
    # Unique text guarantees a cold DVI cache on the first draw.
    monkeypatch.setattr(_core, "_TEX_RUN_CACHE_SIZE", 5)
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_tex_batch_history", _core.OrderedDict())
    jobs = _record_latex_jobs(monkeypatch)
    fig, ax = plt.subplots()
    ax.set_axis_off()
    suffix = f"{uuid.uuid4().int % 10**12:012d}"
    labels = [curved_text(ax, [0, 1], [i / 6, i / 6],
                          f"run {i} {suffix}", usetex=True, fontsize=12)
              for i in range(6)]
    try:
        _draw(fig)
        assert len([source for source in jobs if suffix in source]) == 2
        before = np.asarray(fig.canvas.buffer_rgba()).copy()
        assert len(_core._tex_run_cache) == 5
        first = labels[0]._tex_run_keys(_core._tex_config())[0]
        assert first not in _core._tex_run_cache

        jobs.clear()
        if forget_history:
            # Even without the in-process index, the unchanged figure's
            # stable group must locate the original batch on disk.
            _core._tex_batch_history.clear()
        _draw(fig)
        assert not jobs
        np.testing.assert_array_equal(fig.canvas.buffer_rgba(), before)
        assert len(_core._tex_run_cache) == 5

        # The source index also recovers a run when its former batch peers
        # are no longer in the figure.
        for label in labels[1:]:
            label.remove()
        _core._tex_run_cache.clear()
        jobs.clear()
        _draw(fig)
        assert not jobs
        assert first in _core._tex_run_cache
    finally:
        plt.close(fig)


@needs_latex
@pytest.mark.parametrize("keep_undrawn", [False, True])
def test_usetex_history_does_not_evict_small_figures_working_set(monkeypatch,
                                                               keep_undrawn):
    # Three historical groups fill the entire cache individually. The new
    # figure only needs one run from each, so all of its runs fit comfortably.
    monkeypatch.setattr(_core, "_TEX_RUN_CACHE_SIZE", 4)
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_tex_batch_history", _core.OrderedDict())
    suffix = f"{uuid.uuid4().int % 10**12:012d}"
    config = _core._tex_config()
    groups = [tuple(_core._TexRunKey(f"history {i} row {j} {suffix}", 12.0, config)
                    for j in range(4)) for i in range(3)]
    for group in groups:
        _core._prefetch_tex_group(list(group))
    assert len(_core._tex_batch_history) == 3

    actual = _core._typeset_tex_batch
    recoveries = []

    def recording(keys, *, wanted=None):
        recoveries.append((tuple(keys), wanted))
        return actual(keys, wanted=wanted)

    monkeypatch.setattr(_core, "_typeset_tex_batch", recording)
    jobs = _record_latex_jobs(monkeypatch)
    fig, ax = plt.subplots()
    ax.set_axis_off()
    active = {group[0] for group in groups}
    for i, group in enumerate(groups):
        curved_text(ax, [0, 1], [i / 3, i / 3], group[0].chars,
                    usetex=True, fontsize=12)
        if keep_undrawn:
            # Visible labels with no drawable stretch must not cause their
            # historical rows to be admitted to the small working set.
            for key in group[1:]:
                curved_text(ax, [0, 0], [i / 3, i / 3], key.chars,
                            usetex=True, fontsize=12)
    try:
        _draw(fig)
        assert not any(suffix in source for source in jobs)
        assert recoveries
        assert all(wanted == active.intersection(group)
                   for group, wanted in recoveries)
        assert active <= _core._tex_run_cache.keys()
        before = np.asarray(fig.canvas.buffer_rgba()).copy()

        # Previously recovering entire historical groups evicted the live
        # runs, so every redraw rebuilt all three batches.
        recoveries.clear()
        jobs.clear()
        for _ in range(2):
            _draw(fig)
            assert not recoveries
            assert not jobs
            np.testing.assert_array_equal(fig.canvas.buffer_rgba(), before)

        # A partial recovery cannot discard the recorded membership of other
        # rows. Without a figure context, recover only the requested layout.
        for group in groups:
            assert _core._tex_batch_history[group] == frozenset(group)
        _core._tex_run_cache.clear()
        recoveries.clear()
        key = groups[0][1]
        assert _core._tex_run_layout(key.chars, key.size) is not None
        assert recoveries == [(groups[0], frozenset({key}))]
        assert set(_core._tex_run_cache) == {key}
        assert _core._tex_batch_history[groups[0]] == frozenset(groups[0])
    finally:
        plt.close(fig)


@needs_latex
def test_usetex_batch_follows_draw_order(monkeypatch):
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_tex_batch_history", _core.OrderedDict())
    jobs = _record_latex_jobs(monkeypatch)
    fig, ax = plt.subplots()
    ax.set_axis_off()
    suffix = f"{uuid.uuid4().int % 10**12:012d}"
    texts = [f"reverse {i} {suffix}" for i in range(6)]
    for i, chars in enumerate(texts):
        curved_text(ax, [0, 1], [i / 6, i / 6], chars,
                    usetex=True, fontsize=12, zorder=6 - i)
    try:
        _draw(fig)
        assert [source for source in jobs if suffix in source] == [
            _core._tex_batch_source(texts[::-1])]
        assert len(_core._tex_run_cache) == len(texts)
    finally:
        plt.close(fig)


@needs_latex
def test_usetex_interleaved_historical_batches_use_bounded_windows(monkeypatch):
    cap = 8
    monkeypatch.setattr(_core, "_TEX_RUN_CACHE_SIZE", cap)
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_tex_batch_history", _core.OrderedDict())
    suffix = f"{uuid.uuid4().int % 10**12:012d}"
    config = _core._tex_config()
    groups = [tuple(_core._TexRunKey(f"interleave {i} row {j} {suffix}", 12.0, config)
                    for j in range(cap)) for i in range(3)]
    for group in groups:
        _core._prefetch_tex_group(list(group))

    actual = _core._typeset_tex_batch
    recoveries = []

    def recording(keys, *, wanted=None):
        recoveries.append((tuple(keys), wanted))
        return actual(keys, wanted=wanted)

    monkeypatch.setattr(_core, "_typeset_tex_batch", recording)
    jobs = _record_latex_jobs(monkeypatch)
    fig, ax = plt.subplots()
    ax.set_axis_off()
    labels = []
    for i, group in enumerate(groups):
        for j, key in enumerate(group):
            labels.append(curved_text(
                ax, [0, 1], [(i * cap + j) / (3 * cap)] * 2, key.chars,
                usetex=True, fontsize=12, zorder=j * len(groups) + i + 1))
    try:
        order = sorted(labels, key=lambda label: label.get_zorder())
        for start in range(0, len(order), cap):
            window = [label._tex_run_keys(config)[0]
                      for label in order[start:start + cap]]
            for label in order[start:start + cap]:
                assert label._tex_working_set(
                    label._tex_run_keys(config), config) == window

        _draw(fig)
        assert not any(suffix in source for source in jobs)
        before = np.asarray(fig.canvas.buffer_rgba()).copy()
        for _ in range(2):
            recoveries.clear()
            jobs.clear()
            _draw(fig)
            assert not jobs
            # Three windows can each read at most three historical pages.
            # Previously every one of the 24 labels decoded all eight rows.
            assert len(recoveries) <= 9
            assert all(wanted is not None for _, wanted in recoveries)
            assert sum(len(wanted) for _, wanted in recoveries) <= len(labels)
            assert len(_core._tex_run_cache) <= cap
            np.testing.assert_array_equal(fig.canvas.buffer_rgba(), before)
    finally:
        plt.close(fig)


@needs_latex
@pytest.mark.parametrize("historical", [True, False])
def test_usetex_constrained_layout_uses_measurement_windows(monkeypatch, historical):
    # The insertion order interleaves three old batches, but zorder groups
    # their runs together. Layout visits the bbox extras in insertion order;
    # drawing visits zorder. With the wrong window, every group transition
    # evicts runs needed by the very next bounding-box measurement.
    cap = 8
    monkeypatch.setattr(_core, "_TEX_RUN_CACHE_SIZE", cap)
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_tex_batch_history", _core.OrderedDict())
    suffix = f"{uuid.uuid4().int % 10**12:012d}"
    config = _core._tex_config()
    groups = [tuple(_core._TexRunKey(f"layout {i} row {j} {suffix}", 12.0, config)
                    for j in range(cap)) for i in range(3)]
    if historical:
        for group in groups:
            _core._prefetch_tex_group(list(group))

    actual = _core._typeset_tex_batch
    recoveries = []

    def recording(keys, *, wanted=None):
        recoveries.append((tuple(keys), wanted))
        return actual(keys, wanted=wanted)

    monkeypatch.setattr(_core, "_typeset_tex_batch", recording)
    jobs = _record_latex_jobs(monkeypatch)
    fig, ax = plt.subplots(constrained_layout=True)
    ax.set_axis_off()
    labels = []
    for j in range(cap):
        for i, group in enumerate(groups):
            labels.append(curved_text(
                ax, [0.1, 0.9], [(i * cap + j) / (3 * cap)] * 2, group[j].chars,
                usetex=True, fontsize=12, clip_on=False, zorder=i * cap + j + 1))
    try:
        # Exercise the actual Matplotlib bbox traversal before drawing. The
        # three insertion-order windows need at most three old pages each.
        assert [a for a in ax.get_default_bbox_extra_artists()
                if isinstance(a, CurvedText)] == labels
        ax.get_tightbbox(fig.canvas.get_renderer())
        label_jobs = [source for source in jobs if suffix in source]
        if historical:
            assert not label_jobs
            assert len(recoveries) <= 9
            assert all(wanted is not None for _, wanted in recoveries)
            assert sum(len(wanted) for _, wanted in recoveries) <= len(labels)
        else:
            # Cold layout must still batch: one new job per insertion-order
            # window, not per label. Drawing can reuse these historical pages.
            windows = [tuple(label._tex_run_keys(config)[0]
                             for label in labels[start:start + cap])
                       for start in range(0, len(labels), cap)]
            assert label_jobs == [_core._tex_batch_source([k.chars for k in window])
                                  for window in windows]
            assert recoveries == [(window, None) for window in windows]
        assert len(_core._tex_run_cache) <= cap

        # A complete constrained-layout draw can measure artists twice before
        # drawing. Neither phase may repeatedly read other windows' rows.
        recoveries.clear()
        jobs.clear()
        _draw(fig)
        assert not any(suffix in source for source in jobs)
        before = np.asarray(fig.canvas.buffer_rgba()).copy()
        for _ in range(2):
            recoveries.clear()
            jobs.clear()
            _draw(fig)
            assert not jobs
            assert len(recoveries) <= 3 * 9
            assert all(wanted is not None for _, wanted in recoveries)
            assert sum(len(wanted) for _, wanted in recoveries) <= 3 * len(labels)
            assert len(_core._tex_run_cache) <= cap
            np.testing.assert_array_equal(fig.canvas.buffer_rgba(), before)
    finally:
        plt.close(fig)


def test_usetex_measurement_windows_exclude_nonparticipating_artists(monkeypatch):
    monkeypatch.setattr(_core, "_TEX_RUN_CACHE_SIZE", 3)
    fig, ax = plt.subplots()
    labels = []
    for i, chars in enumerate(("first", "clipped", "excluded", "second", "third")):
        label = curved_text(ax, [0, 1], [0, 1], chars, usetex=True,
                            clip_on=(chars == "clipped"), zorder=5 - i)
        if chars == "excluded":
            label.set_in_layout(False)
        labels.append(label)
    try:
        config = _core._tex_config()
        first, clipped, excluded, second, third = labels
        # Matplotlib 3.5 includes the clipped label in its bbox-extra list;
        # newer versions can omit it. In either case, in_layout=False is
        # excluded, and windows must reflect the actual native list.
        participants = [a for a in ax.get_default_bbox_extra_artists()
                        if isinstance(a, CurvedText)]
        assert participants in ([first, clipped, second, third],
                                [first, second, third])
        for i, label in enumerate(participants):
            start = i // 3 * 3
            expected = [peer._tex_run_keys(config)[0]
                        for peer in participants[start:start + 3]]
            keys = label._tex_working_set(label._tex_run_keys(config), config,
                                          measuring=True)
            assert keys == expected
        # Explicit measurements of excluded labels still batch in insertion
        # order, without measuring any peers or depending on their zorders.
        for label in (clipped, excluded):
            if label not in participants:
                keys = label._tex_working_set(label._tex_run_keys(config), config,
                                              measuring=True)
                assert [key.chars for key in keys] == ["first", "clipped", "excluded"]
    finally:
        plt.close(fig)


def test_usetex_working_windows_follow_axes_order_and_repeated_runs(monkeypatch):
    # No TeX needed to exercise planning. Axes zorder determines which
    # container draws first, labels follow their respective zorders.
    monkeypatch.setattr(_core, "_TEX_RUN_CACHE_SIZE", 3)
    fig, axes = plt.subplots(1, 2)
    axes[0].set_zorder(2)
    axes[1].set_zorder(1)
    first, second = axes[1], axes[0]
    second.set_xscale("log")
    labels = []
    for ax, chars, order in [(first, "b", 2), (first, "a", 1),
                             (first, "c", 3), (second, "d", 1),
                             (second, "a", 2), (second, "e", 3)]:
        x = [1, 2] if ax is second else [0, 1]
        labels.append(curved_text(ax, x, [0, 1], chars,
                                  usetex=True, fontsize=12, zorder=order))
    # A degenerate peer and a log-domain gap peer do not participate even
    # with visible=True.
    curved_text(second, [1, 1], [0, 0], "degenerate", usetex=True)
    curved_text(second, [-2, -1], [0, 1], "log gap", usetex=True)
    try:
        config = _core._tex_config()
        windows = [[k.chars for k in label._tex_working_set(
            label._tex_run_keys(config), config)] for label in labels]
        assert windows == [["a", "b", "c"]] * 3 + [["d", "a", "e"]] * 3
    finally:
        plt.close(fig)


def test_usetex_working_window_visits_insets_but_skips_hidden_subfigures(monkeypatch):
    monkeypatch.setattr(_core, "_TEX_RUN_CACHE_SIZE", 5)
    fig = plt.figure()
    shown, hidden = fig.subfigures(1, 2)
    ax = shown.subplots()
    inset = ax.inset_axes([0.1, 0.1, 0.5, 0.5], zorder=3)
    hidden_ax = hidden.subplots()
    hidden.set_visible(False)
    lower = curved_text(ax, [0, 1], [0, 1], "lower", usetex=True, zorder=1)
    upper = curved_text(ax, [0, 1], [0, 1], "upper", usetex=True, zorder=4)
    inner = curved_text(inset, [0, 1], [0, 1], "inner", usetex=True)
    curved_text(hidden_ax, [0, 1], [0, 1], "hidden", usetex=True)
    unknown = curved_text(ax, [0, 1], [0, 1], "unknown units", usetex=True)
    unknown._curve_floats = None  # ordinary placement must convert these
    monkeypatch.setattr(unknown, "_curve_px", lambda: pytest.fail(
        "speculation must not convert another artist's units"))
    try:
        config = _core._tex_config()
        for label in (lower, inner, upper):
            keys = label._tex_working_set(label._tex_run_keys(config), config)
            assert [key.chars for key in keys] == ["lower", "inner", "upper"]
        assert unknown._curve_floats is None
    finally:
        plt.close(fig)


@needs_latex
def test_usetex_batch_ignores_invalid_unrendered_peer(monkeypatch):
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_tex_batch_history", _core.OrderedDict())
    fig, ax = plt.subplots()
    ax.set_axis_off()
    good = curved_text(ax, [0, 1], [0, 1], "valid surrogate sibling",
                       usetex=True)
    # A degenerate curve is never drawn, even if its TeX source is invalid.
    invalid = "invalid \udcff"
    bad = curved_text(ax, [0, 0], [0, 0], invalid, usetex=True)
    try:
        renderer = fig.canvas.get_renderer()
        assert good.get_window_extent(renderer).width > 0
        _draw(fig)
        before = np.asarray(fig.canvas.buffer_rgba()).copy()
        bad.remove()
        _draw(fig)
        np.testing.assert_array_equal(fig.canvas.buffer_rgba(), before)

        # The same invalid string on a drawable curve still reports its own
        # encoding error when actually measured.
        bad = curved_text(ax, [0, 1], [0, 1], invalid, usetex=True)
        # A drawable malformed peer still cannot fail another label's
        # speculative disk lookup or batch preparation.
        _core._tex_run_cache.clear()
        _core._tex_batch_history.clear()
        suffix = f"{uuid.uuid4().int % 10**12:012d}"
        fresh = curved_text(ax, [0, 1], [1, 0], f"fresh valid {suffix}",
                            usetex=True)
        assert fresh.get_window_extent(renderer).width > 0
        with pytest.raises(UnicodeEncodeError):
            bad.get_window_extent(renderer)
    finally:
        plt.close(fig)


@needs_latex
@pytest.mark.parametrize("size", [float("nan"), float("inf")])
def test_usetex_batch_ignores_nonfinite_size_on_undrawn_peer(monkeypatch, size):
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_tex_batch_history", _core.OrderedDict())
    fig, ax = plt.subplots()
    ax.set_axis_off()
    good = curved_text(ax, [0, 1], [0, 1], "valid finite size", usetex=True)
    bad = curved_text(ax, [0, 0], [0, 0], "undrawn nonfinite size",
                      usetex=True, fontsize=size)
    try:
        renderer = fig.canvas.get_renderer()
        assert good.get_window_extent(renderer).width > 0
        _draw(fig)
        before = np.asarray(fig.canvas.buffer_rgba()).copy()
        bad.remove()
        _draw(fig)
        np.testing.assert_array_equal(fig.canvas.buffer_rgba(), before)
    finally:
        plt.close(fig)


def test_usetex_batch_history_is_bounded(monkeypatch):
    monkeypatch.setattr(_core, "_TEX_BATCH_HISTORY_SIZE", 2)
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_tex_batch_history", _core.OrderedDict())
    config = _core._tex_config()
    layout = _core._TexRunLayout((), (), (), ())
    groups = [tuple(_core._TexRunKey(f"{i}-{j}", 12, config)
                    for j in range(2)) for i in range(3)]
    for group in groups:
        _core._remember_tex_batch(group, dict.fromkeys(group, layout))
    assert list(_core._tex_batch_history) == groups[1:]
    assert list(_core._tex_batch_history.values()) == [
        frozenset(group) for group in groups[1:]]


def test_usetex_run_cache_is_bounded_and_reuses_fallback(monkeypatch):
    monkeypatch.setattr(_core, "_TEX_RUN_CACHE_SIZE", 3)
    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    called = []

    def typeset(chars, size):
        called.append((chars, size))
        return None

    monkeypatch.setattr(_core, "_typeset_tex_run", typeset)
    for chars in ["a", "b", "c", "a", "d", "a", "b"]:
        assert _core._tex_run_layout(chars, 12) is None
        assert len(_core._tex_run_cache) <= 3
    assert called == [(c, 12) for c in "abcdb"]


def test_usetex_run_prefetch_skips_custom_preamble(monkeypatch):
    fig, ax = plt.subplots()
    label = curved_text(ax, [0, 1], [0, 1], "first", usetex=True)
    curved_text(ax, [0, 1], [0, 1], "second", usetex=True)

    def unexpected(keys):
        pytest.fail("A user preamble must not be shared across runs")

    monkeypatch.setattr(_core, "_tex_run_cache", _core.OrderedDict())
    monkeypatch.setattr(_core, "_prefetch_tex_group", unexpected)
    try:
        with mpl.rc_context({"text.latex.preamble": r"\newcount\mycounter"}):
            label._prefetch_tex_runs()
    finally:
        plt.close(fig)


@needs_latex
@pytest.mark.parametrize("pair, reference", [("AV", "AB"), ("To", "Tx")])
def test_usetex_plain_glyphs_are_kerned_as_tex_sets_them(pair, reference):
    # TeX kerns "AV" and "To" within a run. The second glyph of each pair
    # starts where TeX's own layout of the pair puts it, closer than after a
    # reference letter.
    fontsize = 30

    def second_glyph_offsets(text):
        fig, ct = _flat_label(text, fontsize=fontsize, usetex=True)
        first, second = ct._segments
        converter = _tex_to_path(fontsize)
        glyphs = converter.get_glyphs_tex(
            font_manager.FontProperties(size=fontsize), text)[0]
        px_per_unit = (_px_per_unit(fig.canvas.get_renderer(), fontsize)
                       * _layout_units(converter))
        plt.close(fig)
        return (_place_of(ct, second).s_left - _place_of(ct, first).s_left,
                (glyphs[1][1] - glyphs[0][1]) * px_per_unit)

    ours, tex = second_glyph_offsets(pair)
    ours_ref, _ = second_glyph_offsets(reference)
    assert ours - ours_ref < -1.0
    assert ours == pytest.approx(tex, abs=0.01)


@needs_latex
@pytest.mark.parametrize("text", [
    "office --- affluent",  # ligature pairs, kept one glyph per character
    "S" + _TEX_MARKUP,  # "\_" sets a rule, not a glyph
    " a  b ",  # spaces at either end and in a row
    "a\tb",  # a tab is whitespace, not a character that sets nothing
])
def test_usetex_run_sets_one_item_per_character(text):
    # Each printing character of a run takes its own glyph or rule from the
    # run's one LaTeX pass, and each space one interword space.
    fig, ct = _flat_label(text, usetex=True)
    em_px = fig.canvas.get_renderer().points_to_pixels(16)
    for seg in ct._segments:
        assert seg._run_layout() is not None
        width = _place_of(ct, seg).width_px
        assert width > 0, seg._char
        if seg._char.isspace():
            assert width == pytest.approx(em_px / 3, rel=0.1)
        else:
            assert len(seg._outline_units()[0]) > 0, seg._char
    plt.close(fig)


@needs_latex
def test_usetex_long_run_stays_on_one_line():
    # LaTeX sets text in a paragraph a few inches wide, so a long run would
    # break onto a second line and its items would interleave along the run.
    # Kept on one line, every character starts after the one before it.
    fig, ct = _flat_label("wavy line " * 30, fontsize=72, usetex=True)
    lefts = [_place_of(ct, seg).s_left for seg in ct._segments]
    assert ct._segments[0]._run_layout() is not None
    assert all(a < b for a, b in zip(lefts, lefts[1:]))
    plt.close(fig)


@needs_latex
@pytest.mark.parametrize("text", [
    # In the default OT1 encoding "\u00e9" sets an accent and a letter, two
    # items for one character.
    "caf\u00e9",
    # A soft hyphen sets nothing, so with "\u00e9" the counts would agree and
    # every item after them would pair with the wrong character.
    "caf\u00e9\u00adx",
])
def test_usetex_run_that_cannot_be_paired_is_typeset_per_character(text):
    # A run whose items cannot be paired with its characters is typeset one
    # character at a time, and its characters still advance in order.
    fig, ct = _flat_label(text, usetex=True)
    lefts = [_place_of(ct, seg).s_left for seg in ct._segments]
    assert all(seg._run_layout() is None for seg in ct._segments)
    assert all(_place_of(ct, seg).width_px > 0 for seg in ct._segments
               if seg._char.isalpha())
    assert lefts == sorted(lefts)
    assert len(_ink(ct, fig.canvas.get_renderer(), "\u00e9").bounds) == 4
    plt.close(fig)


@needs_latex
def test_usetex_run_glyph_height_matches_matplotlib_measuring_it_alone():
    # A glyph's height sizes its crowding gap and the box casing. Taken from
    # its run, it is within a fraction of a pixel of the height matplotlib gives
    # the character typeset on its own: the "lp" line box, or a taller
    # character's own box, which the run stands in for with the glyph's ink.
    fontsize = 26
    fig, ct = _flat_label("an (q) [j]", fontsize=fontsize, usetex=True)
    renderer = fig.canvas.get_renderer()
    for seg in ct._segments:
        alone = ct.axes.text(0, 0, _tex_source(seg._char), usetex=True,
                             fontsize=fontsize)
        expected = alone.get_window_extent(renderer).height
        assert seg._size_px(renderer)[1] == pytest.approx(expected, abs=0.5), (
            seg._char)
    plt.close(fig)


@needs_latex
@pytest.mark.parametrize("after, tex_files", [
    pytest.param({"font.family": "monospace"}, ("cmtt12.pfb",), id="family"),
    pytest.param({"font.family": "serif", "font.serif": ["Times"]},
                 ("mathptmx.sty", "utmr8a.pfb"), id="serif-list"),
])
def test_usetex_run_follows_the_font_when_rcparams_change(after, tex_files):
    if not _has_tex_files(*tex_files):
        pytest.skip(f"needs {', '.join(tex_files)}")
    # A run is typeset again when any rcParam matplotlib writes the LaTeX
    # preamble from changes: the family, or the font list it picks a family's
    # font from. A new label then
    # matches the character typeset alone under the new rcParams, and so does
    # a label drawn before the change and redrawn after it, whose outline must
    # come from the same pass as its width.
    with mpl.rc_context({"font.family": "serif"}):
        fig_before, drawn_before = _flat_label("ww", fontsize=30, usetex=True)
    with mpl.rc_context(after):
        _draw(fig_before)
        fig, drawn_after = _flat_label("ww", fontsize=30, usetex=True)
        alone = drawn_after.axes.text(0, 0, "w", usetex=True, fontsize=30)
        expected = alone.get_window_extent(fig.canvas.get_renderer()).width
        for label in (drawn_before, drawn_after):
            seg = label._segments[0]
            assert (_place_of(label, seg).width_px
                    == pytest.approx(expected, abs=0.5))
        np.testing.assert_allclose(drawn_before._segments[0]._outline_units()[0],
                                   drawn_after._segments[0]._outline_units()[0])
    plt.close(fig_before)
    plt.close(fig)


@functools.cache
def _has_tex_files(*names):
    """Whether kpsewhich finds every one of the TeX files ``names``. Called from
    inside tests, so collecting the module never runs kpsewhich."""
    found = subprocess.run(["kpsewhich", *names], capture_output=True,
                           text=True).stdout.splitlines()
    return len([path for path in found if path]) == len(names)


# Usetex font setups, each with the TeX files its package draws from.
_TEX_FONT_CASES = [
    pytest.param({}, (), id="computer-modern"),
    pytest.param({"font.family": "monospace"}, ("cmtt12.pfb",), id="typewriter"),
    pytest.param(
        {"text.latex.preamble": r"\usepackage[T1]{fontenc}\usepackage{lmodern}"},
        ("lmodern.sty", "lmss17.pfb"), id="latin-modern"),
    pytest.param(
        {"text.latex.preamble": r"\usepackage{times}", "font.family": "serif"},
        ("times.sty", "utmr8a.pfb"), id="times"),
    pytest.param(
        {"text.latex.preamble": r"\usepackage[scaled=0.92]{helvet}"},
        ("helvet.sty", "uhvr8a.pfb"), id="helvetica-scaled"),
]


@needs_latex
@pytest.mark.parametrize("rc, tex_files", _TEX_FONT_CASES)
@pytest.mark.parametrize("valign", ["center", "ascender", "descender"])
def test_usetex_valign_follows_the_drawn_font(valign, rc, tex_files):
    if tex_files and not _has_tex_files(*tex_files):
        pytest.skip(f"needs {', '.join(tex_files)}")
    # Under usetex the text is drawn in a TeX font chosen by the preamble, so the
    # valign lines must come from that font as LaTeX draws it. TeX sizes the box
    # of "()gy" from the font's metrics, and its ink reaches within 0.02 em of
    # that box, so on a flat curve the label straddles the curve under "center"
    # and touches it at the top or bottom under "ascender" or "descender". The
    # cases catch the ways a datum can miss the drawn font: the matplotlib font
    # (DejaVu Sans, off by 0.18 em at the ascender), the font file's bounding
    # box (Latin Modern's is 0.4 em taller than its letters), a font the
    # preamble loads scaled (Helvetica at 0.92), and parentheses alone as the
    # probe (typewriter "g" and "y" hang 0.14 em below them).
    with mpl.rc_context(rc):
        fig, ct = _flat_label("()gy", fontsize=30, usetex=True, valign=valign)
        renderer = fig.canvas.get_renderer()
        ink = [_path(ct, seg, renderer).get_extents() for seg in ct._segments]
    top = max(e.y1 for e in ink)
    bottom = min(e.y0 for e in ink)
    edge = {"center": (top + bottom) / 2.0, "ascender": top,
            "descender": bottom}[valign]
    curve_y = ct.axes.transData.transform((5.0, 5.0))[1]
    em_px = renderer.points_to_pixels(30)
    assert edge == pytest.approx(curve_y, abs=0.03 * em_px)
    plt.close(fig)


@needs_latex
@pytest.mark.parametrize("valign", ["baseline", "center", "ascender", "descender"])
def test_usetex_box_centres_on_the_ink_under_every_valign(valign):
    # The casing follows the label's "center" line whichever line rides the
    # curve, so it must take that line from the same drawn font as the label.
    # Under usetex the centre line lies midway between the top and bottom of
    # "()gy"; the matplotlib font's centre line sits 0.1 em higher.
    fig, ct = _flat_label("()gy", fontsize=30, usetex=True, valign=valign,
                          box=True)
    renderer = fig.canvas.get_renderer()
    ink = [_path(ct, seg, renderer).get_extents() for seg in ct._segments]
    ink_mid = (max(e.y1 for e in ink) + min(e.y0 for e in ink)) / 2.0
    casing = np.column_stack([ct._box.get_xdata(), ct._box.get_ydata()])
    casing_y = ct.axes.transData.transform(casing)[:, 1]
    em_px = renderer.points_to_pixels(30)
    assert casing_y == pytest.approx(ink_mid, abs=0.025 * em_px)
    plt.close(fig)



def _outline(ct, fig):
    """Every placed glyph outline of a drawn label, stacked, in display pixels."""
    renderer = fig.canvas.get_renderer()
    paths = [_path(ct, s, renderer) for s in ct._segments]
    return np.vstack([path.vertices for path in paths if path is not None])


def _sine():
    x = np.linspace(0, 2 * np.pi, 300)
    return x, np.sin(x)


def test_upright_label_on_reversed_arrays_matches_the_forward_label():
    x, y = _sine()
    fig, ax = plt.subplots()
    forward = curved_text(ax, x, y, "reads right", offset=6)
    reversed_up = curved_text(ax, x[::-1], y[::-1], "reads right", offset=6,
                              upright=True)
    _draw(fig)
    assert np.allclose(_outline(forward, fig), _outline(reversed_up, fig),
                       atol=1e-6)
    plt.close(fig)


def test_default_leaves_a_leftward_label_upside_down():
    x, y = _sine()
    fig, ax = plt.subplots()
    plain = curved_text(ax, x[::-1], y[::-1], "reads left", offset=6)
    off = curved_text(ax, x[::-1], y[::-1], "reads left", offset=6,
                      upright=False)
    _draw(fig)
    assert np.array_equal(_outline(plain, fig), _outline(off, fig))
    angle = _rotation_deg(plain, plain._segments[0])
    assert abs(angle) > 90
    plt.close(fig)


def test_upright_follows_an_inverted_axis_and_back():
    x, y = _sine()
    fig, ax = plt.subplots()
    ct = curved_text(ax, x, y, "reads right", upright=True)

    def angles():
        _draw(fig)
        return [_rotation_deg(ct, s) for s in ct._segments]

    assert all(abs(a) < 90 for a in angles())
    ax.invert_xaxis()
    assert all(abs(a) < 90 for a in angles())
    ax.invert_xaxis()
    assert all(abs(a) < 90 for a in angles())
    plt.close(fig)


def test_upright_false_still_flips_with_an_inverted_axis():
    x, y = _sine()
    fig, ax = plt.subplots()
    ct = curved_text(ax, x, y, "reads left")
    ax.invert_xaxis()
    _draw(fig)
    assert all(abs(_rotation_deg(ct, s)) > 90 for s in ct._segments)
    plt.close(fig)


@pytest.mark.parametrize("anchor, mirror", [("start", "end"), ("end", "start"),
                                            ("center", "center")])
def test_upright_keeps_the_interval_of_the_curve(anchor, mirror):
    # The flipped label covers the same stretch of curve: reversed arrays with
    # pos p and an anchor are the forward curve with pos 1 - p and the mirror
    # anchor, so a label never moves along the curve or overruns an end that it
    # did not overrun before.
    x, y = _sine()
    fig, ax = plt.subplots()
    flipped = curved_text(ax, x[::-1], y[::-1], "interval", pos=0.2,
                          anchor=anchor, upright=True)
    forward = curved_text(ax, x, y, "interval", pos=0.8, anchor=mirror)
    _draw(fig)
    assert np.allclose(_outline(flipped, fig), _outline(forward, fig),
                       atol=1e-6)
    plt.close(fig)


def test_upright_offset_is_toward_the_tops_of_the_letters():
    x = np.linspace(0, 10, 50)
    y = np.full_like(x, 0.5)
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 1)
    bare = curved_text(ax, x[::-1], y[::-1], "above", upright=True)
    lifted = curved_text(ax, x[::-1], y[::-1], "above", upright=True, offset=10)
    _draw(fig)
    assert _outline(lifted, fig)[:, 1].mean() > _outline(bare, fig)[:, 1].mean()
    plt.close(fig)


def test_upright_decides_by_the_chord_across_the_label_not_the_anchor_tangent():
    # The curve steps back for half a unit at the anchor, so the tangent there
    # points left, but the label spans several units of rightward curve, so its
    # chord reads right and it is left as it is.
    x = np.array([0.0, 4.0, 3.5, 10.0])
    y = np.array([0.0, 0.2, 0.4, 0.6])
    fig, ax = plt.subplots()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 1)
    pos = 4.25 / 11.0
    up = curved_text(ax, x, y, "a long label across a step back", pos=pos,
                     upright=True)
    plain = curved_text(ax, x, y, "a long label across a step back", pos=pos)
    _draw(fig)
    assert np.array_equal(_outline(up, fig), _outline(plain, fig))
    # A label short enough to lie within the step back does read leftward.
    short_up = curved_text(ax, x, y, "i", pos=pos, upright=True)
    short = curved_text(ax, x, y, "i", pos=pos)
    _draw(fig)
    assert not np.allclose(_outline(short_up, fig), _outline(short, fig))
    plt.close(fig)


@pytest.mark.parametrize("direction, flips", [(1.0, False), (-1.0, True)])
def test_upright_reads_a_vertical_curve_from_bottom_to_top(direction, flips):
    y = np.linspace(0, 1, 50)
    y = y if direction > 0 else y[::-1]
    x = np.full_like(y, 0.5)
    fig, ax = plt.subplots()
    plain = curved_text(ax, x, y, "vertical")
    up = curved_text(ax, x, y, "vertical", upright=True)
    _draw(fig)
    assert np.allclose(_outline(plain, fig), _outline(up, fig)) == (not flips)
    assert all(_rotation_deg(up, s) == pytest.approx(90) for s in up._segments)
    plt.close(fig)


def test_upright_works_with_box_valign_math_and_crowding():
    x, y = _sine()
    fig, ax = plt.subplots()
    kwargs = dict(box=True, valign="baseline", crowding="curvature", offset=4)
    forward = curved_text(ax, x, y, r"sum $\sqrt{x}$ here", **kwargs)
    flipped = curved_text(ax, x[::-1], y[::-1], r"sum $\sqrt{x}$ here",
                          upright=True, **kwargs)
    _draw(fig)
    assert np.allclose(_outline(forward, fig), _outline(flipped, fig),
                       atol=1e-6)
    assert np.allclose(forward._box.get_xydata(), flipped._box.get_xydata(),
                       atol=1e-6)
    plt.close(fig)


def test_upright_flips_the_stretch_that_holds_the_anchor():
    x, y = _sine()
    x, y = x[::-1].copy(), y[::-1].copy()
    y[150] = np.nan
    fig, ax = plt.subplots()
    ct = curved_text(ax, x, y, "gap", pos=0.25, upright=True)
    _draw(fig)
    assert all(abs(_rotation_deg(ct, s)) < 90 for s in ct._segments)
    plt.close(fig)


@pytest.mark.parametrize("direction", [1.0, -1.0])
def test_upright_on_a_closed_curve_uses_the_anchor_tangent(direction):
    # A label that covers the whole circle has a chord of no length, so the
    # tangent at the anchor decides. The circle starts at the top: clockwise
    # (direction 1) it moves right there and left at the bottom, and
    # counterclockwise it is the other way round.
    t = np.linspace(0, 2 * np.pi, 400) * direction
    points = np.column_stack([np.sin(t), np.cos(t)])
    frame = _core._CurveFrame(points[:, 0], points[:, 1])
    length = frame.length
    assert _core._reads_leftward(frame, 0.0, 0.0, length) is (direction < 0)
    assert _core._reads_leftward(frame, length / 2, 0.5, length) is (
        direction > 0)


@pytest.mark.parametrize("bad", [1, "yes", None, 0.5])
def test_upright_must_be_a_bool(bad):
    x, y = _sine()
    fig, ax = plt.subplots()
    with pytest.raises(TypeError, match="upright"):
        curved_text(ax, x, y, "text", upright=bad)
    assert not ax.artists and not ax.texts
    plt.close(fig)


def test_upright_accepts_a_numpy_bool():
    x, y = _sine()
    fig, ax = plt.subplots()
    ct = curved_text(ax, x[::-1], y[::-1], "np", upright=np.bool_(True))
    _draw(fig)
    assert all(abs(_rotation_deg(ct, s)) < 90 for s in ct._segments)
    plt.close(fig)


# Tight bends: a label on the inside of a bend tighter than its ink.
_FOLD_LABEL = r"flux $\sqrt{\frac{a^2+b^2}{c^2}}\,\sum_{i=1}^{n} x_i$ out"


def _valley(R, *, flip=False):
    """A figure and axes with one data unit per point and the curve
    ``y = sqrt(x**2 + R**2)``, whose radius of curvature at its vertex is R
    points. With ``flip`` the curve is mirrored to a peak, ``y = -sqrt(...)``."""
    fig = plt.figure(figsize=(3.4, 2.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-122.4, 122.4)
    sign = -1.0 if flip else 1.0
    lo, hi = R - 43.2, R + 129.6
    ax.set_ylim(*sorted((sign * lo, sign * hi)))
    ax.set_aspect("equal")
    x = np.linspace(-245, 245, 4001)
    y = sign * np.sqrt(x ** 2 + R ** 2)
    ax.plot(x, y)
    return fig, ax, x, y


def _reversed_rule_steps(ct, renderer):
    """Steps along horizontal outline edges (fraction bars, radical overlines)
    of the math runs whose placed displacement runs backwards along the ridden
    path's tangent, and the number of such steps."""
    reversed_steps = rule_steps = 0
    for seg in _math_runs(ct):
        flat, codes = seg._outline_units()
        place = _place_of(ct, seg)
        placed = seg._placed_path(renderer, place)
        ppu = _px_per_unit(renderer, seg.get_fontsize())
        for i in range(1, len(codes)):
            if codes[i] != Path.LINETO:
                continue
            du = flat[i, 0] - flat[i - 1, 0]
            if abs(flat[i, 1] - flat[i - 1, 1]) > 1e-9 or abs(du) < 1e-9:
                continue
            rule_steps += 1
            s = place.s_left + 0.5 * (flat[i, 0] + flat[i - 1, 0]) * ppu
            _, _, angle = place.frame.points_and_angles(s)
            d = placed.vertices[i] - placed.vertices[i - 1]
            if np.sign(du) * (d[0] * np.cos(angle) + d[1] * np.sin(angle)) < 0:
                reversed_steps += 1
    assert rule_steps > 0, "the label has no rule to measure"
    return reversed_steps, rule_steps


def _height_violations(ct, renderer, tolerance_px=1.0):
    """Math outline points that sit closer to the ridden path than their own
    height above it. A bend keeps every point exactly its height away from the
    path, so a point closer than that has passed the center of curvature. The
    path is measured at its vertices, a link apart, so a point can sit up to
    about a pixel closer to a link than to the vertices: ``tolerance_px``."""
    violations = total = 0
    for seg in _math_runs(ct):
        flat, _ = seg._outline_units()
        place = _place_of(ct, seg)
        placed = seg._placed_path(renderer, place).vertices
        ppu = _px_per_unit(renderer, seg.get_fontsize())
        height = np.abs(flat[:, 1] - place.datum) * ppu
        fx, fy = place.frame._xf, place.frame._yf
        for chunk in np.array_split(np.arange(len(placed)),
                                    max(1, len(placed) // 500)):
            gap = np.sqrt(np.min((placed[chunk, 0, None] - fx) ** 2
                                 + (placed[chunk, 1, None] - fy) ** 2, axis=1))
            violations += int(np.sum(gap < height[chunk] - tolerance_px))
        total += len(placed)
    assert total > 0, "the label has no math outline to measure"
    return violations, total


def _glyph_centers_x(ct, renderer):
    """The mean x of each drawn plain glyph's placed outline, in order."""
    xs = []
    for seg in ct._segments:
        path = _path(ct, seg, renderer)
        if path is not None:
            xs.append(float(path.vertices[:, 0].mean()))
    return np.array(xs)


@pytest.mark.parametrize("R", [15, 5])
def test_math_run_does_not_fold_in_a_tight_valley(R):
    # On the inside of a bend tighter than the expression is tall, the map
    # from an outline point to the curve reverses and mirrors the ink. Rule
    # steps (a fraction bar, a radical's overline) must keep advancing, and
    # every point must sit its own height from the path it rides.
    fig, ax, x, y = _valley(R)
    ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=20)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    assert _reversed_rule_steps(ct, renderer)[0] == 0
    assert _height_violations(ct, renderer)[0] == 0
    plt.close(fig)


@pytest.mark.parametrize("R", [15, 5])
def test_offset_label_keeps_its_letters_in_order(R):
    # An offset toward the inside of a bend larger than the bend's radius lays
    # the label along a parallel curve that runs backwards for a stretch, so
    # letters overlap or change order.
    fig, ax, x, y = _valley(R)
    ct = curved_text(ax, x, y, "Temperature", fontsize=20, offset=20)
    _draw(fig)
    centers = _glyph_centers_x(ct, fig.canvas.get_renderer())
    assert np.all(np.diff(centers) > 0)
    plt.close(fig)


@pytest.mark.parametrize("R", [15, 5])
def test_offset_path_never_runs_backwards(R):
    fig, ax, x, y = _valley(R)
    ct = curved_text(ax, x, y, "Temperature", fontsize=20, offset=20)
    _draw(fig)
    frame = _place_of(ct, ct._segments[0]).frame
    assert np.all(np.diff(frame._xf) >= -1e-6)
    plt.close(fig)


def _chord_curvature(ct, renderer, span_px=8.0):
    """The largest chord-scale curvature, in radians per pixel, of the path
    the label rides across the span it covers."""
    first = _place_of(ct, ct._segments[0])
    last = _place_of(ct, ct._segments[-1])
    frame = first.frame
    s = np.linspace(first.s_left, last.s_left + last.width_px, 200)
    return float(np.max(np.abs(frame.curvature(s, span_px))))


def _distance_to_polyline(points, polyline):
    """The distance from each of ``points`` to the polyline, both in pixels."""
    a, b = polyline[:-1], polyline[1:]
    ab = b - a
    t = np.clip(((points[:, None, :] - a) * ab).sum(axis=2)
                / (ab ** 2).sum(axis=1), 0.0, 1.0)
    nearest = a + t[..., None] * ab
    return np.sqrt(((points[:, None, :] - nearest) ** 2).sum(axis=2)).min(axis=1)


def _corner_axes():
    """Axes with one data unit per point, holding a right-angle V from
    (-100, 100) down to (0, 0) and up to (100, 100)."""
    fig = plt.figure(figsize=(3.4, 2.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-122.4, 122.4)
    ax.set_ylim(-20, 100)
    ax.set_aspect("equal")
    return fig, ax, np.array([-100.0, 0.0, 100.0]), np.array([100.0, 0.0, 100.0])


@pytest.mark.parametrize("R", [120, 400])
def test_a_gentle_bend_is_drawn_as_it_is_without_rounding(R):
    # The rounding returns the curve itself where no bend is tighter than the
    # ink, so a label on a gentle bend is placed exactly as without it.
    outlines = []
    for min_radius in ("auto", None):
        fig, ax, x, y = _valley(R)
        ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=20,
                         min_radius=min_radius)
        _draw(fig)
        outlines.append(_outline(ct, fig))
        plt.close(fig)
    np.testing.assert_array_equal(*outlines)


def test_a_straight_line_and_a_sine_are_drawn_as_they_were():
    x, y = _sine()
    outlines = []
    for min_radius in ("auto", None):
        fig, ax = plt.subplots()
        wave = curved_text(ax, x, y, "a sine wave", min_radius=min_radius)
        line = curved_text(ax, x, np.zeros_like(x), "flat",
                           min_radius=min_radius)
        _draw(fig)
        outlines.append(np.vstack([_outline(wave, fig), _outline(line, fig)]))
        plt.close(fig)
    np.testing.assert_array_equal(*outlines)


@pytest.mark.parametrize("offset", [20, 0, -20])
def test_the_ridden_path_respects_an_explicit_minimum_radius(offset):
    # With the offset toward and away from the center of the bend, the path the
    # label rides, not the curve it was given, has at least the radius asked.
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, "Temperature", fontsize=20, offset=offset,
                     min_radius=30)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    radius_px = 30 * renderer.points_to_pixels(1.0)
    assert _chord_curvature(ct, renderer) <= 1.15 / radius_px
    plt.close(fig)


def test_the_rounded_path_has_no_sharp_corner_and_no_gap():
    # The corner of a polyline turns by 90 degrees at one vertex. Rounded to
    # radius r and sampled every step, the path turns by about step / r at each
    # vertex and the vertices are one step apart.
    fig, ax, x, y = _corner_axes()
    ct = curved_text(ax, x, y, "corner label here", fontsize=12, min_radius=30)
    _draw(fig)
    frame = _place_of(ct, ct._segments[0]).frame
    radius_px = 30 * fig.canvas.get_renderer().points_to_pixels(1.0)
    step = max(radius_px * _core._ROUND_STEP, _core._ROUND_MIN_STEP_PX)
    links = np.column_stack([np.diff(frame._xf), np.diff(frame._yf)])
    # The factor 2 is slack for the sampling not landing on the arc's ends.
    assert np.hypot(*links.T).max() <= 2.0 * step
    heading = np.arctan2(links[:, 1], links[:, 0])
    turns = np.abs(np.angle(np.exp(1j * np.diff(heading))))
    assert turns.max() <= 2.0 * step / radius_px
    plt.close(fig)


def test_a_right_angle_corner_leaves_the_curve_by_the_fillet_bound():
    # A ball of radius r in a right-angle corner replaces the corner by an
    # arc. Points farther from the corner than the fillet reaches are the
    # curve's own.
    fig, ax, x, y = _corner_axes()
    ct = curved_text(ax, x, y, "corner label here", fontsize=12, min_radius=30)
    _draw(fig)
    pt = fig.canvas.get_renderer().points_to_pixels(1.0)
    frame = _place_of(ct, ct._segments[0]).frame
    polyline = ax.transData.transform(np.column_stack([x, y]))
    # The frame runs on past the ends of the curve along their tangents.
    points = np.column_stack([frame._xf, frame._yf])
    points = points[(points[:, 0] >= polyline[0, 0])
                    & (points[:, 0] <= polyline[-1, 0])]
    gap = _distance_to_polyline(points, polyline)
    # The arc's middle lies (sqrt(2) - 1) * r from the corner along the
    # bisector, which is (1 - 1 / sqrt(2)) * r from either arm.
    fillet = (1.0 - 1.0 / np.sqrt(2)) * 30 * pt
    # One pixel of slack: the frame is sampled every r / 16, so the arc's middle
    # can fall between two samples.
    assert fillet - 1.0 <= gap.max() <= fillet + 1.0
    far = np.hypot(*(points - polyline[1]).T) > 30 * pt * 2.5
    assert far.any() and gap[far].max() < 1e-6
    plt.close(fig)


def test_a_coarse_polyline_corner_does_not_fold_a_math_run():
    fig, ax, x, y = _corner_axes()
    ct = curved_text(ax, x, y, r"$\sqrt{\frac{a}{b}}$ tip", fontsize=14)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    assert _height_violations(ct, renderer)[0] == 0
    assert _reversed_rule_steps(ct, renderer)[0] == 0
    plt.close(fig)


@pytest.mark.parametrize("flip, valign", [
    (False, "baseline"), (False, "center"), (False, "ascender"),
    (False, "descender"), (True, "baseline"), (True, "center"),
    (True, "ascender"), (True, "descender")])
def test_each_side_is_rounded_for_the_ink_on_the_inside_of_the_bend(flip, valign):
    # On a valley the center of the bend is above the path, so the ink above it
    # is on the inside; on a peak it is below. The ink band on each side
    # differs with ``valign``, and a radius taken from the wrong side leaves
    # the ink on the inside folded.
    fig, ax, x, y = _valley(5, flip=flip)
    ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=20, valign=valign)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    assert _reversed_rule_steps(ct, renderer)[0] == 0
    assert _height_violations(ct, renderer)[0] == 0
    plt.close(fig)


def test_the_anchor_follows_the_rounded_path():
    # The valley is symmetric about x = 0, so a label centered at pos 0.5 has
    # its center there however the path is rounded.
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, "Temperature", fontsize=20, min_radius=30)
    _draw(fig)
    first = _place_of(ct, ct._segments[0])
    last = _place_of(ct, ct._segments[-1])
    middle = (first.s_left + last.s_left + last.width_px) / 2.0
    cx, _, _ = first.frame.points_and_angles(middle)
    assert abs(float(cx) - ax.transData.transform((0.0, 0.0))[0]) < 0.5
    plt.close(fig)


def test_a_label_that_overruns_the_end_of_a_tight_bend_does_not_fold():
    fig, ax, x, y = _valley(5)
    near = np.abs(x) <= 30
    ct = curved_text(ax, x[near], y[near], _FOLD_LABEL, fontsize=20)
    _draw(fig)
    assert np.isfinite(_outline(ct, fig)).all()
    assert _height_violations(ct, fig.canvas.get_renderer())[0] == 0
    plt.close(fig)


def test_a_zigzag_shorter_than_the_rounding_stays_continuous():
    fig = plt.figure(figsize=(3.4, 2.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-10, 110)
    ax.set_ylim(-20, 40)
    ax.set_aspect("equal")
    x = np.linspace(0, 100, 41)
    y = np.where(np.arange(41) % 2 == 0, 0.0, 6.0)
    ct = curved_text(ax, x, y, "zigzag", fontsize=12, min_radius=20)
    _draw(fig)
    frame = _place_of(ct, ct._segments[0]).frame
    assert np.isfinite(frame._xf).all() and np.isfinite(frame._yf).all()
    radius_px = 20 * fig.canvas.get_renderer().points_to_pixels(1.0)
    step = max(radius_px * _core._ROUND_STEP, _core._ROUND_MIN_STEP_PX)
    assert np.hypot(np.diff(frame._xf), np.diff(frame._yf)).max() <= 2.0 * step
    plt.close(fig)


def test_rounding_gives_the_same_label_at_any_dpi():
    extents = []
    for dpi in (72, 200):
        fig, ax, x, y = _valley(5)
        fig.set_dpi(dpi)
        ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=20)
        _draw(fig)
        assert _height_violations(ct, fig.canvas.get_renderer())[0] == 0
        box = ct.get_window_extent(fig.canvas.get_renderer())
        size = np.array(fig.get_size_inches()) * dpi
        extents.append(np.array([box.x0, box.y0, box.x1, box.y1])
                       / np.tile(size, 2))
        plt.close(fig)
    np.testing.assert_allclose(extents[0], extents[1], atol=0.01)


def test_rounding_follows_the_zoom():
    # Zoomed in, the bend is gentle in pixels and needs no rounding, so the
    # label rides the curve itself; zoomed out it is rounded again.
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, "Temperature", fontsize=20)
    _draw(fig)
    assert len(_place_of(ct, ct._segments[0]).frame._xf) != len(x)
    ax.set_xlim(-12.24, 12.24)
    ax.set_ylim(5 - 4.32, 5 + 12.96)
    _draw(fig)
    assert len(_place_of(ct, ct._segments[0]).frame._xf) == len(x)
    ax.set_xlim(-122.4, 122.4)
    ax.set_ylim(5 - 43.2, 5 + 129.6)
    _draw(fig)
    assert len(_place_of(ct, ct._segments[0]).frame._xf) != len(x)
    plt.close(fig)


def test_crowding_composes_with_rounding():
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=20, crowding="curvature")
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    assert _height_violations(ct, renderer)[0] == 0
    assert _reversed_rule_steps(ct, renderer)[0] == 0
    plt.close(fig)


def test_the_box_follows_the_rounded_path():
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, "Temperature", fontsize=20, box=True,
                     valign="baseline")
    _draw(fig)
    frame = _place_of(ct, ct._segments[0]).frame
    assert len(frame._xf) != len(x)
    box = ax.transData.transform(np.column_stack(ct._box.get_data()))
    ridden = np.column_stack([frame._xf, frame._yf])
    # The casing sits over the ink, a fixed distance (half its band) off the
    # ridden baseline, so it runs parallel to the rounded path.
    distance = _distance_to_polyline(box, ridden)
    # The casing is sampled at 64 points and the frame every step, so the
    # distance varies by about a pixel.
    assert np.ptp(distance) < 1.5
    plt.close(fig)


def _make_class(ax, x, y, text, **kwargs):
    return CurvedText(x, y, text, ax, **kwargs)


_LENGTH_KEYWORDS = ["min_radius", "smooth"]


@pytest.mark.parametrize("keyword", _LENGTH_KEYWORDS)
@pytest.mark.parametrize("make", [curved_text, _make_class])
@pytest.mark.parametrize("bad", ["fast", "", float("nan"), float("inf"), -1.0])
def test_a_length_keyword_must_be_none_auto_or_a_non_negative_number(
        keyword, make, bad):
    x, y = _sine()
    fig, ax = plt.subplots()
    with pytest.raises(ValueError, match=keyword):
        make(ax, x, y, "text", **{keyword: bad})
    assert not ax.artists and not ax.texts
    plt.close(fig)


def test_a_min_radius_of_zero_is_the_same_as_none():
    outlines = []
    for min_radius in (0, None):
        fig, ax, x, y = _valley(5)
        ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=20,
                         min_radius=min_radius)
        _draw(fig)
        outlines.append(_outline(ct, fig))
        plt.close(fig)
    np.testing.assert_array_equal(*outlines)


def test_min_radius_none_keeps_the_fold():
    # Switching the rounding off restores the layout that folds.
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=20, min_radius=None)
    _draw(fig)
    assert _height_violations(ct, fig.canvas.get_renderer())[0] > 0
    plt.close(fig)


def test_the_ink_band_matches_the_placed_ink():
    # On a flat curve the band of a glyph, converted to pixels about the datum,
    # is the vertical extent of its placed outline about the curve.
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 50)
    ct = curved_text(ax, x, np.zeros_like(x), "Hg", fontsize=24)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    ppu = _px_per_unit(renderer, 24)
    _, line_y = ax.transData.transform((0.0, 0.0))
    for seg in ct._segments:
        highest, lowest = seg._ink_band()
        datum = _place_of(ct, seg).datum
        placed = _path(ct, seg, renderer).vertices[:, 1] - line_y
        assert placed.max() == pytest.approx((highest - datum) * ppu, abs=0.01)
        assert placed.min() == pytest.approx((lowest - datum) * ppu, abs=0.01)
    plt.close(fig)


def test_a_blank_segment_has_no_ink_band():
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 50)
    ct = curved_text(ax, x, np.sin(x), "a b")
    assert ct._segments[1]._ink_band() == (-np.inf, np.inf)
    plt.close(fig)


@needs_latex
@pytest.mark.parametrize("R", [15, 5])
def test_a_usetex_math_run_does_not_fold_in_a_tight_valley(R):
    fig, ax, x, y = _valley(R)
    ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=20, usetex=True)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    assert _reversed_rule_steps(ct, renderer)[0] == 0
    assert _height_violations(ct, renderer)[0] == 0
    plt.close(fig)


@pytest.mark.parametrize("keyword", _LENGTH_KEYWORDS)
@pytest.mark.parametrize("make", [curved_text, _make_class])
@pytest.mark.parametrize("bad", [True, False, np.True_, [5.0], b"auto", 2j])
def test_a_length_keyword_that_is_not_a_number_raises_a_type_error(
        keyword, make, bad):
    x, y = _sine()
    fig, ax = plt.subplots()
    with pytest.raises(TypeError, match=keyword):
        make(ax, x, y, "text", **{keyword: bad})
    assert not ax.artists and not ax.texts
    plt.close(fig)


@pytest.mark.parametrize("keyword", _LENGTH_KEYWORDS)
@pytest.mark.parametrize("good", [5, 5.0, np.float32(5.0), np.int64(5)])
def test_a_length_keyword_takes_any_real_number(keyword, good):
    x, y = _sine()
    fig, ax = plt.subplots()
    ct = curved_text(ax, x, y, "text", **{keyword: good})
    assert getattr(ct, "_" + keyword) == 5.0
    plt.close(fig)


def test_auto_takes_one_and_a_half_times_the_ink_on_each_side():
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 50)
    ct = curved_text(ax, x, np.zeros_like(x), "Hg", fontsize=24,
                     valign="baseline")
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    ppu = _px_per_unit(renderer, 24)
    datum = _place_of(ct, ct._segments[0]).datum
    top = max((seg._ink_band()[0] - datum) * ppu for seg in ct._segments)
    bottom = max((datum - seg._ink_band()[1]) * ppu for seg in ct._segments)
    assert top > bottom > 0
    assert ct._ride_radii(renderer, datum) == pytest.approx(
        (1.5 * top, 1.5 * bottom))
    plt.close(fig)


@pytest.mark.parametrize("min_radius", [1e-6, 1e-4, 1e7, 1e300])
def test_a_tiny_or_huge_min_radius_draws_without_error(min_radius):
    # A radius below a quarter pixel cannot be told from round-off and is left
    # alone; one beyond any figure is as good as straight and must not overflow.
    # (A tiny radius once took seconds and then gigabytes to sample.)
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, "Temperature", fontsize=20,
                     min_radius=min_radius)
    _draw(fig)
    assert np.isfinite(_outline(ct, fig)).all()
    plt.close(fig)


@pytest.mark.parametrize("lo, hi, count, offset, smooth", [
    (-0.196, -0.176, 21, 8.0, 10), (-0.196, -0.176, 21, -8.0, 10),
    (-0.09, -0.07, 21, 3.0, None), (-0.109, -0.089, 21, 8.0, None),
    (-0.06, -0.01, 51, -8.0, None)])
def test_a_label_past_the_tight_start_of_a_spiral_moves_with_its_pos(
        lo, hi, count, offset, smooth):
    # The spiral turns far more tightly than the offset at its start, where
    # the offset's first link can point almost anywhere. A label past the start
    # runs parallel to the spiral's own end tangent, so its first glyph moves
    # as far as pos does, under 3 pixels for a step of 0.001. Riding the
    # offset's first link, it jumped over 330 pixels where the smoothed part
    # grew from one step to a few (about -0.186) and, unsmoothed, 90 and 300
    # pixels where the rounding of the start came within reach, with the label
    # still past the start. The last window crosses the point where the label
    # reaches the curve at a negative offset, where switching from the end link
    # alone to the whole frame jumped by 150 pixels.
    t = np.linspace(0, 12, 400)
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.set_xlim(-14, 14)
    ax.set_ylim(-14, 14)
    ct = curved_text(ax, t * np.cos(2 * t), t * np.sin(2 * t),
                     "Smoothing label", anchor="start", offset=offset,
                     smooth=smooth, pos=0.0)
    renderer = fig.canvas.get_renderer()
    first = []
    for pos in np.linspace(lo, hi, count):
        ct._pos = pos
        _draw(fig)
        first.append(_path(ct, ct._segments[0], renderer).vertices.mean(axis=0))
    steps = np.hypot(*np.diff(first, axis=0).T)
    assert steps.max() < 10.0
    plt.close(fig)


def _hairpin_start():
    """A curve that turns right by a quarter turn one pixel from its start, far
    tighter than an offset of 8 pixels to its left, and then runs at 45
    degrees."""
    return _core._CurveFrame(np.array([0.0, 1.0, 1.0, 50.0]),
                             np.array([1.0, 1.0, 0.0, 49.0]))


def test_an_offset_frame_runs_parallel_to_the_curve_past_its_ends():
    # The offset's end links turn with the vertices next to the ends (its first
    # link points 19 degrees down, not along the curve's 0, and its last at 50
    # degrees, not 45), but past either end it runs along the curve's own end
    # tangent, from its own end vertex, 8 pixels to the curve's left.
    base = _hairpin_start()
    frame = base.offset(8.0)
    x, y, angle = frame.points_and_angles(-100.0)
    assert (x, y, angle) == pytest.approx((-100.0, 9.0, 0.0))
    along = 100.0 / math.sqrt(2.0)
    last = (50.0 - 8.0 / math.sqrt(2.0), 49.0 + 8.0 / math.sqrt(2.0))
    x, y, angle = frame.points_and_angles(frame.length + 100.0)
    assert (x, y, angle) == pytest.approx(
        (last[0] + along, last[1] + along, math.pi / 4.0))
    # Between the ends it is the offset as before, and the curve itself still
    # extends along its own end links.
    np.testing.assert_allclose(frame.points_and_angles(frame._arc[1])[:2],
                               (frame._xf[1], frame._yf[1]))
    assert base.points_and_angles(-100.0)[:2] == pytest.approx((-100.0, 1.0))


def test_an_overrun_carries_over_to_the_offset_unscaled():
    # The offset's first link is seven times the curve's, but 30 pixels past an
    # end of the curve is 30 pixels past that end of the offset, which runs
    # parallel there; between the ends a link maps to its offset in proportion.
    base = _hairpin_start()
    frame = base.offset(8.0)
    assert frame._arc[1] / base._arc[1] > 7.0
    assert base.remap_arc(frame, -30.0) == pytest.approx(-30.0)
    assert base.remap_arc(frame, base.length + 30.0) == pytest.approx(
        frame.length + 30.0)
    assert base.remap_arc(frame, 0.5) == pytest.approx(frame._arc[1] / 2.0)


@pytest.mark.parametrize("smooth", [None, "auto", 4.0])
@pytest.mark.parametrize("pos", [-1e300, -1e17, 1e15, 1e16, 1e300])
def test_a_huge_pos_draws_without_error(pos, smooth):
    # A label that far from its curve is off the figure, and rides the straight
    # tangent there. (From 1e15, where arc lengths are too coarse to hold the
    # probes of the rounding, it raised a numpy error; with smooth="auto", the
    # count of reversals did too.)
    fig, ax = plt.subplots()
    x = np.linspace(0, 10, 50)
    ct = curved_text(ax, x, np.sin(x), "label", pos=pos, smooth=smooth)
    _draw(fig)
    assert np.isfinite(_outline(ct, fig)).all()
    assert np.isfinite(ct.get_window_extent().extents).all()
    plt.close(fig)


def test_a_label_wholly_past_an_end_has_no_bend_to_round():
    # The curve turns a full half circle of 30 pixels' radius; a label whose
    # reach lies beyond either end sits on the straight tangent.
    angle = np.linspace(0.0, np.pi, 200)
    base = _core._CurveFrame(30.0 * np.cos(angle), 30.0 * np.sin(angle))
    ride = (45.0, 45.0)
    assert CurvedText._round_curve(base, 100.0, 0.0, 40.0, ride, 0.0) is not None
    for s_anchor in (1e4, 1e17, -1e4, -1e17):
        assert CurvedText._round_curve(base, s_anchor, 0.0, 40.0, ride,
                                       0.0) is None


def test_the_reversals_of_a_part_far_from_the_label_are_none():
    # The interval the gate looks at can lie anywhere along the stretch: far
    # past either end of the part it holds no chord.
    x = np.arange(400.0)
    y = 4.0 * np.sin(x / 3.0)
    assert _core._path_reversals(x, y, 6, 0, 399) >= 4
    for first, last in ((10 ** 18, 10 ** 18 + 50), (-10 ** 18, -10 ** 18 + 50),
                        (10 ** 40, 10 ** 41)):
        assert _core._path_reversals(x, y, 6, first, last) == 0


def _largest_step_with_pos(min_radius, reverse):
    """The largest distance, in pixels, that any glyph moves when ``pos`` moves
    by 0.002, over a wiggly curve whose bends come into and out of reach of
    the sampled part of the curve as the label moves along it."""
    rng = np.random.default_rng(3)
    t = np.linspace(0, 1, 400)
    x = t * 300
    y = sum(30 / k * np.sin(2 * np.pi * k * t * 3 + rng.uniform(0, 6))
            for k in range(1, 12))
    if reverse:
        x, y = x[::-1], y[::-1]
    fig = plt.figure(figsize=(4.17, 3))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x.min() - 20, x.max() + 20)
    ax.set_ylim(y.min() - 60, y.max() + 60)
    ax.set_aspect("equal")
    ct = curved_text(ax, x, y, "Temperature", fontsize=16,
                     min_radius=min_radius)
    _draw(fig)
    renderer = fig.canvas.get_renderer()
    previous, largest = None, 0.0
    for pos in np.arange(0.05, 0.95, 0.002):
        # The private position and placement are set directly: a draw per step
        # would also run the figure's layout, and only the placement is meant.
        ct._pos = pos
        ct._place(renderer)
        current = np.array([_path(ct, seg, renderer).vertices.mean(axis=0)
                            for seg in ct._segments
                            if _path(ct, seg, renderer) is not None])
        if previous is not None:
            largest = max(largest, np.hypot(*(current - previous).T).max())
        previous = current
    plt.close(fig)
    return largest


@pytest.mark.parametrize("reverse", [False, True])
def test_the_label_moves_smoothly_as_pos_moves(reverse):
    # A tight bend that comes into reach of the sampled part must not change
    # the rounding of the bends already in it, at either end of the part (the
    # curve is walked both ways to reach both ends). Without the rounding the
    # glyphs move by up to a few pixels a step on this curve, from its own
    # shape; before the sampled part widened, the rounding added jumps of 30
    # to 70 pixels, so a few pixels over the unrounded path is the bound.
    rounded = _largest_step_with_pos("auto", reverse)
    unrounded = _largest_step_with_pos(None, reverse)
    assert rounded < unrounded + 3.0


@pytest.mark.parametrize("pos", [0.3, 0.5])
def test_a_narrow_hairpin_is_a_documented_limit(pos):
    # Arms ten degrees apart need a ball that fits only beyond the reach of the
    # ball test, so the bend is blended with no radius guarantee and the label
    # folds, wherever it sits on the arm. When the limit is lifted this test
    # should be inverted: the label then has no violations.
    half = np.radians(5.0)
    x = np.array([-100.0 * np.cos(half), 0.0, -100.0 * np.cos(half)])
    y = np.array([100.0 * np.sin(half), 0.0, -100.0 * np.sin(half)])
    fig = plt.figure(figsize=(4, 3))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-110, 30)
    ax.set_ylim(-60, 60)
    ax.set_aspect("equal")
    ct = curved_text(ax, x, y, r"$\sqrt{\frac{a}{b}}$ tip", fontsize=14,
                     pos=pos)
    _draw(fig)
    assert _height_violations(ct, fig.canvas.get_renderer())[0] > 0
    plt.close(fig)


def _composite_label(text="label", **kwargs):
    """A figure with a red label and a red casing on a flat curve; return the
    figure, the axes, and the label. ``kwargs`` go to the label."""
    fig, ax = plt.subplots(figsize=(4, 3))
    ax.set_axis_off()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    x = np.linspace(1, 9, 50)
    kwargs.setdefault("box", "red")
    ct = curved_text(ax, x, np.full_like(x, 5.3), text, fontsize=24,
                     color="red", **kwargs)
    return fig, ax, ct


def test_draw_artist_draws_the_glyphs_and_the_casing():
    # A blitting loop draws each animated artist with ``ax.draw_artist``. The
    # figure's own draw skips an animated label, and ``draw_artist`` draws all
    # of it: the casing as well as the glyphs.
    fig, ax, ct = _composite_label(animated=True)
    assert _red_pixels(fig) == 0
    ax.draw_artist(ct)
    drawn = _strongly_red(np.asarray(fig.canvas.buffer_rgba()))
    fig2, _, _ = _composite_label()
    assert drawn == _red_pixels(fig2) > 0
    plt.close(fig)
    plt.close(fig2)


def test_animated_casing_does_not_stay_in_the_background():
    # The casing is drawn only by the label, so once the label has been drawn
    # with ``draw_artist``, a figure draw that skips it still leaves no casing
    # in the background a blit loop saves and restores.
    fig, ax, ct = _composite_label(animated=True)
    _draw(fig)
    ax.draw_artist(ct)
    assert _red_pixels(fig) == 0
    plt.close(fig)


@pytest.mark.parametrize("setter, value", [
    ("set_color", "blue"), ("set_alpha", 0.2), ("set_visible", False)])
def test_a_setter_called_after_construction_changes_what_is_drawn(setter,
                                                                   value):
    fig, ax, ct = _composite_label(box=False)
    before = _red_pixels(fig)
    getattr(ct, setter)(value)
    if setter == "set_color":
        # The glyphs turn blue.
        _draw(fig)
        image = np.asarray(fig.canvas.buffer_rgba())
        assert _strongly_blue(image) > 100 and _strongly_red(image) < before
    else:
        assert _red_pixels(fig) < before
    plt.close(fig)


def test_gid_and_url_set_after_construction_reach_the_svg():
    fig, ax, ct = _composite_label()
    ct.set_gid("lab")
    ct.set_url("https://example.org/label")
    buffer = io.StringIO()
    fig.savefig(buffer, format="svg")
    svg = buffer.getvalue()
    assert re.findall(r'id="(lab-\d+)"', svg)
    assert "https://example.org/label" in svg
    plt.close(fig)


def test_rasterized_set_after_construction_rasterizes_the_label():
    fig, ax, ct = _composite_label()
    vector, raster = io.StringIO(), io.StringIO()
    fig.savefig(vector, format="svg")
    ct.set_rasterized(True)
    fig.savefig(raster, format="svg")
    assert "<image" not in vector.getvalue()
    assert "<image" in raster.getvalue()
    plt.close(fig)


def test_sketch_params_set_after_construction_change_the_glyphs():
    fig, ax, ct = _composite_label(box=False)
    _draw(fig)
    plain = np.asarray(fig.canvas.buffer_rgba()).copy()
    ct.set_sketch_params(scale=4, length=20, randomness=3)
    _draw(fig)
    assert (np.asarray(fig.canvas.buffer_rgba()) != plain).any()
    plt.close(fig)


def test_measuring_with_another_renderer_leaves_what_is_drawn_alone():
    # A measurement with a renderer of another resolution between a draw and
    # the next ``draw_artist`` must not move the glyphs the label draws. The
    # segments keep no placement, and a draw places the label for its own
    # renderer, so what is drawn does not depend on what was measured.
    def drawn_after(measure):
        fig, ax, ct = _composite_label()
        _draw(fig)
        renderer = fig.canvas.get_renderer()
        if measure:
            assert ct.get_window_extent(RendererAgg(1200, 900, 300)).width > 0
        renderer.clear()
        ax.draw_artist(ct)
        image = np.asarray(fig.canvas.buffer_rgba()).copy()
        plt.close(fig)
        return image

    np.testing.assert_array_equal(drawn_after(True), drawn_after(False))


def test_the_casing_takes_no_path_effect():
    # A blank label has no glyph for a path effect to outline, so any blue
    # stroke is on the casing, which is red. The stroke is wider than the
    # casing (about 30 points), or it would hide behind it.
    fig, ax, ct = _composite_label(" ")
    ct.set_path_effects([pe.withStroke(linewidth=200, foreground="blue")])
    image = _drawn_image(fig)
    assert _strongly_red(image) > 100
    assert _strongly_blue(image) == 0
    plt.close(fig)


def _drawn_image(fig):
    _draw(fig)
    return np.asarray(fig.canvas.buffer_rgba()).copy()


def test_sketch_params_set_after_construction_change_the_casing():
    # Glyphs with no ink (alpha 0) leave only the casing to change.
    fig, ax, ct = _composite_label(alpha=0.0)
    plain = _drawn_image(fig)
    assert _strongly_red(plain) > 100
    ct.set_sketch_params(scale=6, length=30, randomness=3)
    assert (_drawn_image(fig) != plain).any()
    plt.close(fig)


def test_snap_set_after_construction_changes_the_glyphs():
    fig, ax, ct = _composite_label("llll", box=False)
    ct.set_snap(True)
    snapped = _drawn_image(fig)
    ct.set_snap(False)
    assert (_drawn_image(fig) != snapped).any()
    plt.close(fig)


def test_snap_set_after_construction_changes_the_casing():
    fig, ax, ct = _composite_label(alpha=0.0)
    ct.set_snap(True)
    snapped = _drawn_image(fig)
    ct.set_snap(False)
    assert (_drawn_image(fig) != snapped).any()
    plt.close(fig)


def test_path_effects_set_after_construction_reach_the_glyphs():
    fig, ax, ct = _composite_label(box=False)
    assert _strongly_blue(_drawn_image(fig)) == 0
    ct.set_path_effects([pe.withStroke(linewidth=8, foreground="blue")])
    assert _strongly_blue(_drawn_image(fig)) > 100
    plt.close(fig)


def test_animated_set_after_construction_hides_the_label_from_a_full_draw():
    fig, ax, ct = _composite_label()
    assert _red_pixels(fig) > 0
    ct.set_animated(True)
    assert _red_pixels(fig) == 0
    ax.draw_artist(ct)
    assert _strongly_red(np.asarray(fig.canvas.buffer_rgba())) > 0
    plt.close(fig)


def test_the_glyphs_follow_the_label_clipping():
    # A label that starts left of the view loses its first glyphs to the
    # clipping, and keeps them unclipped. The label is made the other way and
    # then set, so the setter is what the glyphs follow. The first glyph is
    # about a tenth of the label's ink, in the hundreds of pixels.
    def red(clip_on):
        fig, ax = plt.subplots(figsize=(4, 3))
        ax.set_axis_off()
        ax.set_xlim(2, 10)
        ax.set_ylim(0, 10)
        x = np.linspace(0, 10, 50)
        ct = curved_text(ax, x, np.full_like(x, 5.0), "label", pos=0.0,
                         anchor="start", fontsize=30, color="red",
                         clip_on=not clip_on)
        ct.set_clip_on(clip_on)
        count = _red_pixels(fig)
        plt.close(fig)
        return count

    assert red(True) < red(False) - 100


def test_the_url_reaches_every_glyph_and_the_casing():
    fig, ax, ct = _composite_label()
    ct.set_url("https://example.org/label")
    buffer = io.StringIO()
    fig.savefig(buffer, format="svg")
    # Five glyphs and the casing, each in its own link.
    assert buffer.getvalue().count('xlink:href="https://example.org/label"') == 6
    plt.close(fig)


def test_a_label_made_hidden_is_sized_as_any_label_once_shown():
    # A segment measured while hidden measures as an empty box.
    def made(hidden):
        fig, ax, ct = _composite_label(**({"visible": False} if hidden else {}))
        if hidden:
            ct.set_visible(True)
        width = ct.get_window_extent(fig.canvas.get_renderer()).width
        drawn = _red_pixels(fig)
        plt.close(fig)
        return width, drawn

    hidden, shown = made(True), made(False)
    assert hidden[0] == pytest.approx(shown[0])
    assert hidden[1] == shown[1] > 0


def test_rasterized_set_off_after_construction_stops_rasterizing():
    # Also, a rasterized label raises no warning: matplotlib warns for a text
    # made rasterized that does not rasterize itself, as a segment does not.
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        fig, ax, ct = _composite_label(rasterized=True)
    rasterized = io.StringIO()
    fig.savefig(rasterized, format="svg")
    assert "<image" in rasterized.getvalue()
    ct.set_rasterized(False)
    buffer = io.StringIO()
    fig.savefig(buffer, format="svg")
    assert "<image" not in buffer.getvalue()
    plt.close(fig)


@pytest.mark.parametrize("how", ["keyword", "setter"])
def test_an_agg_filter_runs_once_for_the_label_however_it_is_set(how):
    calls = []

    def count(image, dpi):
        calls.append(1)
        return image, 0, 0

    fig, ax, ct = _composite_label(
        **({"agg_filter": count} if how == "keyword" else {}))
    if how == "setter":
        ct.set_agg_filter(count)
    calls.clear()
    _draw(fig)
    assert len(calls) == 1
    plt.close(fig)


# Smoothing of the path a label rides (``smooth``).
def _stocks(symbol="MSFT", window=12):
    """Real monthly closing prices of ``symbol`` from matplotlib's sample data
    (``Stocks.csv``, not in matplotlib 3.5), as dates and prices smoothed by a
    rolling mean over ``window`` months, as in a figure of a trend (one month
    is the raw prices); None where the sample data is missing. Tests do not
    import the gallery's ``read_stocks``, so this reads the file again."""
    path = cbook.get_sample_data("Stocks.csv", asfileobj=False)
    if not os.path.exists(path):
        return None
    with open(path) as handle:
        rows = [row for row in csv.reader(handle)
                if row and not row[0].startswith("#")]
    header, rows = rows[0], [row for row in rows[1:] if any(row[1:])]
    dates = np.array([row[0] for row in rows], dtype="datetime64[D]")
    prices = np.array([float(row[header.index(symbol)]) for row in rows])
    smoothed = np.convolve(prices, np.ones(window) / window, mode="valid")
    return dates[window // 2:][:len(smoothed)], smoothed


def _stocks_label(text="Microsoft", symbol="MSFT", window=12, **kwargs):
    """The figure and label of the issue's "Microsoft" on real data, or
    ``text`` instead, on the prices of ``symbol`` averaged over ``window``
    months; ``kwargs`` go to the label."""
    data = _stocks(symbol, window)
    if data is None:
        pytest.skip("matplotlib has no Stocks.csv sample data")
    dates, prices = data
    fig, ax = plt.subplots(figsize=(6.7, 3.9), dpi=150)
    ax.plot(dates, prices)
    ax.set_yscale("log")
    span = ((dates >= np.datetime64("2013-01-01"))
            & (dates <= np.datetime64("2019-01-01")))
    kwargs = {"pos": 0.5, "anchor": "center", "offset": 8.0, "fontsize": 9,
              "smooth": "auto", **kwargs}
    ct = curved_text(ax, dates[span], prices[span], text, **kwargs)
    _draw(fig)
    return fig, ct


def _glyph_tilts(ct):
    """The rotation, in degrees, of each placed glyph of a drawn label."""
    return np.array([_rotation_deg(ct, seg) for seg in ct._segments])


def test_a_label_on_measured_data_tilts_its_neighbors_less_when_smoothed():
    # Real monthly prices wiggle at about a letter's width, which tilts
    # neighboring letters by different amounts. The jitter of the tilt is the
    # rms of the change of the step between neighbors. Smoothing takes it from
    # about 6.4 degrees to about 4.0 (37 percent), so the bound of 0.8 leaves
    # a margin of a fifth over the measured ratio of 0.63.
    jitter = {}
    for name, smooth in (("rough", 0), ("smoothed", "auto")):
        fig, ct = _stocks_label(smooth=smooth)
        jitter[name] = np.sqrt(np.mean(np.diff(_glyph_tilts(ct), 2) ** 2))
        plt.close(fig)
    assert jitter["smoothed"] < 0.8 * jitter["rough"]


def _glyph_steps(**kwargs):
    """How far the first glyph's anchor moves, in pixels, for each of 40 steps
    of 2e-4 in ``pos`` of a label on the raw prices of IBM."""
    fig, ct = _stocks_label(symbol="IBM", window=1, **kwargs)
    first = ct._segments[0]
    anchors = []
    for pos in 0.5 + 2e-4 * np.arange(40):
        ct._pos = pos
        _draw(fig)
        anchors.append(_anchor_px(ct, first))
    plt.close(fig)
    return np.hypot(*np.diff(anchors, axis=0).T)


@pytest.mark.parametrize("kwargs", [
    {"offset": 14.0}, {"offset": 14.0, "min_radius": None},
    {"offset": 14.0, "upright": True}])
def test_a_smoothed_label_moves_only_as_far_as_its_pos_does(kwargs):
    # The smoothed part follows the label along the line, and the vertices that
    # rounding and the offset work on must not move with it. A step of 2e-4 in
    # ``pos`` moves the label by about 0.03 pixel, and the median step is about
    # that; with the part starting where the label does, it was a pixel. Single
    # steps can still jump where the offset is larger than the radius of the
    # smoothed path, so the median is the measure.
    steps = _glyph_steps(smooth=3.0, **kwargs)
    assert np.median(steps) < 0.2


@pytest.mark.parametrize("make", [
    lambda: _valley(120)[1:], lambda: _valley(400)[1:],
    lambda: (plt.subplots()[1], *_sine()),
    lambda: (plt.subplots()[1], np.linspace(0, 1, 30), np.linspace(0, 1, 30))])
def test_a_smooth_curve_is_drawn_as_without_smoothing(make):
    # Smoothing is skipped where the path is not rough, so a label on a gentle
    # bend, a sine, or a straight run is drawn exactly as with ``smooth=0``.
    outlines = []
    for smooth in ("auto", 0):
        ax, x, y = make()
        ct = curved_text(ax, x, y, _FOLD_LABEL, fontsize=14, smooth=smooth)
        _draw(ax.figure)
        outlines.append(_outline(ct, ax.figure))
        plt.close(ax.figure)
    np.testing.assert_array_equal(*outlines)


def test_a_width_in_points_always_smooths():
    # The roughness test belongs to ``"auto"``; a width the caller names is
    # applied to a smooth curve too, here a tight valley, whose apex it rounds.
    outlines = []
    for smooth in (0, 30):
        fig, ax, x, y = _valley(5)
        ct = curved_text(ax, x, y, "Temperature", fontsize=14, smooth=smooth,
                         min_radius=None)
        _draw(fig)
        outlines.append(_outline(ct, fig))
        plt.close(fig)
    assert np.abs(outlines[0] - outlines[1]).max() > 1.0


def test_smoothing_is_off_unless_asked_for():
    outlines = []
    for kwargs in ({}, {"smooth": 0}):
        fig, ct = _stocks_label(**{"smooth": None, **kwargs})
        outlines.append(_outline(ct, fig))
        plt.close(fig)
    np.testing.assert_array_equal(*outlines)
    fig, ax = plt.subplots()
    assert curved_text(ax, [0, 1], [0, 1], "a")._smooth is None
    plt.close(fig)


def test_a_smooth_of_zero_is_the_same_as_none():
    outlines = []
    for smooth in (0, None):
        fig, ct = _stocks_label(smooth=smooth)
        outlines.append(_outline(ct, fig))
        plt.close(fig)
    np.testing.assert_array_equal(*outlines)


def test_a_width_in_points_scales_with_the_dpi():
    # ``smooth=20`` is 20 points of arc length at any resolution, so the same
    # label at two resolutions has the same extent as a fraction of the figure.
    extents = []
    for dpi in (72, 200):
        fig, ax, x, y = _valley(5)
        fig.set_dpi(dpi)
        ct = curved_text(ax, x, y, "Temperature", fontsize=14, smooth=20,
                         min_radius=None)
        _draw(fig)
        box = ct.get_window_extent(fig.canvas.get_renderer())
        size = np.array(fig.get_size_inches()) * dpi
        extents.append(np.array([box.x0, box.y0, box.x1, box.y1])
                       / np.tile(size, 2))
        plt.close(fig)
    # A hundredth of the figure is a few pixels: the label's box moves by the
    # smoothing, which differs by the pixel rounding of the width.
    np.testing.assert_allclose(extents[0], extents[1], atol=0.01)


@pytest.mark.parametrize("fontsize", [9, 18])
def test_auto_is_three_quarters_of_an_em(fontsize):
    fig, ax = plt.subplots()
    x = np.linspace(0, 1, 10)
    ct = curved_text(ax, x, x, "a", fontsize=fontsize, smooth="auto")
    renderer = fig.canvas.get_renderer()
    assert ct._smooth_px(renderer) == pytest.approx(
        0.75 * renderer.points_to_pixels(fontsize))
    plt.close(fig)


def test_smoothing_keeps_the_anchor_on_a_symmetric_curve():
    # The valley is symmetric about x = 0, so a label centered at pos 0.5
    # stays centered there when its path is smoothed.
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, "Temperature", fontsize=20, smooth=20)
    _draw(fig)
    first = _place_of(ct, ct._segments[0])
    last = _place_of(ct, ct._segments[-1])
    middle = (first.s_left + last.s_left + last.width_px) / 2.0
    cx, _, _ = first.frame.points_and_angles(middle)
    assert abs(float(cx) - ax.transData.transform((0.0, 0.0))[0]) < 0.5
    plt.close(fig)


def _circle_arc(radius):
    """Points on a circular arc of ``radius`` pixels, as a stretch."""
    angle = np.linspace(0.0, 1.5, 600)
    return np.column_stack([radius * np.cos(angle), radius * np.sin(angle)])


def test_smoothing_leaves_a_straight_run_as_it_is():
    points = np.column_stack([np.linspace(0, 300, 40), np.linspace(0, 120, 40)])
    smoothed, anchor = _core._smoothed_stretch(points, 150.0, 8.0,
                                               (100.0, 200.0), False)
    frame = _core._CurveFrame(smoothed[:, 0], smoothed[:, 1])
    straight = _core._CurveFrame(points[:, 0], points[:, 1])
    # The part ends on the next whole step past the stretch, along its line.
    assert straight.length <= frame.length < straight.length + 1.0
    assert anchor == pytest.approx(150.0, rel=1e-9)
    along = np.linspace(0, straight.length, 50)
    np.testing.assert_allclose(
        np.column_stack(frame.points_and_angles(along)[:2]),
        np.column_stack(straight.points_and_angles(along)[:2]), atol=1e-6)


def test_smoothing_does_not_shrink_a_circular_bend():
    # A Gaussian alone pulls a circle in by sigma ** 2 / (2 * radius), here
    # 0.32 pixel; the correction leaves a tenth of that.
    points = _circle_arc(100.0)
    smoothed, *_ = _core._smoothed_stretch(points, 50.0, 8.0, (20.0, 80.0),
                                          False)
    middle = smoothed[len(smoothed) // 4: -len(smoothed) // 4]
    shrink = 100.0 - np.hypot(middle[:, 0], middle[:, 1])
    assert np.abs(shrink).max() < 0.05


def test_smoothing_keeps_the_ends_of_the_stretch_in_place():
    points = np.column_stack([np.linspace(0, 400, 200),
                              5 * np.sin(np.linspace(0, 60, 200))])
    smoothed, *_ = _core._smoothed_stretch(points, 200.0, 8.0, (150.0, 250.0),
                                          False)
    assert np.hypot(*(smoothed[0] - points[0])) < 2.0
    assert np.hypot(*(smoothed[-1] - points[-1])) < 2.0


def test_the_wiggle_test_tells_jitter_from_a_bend():
    # A bend turns the chords one way all through it, tight or not, so it
    # never turns back; a path that wiggles turns them back and forth.
    chord = 6
    arc = _circle_arc(100.0)
    frame = _core._CurveFrame(arc[:, 0], arc[:, 1])
    x, y, _ = frame.points_and_angles(np.linspace(0, frame.length, 400))
    along = np.arange(400.0)
    tight = _core._CurveFrame(along, 0.02 * (along - 200.0) ** 2)
    tx, ty, _ = tight.points_and_angles(np.linspace(0, tight.length, 400))
    assert _core._path_reversals(x, y, chord, 0, 400) == 0
    assert _core._path_reversals(tx, ty, chord, 0, 400) == 0
    assert _core._path_reversals(along, 4 * np.sin(along / 3.0), chord, 0,
                                 400) >= 4
    # Turns under the dead band are not counted.
    assert _core._path_reversals(along, 0.01 * np.sin(along / 3.0), chord, 0,
                                 400) == 0


def test_auto_smooths_only_what_wiggles_where_the_label_covers():
    # One stretch: smooth on the left, wiggling on the right. A label on the
    # smooth part is untouched, and a label on the jittery part is smoothed.
    along = np.linspace(0, 600, 1200)
    y = np.where(along < 300, 0.0, 6.0 * np.sin(along / 2.5))
    points = np.column_stack([along, y])
    left = _core._smoothed_stretch(points, 100.0, 9.0, (50.0, 150.0), True)
    right = _core._smoothed_stretch(points, 450.0, 9.0, (400.0, 500.0), True)
    # The stretch comes back as the same array when it is left alone.
    assert left[0] is points
    assert right[0] is not points and len(right[0]) != len(points)


def test_auto_needs_two_reversals_to_smooth():
    # A single wave turns the chords back once, between its crest and its
    # trough, which is a bend and an inflection, not a wiggle. Several waves
    # turn them back and forth. The chords are 6 pixels long at a width of 9.
    along = np.linspace(0, 400, 800)
    one = np.column_stack([along, 40.0 * np.sin(2 * np.pi * along / 400.0)])
    many = np.column_stack([along, 10.0 * np.sin(2 * np.pi * along / 80.0)])
    assert _core._path_reversals(along, one[:, 1], 12, 0, 800) == 1
    kept = _core._smoothed_stretch(one, 200.0, 9.0, (50.0, 350.0), True)
    smoothed = _core._smoothed_stretch(many, 200.0, 9.0, (50.0, 350.0), True)
    assert kept[0] is one
    assert smoothed[0] is not many


@pytest.mark.parametrize("kwargs", [
    {"box": True}, {"crowding": "curvature"}, {"valign": "baseline"},
    {"upright": True}, {"offset": 10}, {"min_radius": 12}])
def test_smoothing_composes_with_the_other_controls(kwargs):
    # A smoke test: every control draws with a smoothed path, and the outline
    # is whole. What each control does is pinned where the control is.
    fig, ct = _stocks_label(**kwargs)
    assert np.isfinite(_outline(ct, fig)).all()
    plt.close(fig)


def test_a_math_run_on_measured_data_does_not_fold():
    fig, ct = _stocks_label(_FOLD_LABEL, pos=0.7, offset=0.0)
    assert _height_violations(ct, fig.canvas.get_renderer())[0] == 0
    plt.close(fig)


def test_the_default_of_the_class_is_no_smoothing_too():
    fig, ax = plt.subplots()
    assert _make_class(ax, [0, 1], [0, 1], "a")._smooth is None
    plt.close(fig)


@pytest.mark.parametrize("anchor, pos", [("start", 1.5), ("start", 1.2),
                                         ("end", -0.2), ("center", 1.5)])
def test_a_pos_beyond_the_ends_keeps_its_distance_when_smoothed(anchor, pos):
    # Past an end the label rides the straight extension, as without
    # smoothing, so a straight line gives the same label either way. The part
    # ends on a whole step past the stretch, so the outlines agree to the
    # rounding of that step: a twentieth of a pixel.
    outlines = []
    for smooth in (None, 5.0):
        fig, ax = plt.subplots()
        x = np.linspace(0, 1, 40)
        ct = curved_text(ax, x, 0.3 * x, "label", pos=pos, anchor=anchor,
                         smooth=smooth)
        _draw(fig)
        outlines.append(_outline(ct, fig))
        plt.close(fig)
    np.testing.assert_allclose(outlines[0], outlines[1], atol=0.05)


def test_a_width_in_points_smooths_for_a_label_far_past_an_end():
    # A label past the margin beyond an end still rides the smoothed path, not
    # the raw one, so a width in points always smooths: the part is then the
    # last step of the stretch, and the anchor keeps its distance.
    along = np.linspace(0, 400, 800)
    points = np.column_stack([along, 4.0 * np.sin(along / 2.3)])
    raw = _core._CurveFrame(points[:, 0], points[:, 1])
    for covered, steps in (((700.0, 800.0), None), ((3000.0, 3100.0), 1)):
        smoothed, mapped = _core._smoothed_stretch(
            points, covered[0], 8.0, covered, False)
        assert smoothed is not points
        # The anchor is as far past the end of the part as it was past the
        # part's end on the stretch.
        start, step, count = _core._smoothing_window(raw.length, covered, 8.0)
        length = _core._CurveFrame(smoothed[:, 0], smoothed[:, 1]).length
        assert mapped == pytest.approx(
            length + covered[0] - start - count * step, abs=1e-6)
        if steps:
            assert len(smoothed) == steps + 1


def test_smoothing_carries_an_anchor_off_the_stretch_by_its_distance():
    points = np.column_stack([np.linspace(0, 300, 40), np.zeros(40)])
    for anchor in (-50.0, 350.0):
        covered = (anchor - 40.0, anchor + 40.0)
        smoothed, mapped = _core._smoothed_stretch(points, anchor, 8.0,
                                                   covered, False)
        # The line is straight, so the anchor keeps its distance past the end
        # it is off, measured from where the part starts.
        start = _core._smoothing_window(300.0, covered, 8.0)[0]
        assert start + mapped == pytest.approx(anchor, abs=1e-6)


@pytest.mark.parametrize("smooth", [1e6, 1e7, 1e300])
def test_a_very_wide_smooth_draws_without_error(smooth):
    # A width far beyond the stretch once took seconds to a minute a draw, and
    # the widest raised while drawing. The path is then a straight line.
    fig, ax, x, y = _valley(5)
    ct = curved_text(ax, x, y, "Temperature", fontsize=14, smooth=smooth)
    _draw(fig)
    assert np.isfinite(_outline(ct, fig)).all()
    plt.close(fig)


def test_a_long_stretch_is_smoothed_as_accurately_as_a_short_one():
    # Only the part around the label is smoothed, so a stretch of a million
    # pixels is sampled as finely as one of a few thousand, and the smoothed
    # path near the label is the same. Positions on a stretch are arc lengths.
    along = np.arange(0.0, 1.0e6, 2.0)
    wiggle = 3.0 * np.sin(along / 7.0) + 2.0 * np.sin(along / 3.1)
    arc = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(along),
                                                    np.diff(wiggle)))])
    long_stretch = np.column_stack([along, wiggle])
    near = (arc > 499_000.0) & (arc < 501_000.0)
    short_stretch = long_stretch[near]
    anchor, covered = 500_050.0, (500_000.0, 500_100.0)
    long_path, *_ = _core._smoothed_stretch(long_stretch, anchor, 14.0,
                                           covered, False)
    shift = arc[near][0]
    short_path, *_ = _core._smoothed_stretch(
        short_stretch, anchor - shift, 14.0,
        (covered[0] - shift, covered[1] - shift), False)
    # The smoothed y at the same x, across the label's span.
    xs = np.interp(np.linspace(covered[0] + 20.0, covered[1] - 20.0, 50),
                   arc, along)
    long_y = np.interp(xs, long_path[:, 0], long_path[:, 1])
    short_y = np.interp(xs, short_path[:, 0], short_path[:, 1])
    # The two parts sit on different grids of the same stretch, so they agree to
    # a twentieth of a pixel, not to the last digit.
    assert np.abs(long_y - short_y).max() < 0.05


def test_the_pixel_floor_and_the_step_floor_of_smoothing():
    points = np.column_stack([np.linspace(0, 1000, 400),
                              3.0 * np.sin(np.linspace(0, 400, 400))])
    # A width under half a pixel is not smoothing: the stretch comes back.
    assert _core._smoothed_stretch(points, 500.0, 0.4, (480.0, 520.0),
                                   False)[0] is points
    # At a width of 1 pixel an eighth of it is under the floor, so the samples
    # are a quarter pixel apart, not 0.125 apart.
    smoothed, _ = _core._smoothed_stretch(points, 500.0, 1.0, (480.0, 520.0),
                                          False)
    frame = _core._CurveFrame(points[:, 0], points[:, 1])
    _, step, count = _core._smoothing_window(frame.length, (480.0, 520.0), 1.0)
    assert step == 0.25 and len(smoothed) == count + 1
    steps = np.hypot(*np.diff(smoothed, axis=0).T)
    assert np.median(steps) == pytest.approx(0.25, abs=0.02)


def test_the_smoothing_window_is_on_a_grid_that_the_label_does_not_move():
    # The samples depend on the width alone, and the part starts and ends on
    # whole steps along the stretch: moving the label by less than a step
    # changes the part by at most one step, and never its grid.
    for width in (1.0, 8.0):
        step = max(width / 8.0, 0.25)
        for shift in (0.0, 0.1, 0.37, 0.9):
            start, got, count = _core._smoothing_window(
                5000.0, (2000.0 + shift, 2100.0 + shift), width)
            assert got == step
            assert start / step == pytest.approx(round(start / step), abs=1e-9)
            assert (start + count * step) / step == pytest.approx(
                round((start + count * step) / step), abs=1e-9)


def test_the_smoothing_window_reaches_a_margin_either_side_of_the_label():
    # The margin is the larger of 24 widths and twice the label: 240 pixels at
    # a width of 10 for a label of 10 pixels, not the 20 of twice the label.
    start, step, count = _core._smoothing_window(5000.0, (500.0, 510.0), 10.0)
    stop = start + count * step
    assert 260.0 - step < start <= 260.0
    assert 750.0 <= stop < 750.0 + step
    # And twice the label where that is larger: 400 pixels at a width of 1.
    start, step, count = _core._smoothing_window(5000.0, (500.0, 700.0), 1.0)
    stop = start + count * step
    assert 100.0 - step < start <= 100.0
    assert 1100.0 <= stop < 1100.0 + step


def test_the_smoothing_window_coarsens_by_doublings_over_20000_samples():
    # A label of 10000 pixels at a width of 1 would need over 100000 samples at
    # a quarter pixel. The step doubles until it holds 20000 or fewer, so the
    # grid stays the same for every position of the label.
    for shift in (0.0, 1234.5):
        start, step, count = _core._smoothing_window(
            1.0e6, (50000.0 + shift, 60000.0 + shift), 1.0)
        assert count <= 20000
        assert math.log2(step / 0.25) == pytest.approx(
            round(math.log2(step / 0.25)))
        assert step > 0.25
        # The step is the smallest such power of two: half of it would hold
        # more than 20000 samples.
        assert count > 10000


@pytest.mark.parametrize("sigma, chord", [(8.0, 5), (1.0, 3)])
def test_the_gate_lays_chords_two_thirds_of_a_width_long_to_the_nearest_sample(
        monkeypatch, sigma, chord):
    # 2/3 of a width is 5.33 samples at a width of 8 (step 1) and 2.67 at a
    # width of 1 (step 0.25): rounded, not floored or ceiled.
    seen = []

    def record(x, y, chord, first, last):
        seen.append(chord)
        return 0

    monkeypatch.setattr(_core, "_path_reversals", record)
    along = np.arange(0.0, 400.0, 0.5)
    points = np.column_stack([along, 0 * along])
    _core._smoothed_stretch(points, 200.0, sigma, (180.0, 220.0), True)
    assert seen == [chord]


def test_a_turn_within_a_degree_of_a_half_turn_is_a_half_turn():
    # Two turns of 179.5 degrees the same way double back each time, so they
    # reverse once; at 178 degrees they are the same-way turns of a tight curl.
    for degrees, expected in ((179.5, 1), (178.0, 0)):
        angle = np.radians(degrees) * np.arange(3)
        x = np.concatenate([[0.0], np.cumsum(np.cos(angle))])
        y = np.concatenate([[0.0], np.cumsum(np.sin(angle))])
        assert _core._path_reversals(x, y, 1, 0, 3) == expected


def test_the_smoothing_window_keeps_one_step_past_either_end():
    # A label far past the end of the stretch gets the last step of it, and one
    # far before the start gets the first, so there is always a part to smooth.
    start, step, count = _core._smoothing_window(400.0, (3000.0, 3100.0), 8.0)
    assert (start, count) == (399.0, 1) and step == 1.0
    start, step, count = _core._smoothing_window(400.0, (-3100.0, -3000.0), 8.0)
    assert (start, count) == (0.0, 1)


def test_the_gate_stops_where_the_label_does():
    # A line smooth up to 900 pixels and wiggling after, with a label that
    # covers 700 to 800. The part around it runs to about 1016, so it holds
    # some of the wiggle, which lies past the label and is not looked at.
    along = np.arange(0.0, 1400.0, 0.5)
    y = np.where(along < 900.0, 0.0, 6.0 * np.sin(2.0 * np.pi * along / 24.0))
    points = np.column_stack([along, y])
    result = _core._smoothed_stretch(points, 750.0, 9.0, (700.0, 800.0), True)
    assert result[0] is points


def test_a_path_that_wiggles_leftward_is_counted_as_one_that_goes_rightward():
    # Directions near a half turn jump between +pi and -pi, and a turn between
    # two of them is a small one, not a whole turn the other way.
    along = np.arange(0.0, 400.0)
    y = 4.0 * np.sin(along / 3.0)
    right = _core._path_reversals(along, y, 6, 0, 399)
    left = _core._path_reversals(-along, y, 6, 0, 399)
    assert right >= 4 and left == right


def test_a_path_that_turns_by_nearly_a_half_turn_the_same_way_never_reverses():
    # Chords that each turn by 170 degrees, always the same way, wind a tight
    # curl: only an exact half turn is read as doubling back.
    angle = np.radians(170.0) * np.arange(30)
    x = np.concatenate([[0.0], np.cumsum(np.cos(angle))])
    y = np.concatenate([[0.0], np.cumsum(np.sin(angle))])
    assert _core._path_reversals(x, y, 1, 0, 30) == 0


def test_three_chords_can_reverse_once():
    # Forward, back, and forward again: two half turns, one reversal.
    along = np.arange(31.0)
    forward_and_back = 10.0 - np.abs(((along / 10.0) % 2.0) * 10.0 - 10.0)
    assert _core._path_reversals(forward_and_back, 0 * along, 10, 0, 30) == 1


@pytest.mark.parametrize("wiggle", [
    # Found by search: each is a wiggle that two of the three starting offsets
    # of a chord of 60 samples miss, and the third sees.
    (63.668, 219.102, 17.279, 48.761, 0.876),
    (33.214, 186.668, 1.504, 47.250, 0.285)])
def test_each_of_the_three_offsets_sees_a_wiggle_the_others_miss(wiggle):
    period, phase, amplitude, other_period, other_amplitude = wiggle
    x = np.arange(1201.0)
    y = (amplitude * np.sin(2.0 * np.pi * x / period + np.radians(phase))
         + other_amplitude * np.sin(2.0 * np.pi * x / other_period))
    assert _core._path_reversals(x, y, 60, 0, 1200) >= 2


def test_a_wiggle_of_two_chords_is_seen_at_every_phase():
    # Chords that start at the same phase of a wiggle as they end see no turn at
    # all: with the wavelength twice the chord, every chord is flat. Three
    # starting offsets find it.
    along = np.linspace(0, 400, 4001)
    wiggle = 8.0 * np.sin(2.0 * np.pi * along / 12.0)
    assert _core._path_reversals(along, wiggle, 60, 0, 4000) >= 10


def test_a_path_that_doubles_back_on_itself_wiggles():
    # The chords of a switchback flip by exactly a half turn, which has no side
    # of its own: every one is a turn back. Here x goes forward and back along
    # a line, 10 pixels each way.
    along = np.arange(401.0)
    forward_and_back = 10.0 - np.abs(((along / 10.0) % 2.0) * 10.0 - 10.0)
    flat = np.zeros_like(along)
    assert _core._path_reversals(forward_and_back, flat, 4, 0, 400) >= 20
    # Straight up and down is the same path turned a quarter.
    assert _core._path_reversals(flat, forward_and_back, 4, 0, 400) >= 20
    path = np.column_stack([forward_and_back, flat])
    assert _core._smoothed_stretch(path, 200.0, 9.0, (0.0, 400.0),
                                   True)[0] is not path


def test_a_steep_zigzag_wiggles():
    # The chords of a steep zigzag flip by a little under a half turn, each way
    # in turn.
    along = np.linspace(0, 400, 800)
    zigzag = 30.0 * np.abs(((along / 10.0) % 4.0) - 2.0) - 30.0
    path = np.column_stack([along, zigzag])
    assert _core._path_reversals(along, zigzag, 12, 0, 800) >= 4
    assert _core._smoothed_stretch(path, 200.0, 9.0, (50.0, 350.0),
                                   True)[0] is not path


def test_auto_smooths_at_exactly_two_reversals_and_not_at_one():
    # One wave turns the chords back once, 1.5 waves twice. The whole path is
    # the part the label covers, whatever its length.
    along = np.linspace(0, 400, 800)
    for periods, smoothed in ((1.0, False), (1.5, True)):
        path = np.column_stack(
            [along, 40.0 * np.sin(2 * np.pi * periods * along / 400.0)])
        result = _core._smoothed_stretch(path, 200.0, 9.0, (0.0, 1.0e4),
                                         True)[0]
        assert (result is not path) == smoothed


def test_the_gate_looks_where_the_label_is_for_each_anchor():
    # A line smooth up to 300 pixels along it and wiggling after it. A label
    # that ends there covers only the smooth part and is drawn as without
    # smoothing; one that starts there covers the wiggles and is smoothed.
    fig = plt.figure(figsize=(8, 3), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 800)
    ax.set_ylim(-150, 150)
    along = np.linspace(0, 700, 1400)
    y = np.where(along < 300, 0.0, 6.0 * np.sin(along / 2.5))
    # One data unit is one pixel, and ``pos`` is a fraction of the arc length.
    length = np.hypot(np.diff(along), np.diff(y)).sum()
    outlines = {}
    for anchor in ("end", "start"):
        for smooth in (None, "auto"):
            ct = curved_text(ax, along, y, "label", pos=300.0 / length,
                             anchor=anchor, fontsize=12, smooth=smooth,
                             color="C0")
            _draw(fig)
            outlines[anchor, smooth] = _outline(ct, fig)
            ct.remove()
    np.testing.assert_array_equal(outlines["end", None],
                                  outlines["end", "auto"])
    assert np.abs(outlines["start", None] - outlines["start", "auto"]).max() > 0.5
    plt.close(fig)
