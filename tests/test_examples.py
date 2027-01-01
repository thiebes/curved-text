"""Every figure in the example gallery draws without error.

Runs each script ``examples/generate_all.py`` lists, as that script does, into
a temporary folder, so a change to the library that breaks a gallery figure
fails here. A script returns ``None`` when an optional dependency (seaborn,
pandas, LaTeX with dvipng, the ``Stocks.csv`` sample data, which matplotlib
3.5 does not ship, or the ``jacksboro_fault_dem.npz`` sample data) is missing,
and its figure is skipped, unless the environment variable
``CURVED_TEXT_GALLERY_COMPLETE`` is set, as in the CI job that installs every
one of them, where a skip would hide a figure from CI. With
``--gallery-compare=BASE_CHECKOUT``, also report advisory differences from
the base gallery rendered in the same environment.
"""
# Developed with AI assistance under maintainer review; see the
# "Development and AI use" section of the README.
import os
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.font_manager import FontProperties, findfont
from matplotlib.text import Text

from curved_text import CurvedText
from gallery_base import draw_example, load_example

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

# A source distribution ships the tests but not the examples they run.
if not EXAMPLES.is_dir():
    pytest.skip("the examples folder is not in this source tree",
                allow_module_level=True)


def _load_example(name):
    """The module ``examples/<name>.py``, loaded with the examples folder on
    the import path, as ``generate_all.py`` runs it."""
    return load_example(EXAMPLES, name)


def _wcag_contrast_on_white(color):
    """The WCAG 2 contrast ratio of ``color`` against white."""
    channels = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                for c in mpl.colors.to_rgb(color)]
    luminance = 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
    return 1.05 / (luminance + 0.05)


@pytest.fixture(autouse=True)
def _examples_on_path(monkeypatch):
    # The scripts import their shared style module from the examples folder.
    monkeypatch.syspath_prepend(str(EXAMPLES))


@pytest.mark.parametrize("name", _load_example("generate_all").MODULES)
def test_gallery_figure_draws(name, tmp_path, gallery_report):
    # The scripts set rcParams such as the font size, which must not leak into
    # the other tests, and each writes its figure where it is told.
    path = draw_example(EXAMPLES, name, tmp_path)
    if path is None:
        message = f"{name} needs an optional dependency or data that is missing"
        if os.environ.get("CURVED_TEXT_GALLERY_COMPLETE"):
            pytest.fail(message)
        pytest.skip(message)
    assert Path(path).parent == tmp_path
    assert Path(path).stat().st_size > 0
    if gallery_report is not None:
        gallery_report.record_example(name, Path(path))


def test_gallery_text_shades_are_legible():
    # Label text in the gallery is at least 4.5:1 against its white
    # background, the WCAG 2 minimum for text; the gold and green shades pass
    # by a few hundredths, so retuning one must not drop it below. The
    # near-black of a reference series labels text too.
    style = _load_example("_style")
    for role, color in [*style.TEXT.items(),
                        ("reference", style.REFERENCE_COLOR)]:
        assert _wcag_contrast_on_white(color) >= 4.5, role


def test_seaborn_gallery_font_is_reproducible(tmp_path, monkeypatch):
    pytest.importorskip("pandas")
    sns = pytest.importorskip("seaborn")
    module = _load_example("example_09_seaborn_pandas")
    if module.sample_data("Stocks.csv") is None:
        pytest.skip("Stocks.csv sample data unavailable")
    real_save = module.save

    def check_fonts(fig, path):
        assert mpl.rcParams["font.family"] == ["sans-serif"]
        assert mpl.rcParams["font.sans-serif"] == ["DejaVu Sans"]
        result = real_save(fig, path)
        texts = [text for text in fig.findobj(match=Text) if text.get_text()]
        assert "index level" in {text.get_text() for text in texts}
        # CurvedText's container has placeholder text; the rendered glyphs
        # are its private segments, not separate children of the axes.
        labels = [text for text in texts if isinstance(text, CurvedText)]
        assert {"".join(glyph.get_text() for glyph in label._segments)
                for label in labels} == {"NASDAQ Composite", "S&P 500"}
        for text in texts + [glyph for label in labels for glyph in label._segments]:
            resolved = findfont(text.get_fontproperties(), fallback_to_default=False)
            assert FontProperties(fname=resolved).get_name() == "DejaVu Sans"
        return result

    monkeypatch.setattr(module, "save", check_fonts)
    images = []
    # Simulate different ambient font preferences and check that all style
    # parameters and the font size are restored after each render.
    style_keys = set(sns.axes_style("whitegrid")) | {"font.size"}
    for i, family in enumerate(("DejaVu Serif", "DejaVu Sans Mono")):
        output = tmp_path / str(i)
        output.mkdir()
        with mpl.rc_context({"font.family": [family], "font.sans-serif": [family],
                             "font.size": 12 + i, "axes.facecolor": "pink"}):
            before = {key: mpl.rcParams[key] for key in style_keys}
            path = module.make(str(output))
            assert {key: mpl.rcParams[key] for key in style_keys} == before
            images.append(Path(path).read_bytes())
    assert images[0] == images[1]


@pytest.mark.parametrize("name, label_count",
                         [("example_20_topographic_map", 9),
                          ("example_24_streamlines", 8)])
def test_contour_figures_label_every_contour_upright(name, label_count,
                                                     tmp_path, monkeypatch):
    # ``ax.contour`` sets the direction of each path, and the labels of these
    # figures follow the paths as they come, which can run either way on
    # screen, so each label is passed ``upright=True`` and reads left to right.
    # The streamline paths all run left to right, so the keyword itself is
    # checked as well as the result. The counts pin the labeling the figures
    # have, so a change to either script's placement shows here.
    module = _load_example(name)
    labels = []
    real = module.curved_text

    def record(*args, **kwargs):
        assert kwargs.get("upright") is True
        label = real(*args, **kwargs)
        labels.append(label)
        return label

    monkeypatch.setattr(module, "curved_text", record)
    try:
        with mpl.rc_context():
            path = module.make(str(tmp_path))
    finally:
        plt.close("all")
    if path is None:
        message = f"{name} needs data that is missing"
        if os.environ.get("CURVED_TEXT_GALLERY_COMPLETE"):
            pytest.fail(message)
        pytest.skip(message)
    assert len(labels) == label_count
    for label in labels:
        first = label._placement.segments[0]
        last = label._placement.segments[-1]
        span = last.s_left + last.width_px - first.s_left
        angle = first.frame.chord_angles(first.s_left, span)
        assert abs(np.degrees(angle)) <= 90, label._segments[0].get_text()
