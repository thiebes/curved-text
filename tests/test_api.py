"""Public API contract: the label's visible state must agree with its getters."""
import inspect
import pickle

import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.artist import ArtistInspector
from matplotlib.font_manager import FontProperties
from matplotlib.text import Text
from matplotlib.transforms import IdentityTransform

from curved_text import CurvedText, curved_text
from curved_text import _core


@pytest.fixture
def ax():
    fig, axes = plt.subplots()
    yield axes
    plt.close(fig)


def _image(ax):
    ax.figure.canvas.draw()
    return np.array(ax.figure.canvas.buffer_rgba())


def test_function_and_class_defaults_match():
    function = inspect.signature(curved_text).parameters
    constructor = inspect.signature(CurvedText).parameters
    assert list(function)[4:] == list(constructor)[4:]
    for name in list(function)[4:]:
        assert function[name].default == constructor[name].default
        assert function[name].kind == constructor[name].kind


def test_wrapped_methods_document_the_actual_contract():
    # Matplotlib discovers aliases from their leading docstring line. Keep
    # those markers and the native signatures, without copying downstream
    # documentation roles or describing fixed properties as freely mutable.
    assert (ArtistInspector(CurvedText).get_aliases()
            == ArtistInspector(Text).get_aliases())
    for name in dir(CurvedText):
        method = getattr(CurvedText, name)
        if name.startswith("set_") and name in CurvedText.__dict__ and hasattr(
                method, "__wrapped__"):
            assert inspect.signature(method) == inspect.signature(getattr(Text, name))
            doc = inspect.getdoc(method)
            assert "during construction only" in doc
            assert "ValueError" in doc
            assert ":rc:" not in doc
    for name in ("get_fontproperties", "get_font", "get_font_properties",
                 "get_fontfamily", "get_family"):
        method = getattr(CurvedText, name)
        assert inspect.signature(method) == inspect.signature(getattr(Text, name))
        assert "independent copy" in inspect.getdoc(method)


@pytest.mark.parametrize("text,kwargs", [
    ("A plain label", {}), (r"Price \$5 and $x^2$", {}),
    (r"Price \$5 and $x^2$", {"parse_math": False}), ("", {}),
])
def test_constructor_parity_and_original_text(ax, text, kwargs):
    x, y = [0, 0.5, 1], [0.2, 0.6, 0.2]
    first = None
    for make in (lambda: curved_text(ax, x, y, text, **kwargs),
                 lambda: CurvedText(x, y, text, ax, **kwargs)):
        label = make()
        assert label.get_text() == text
        assert label.get_position() == (x[0], y[0])
        assert label.get_transform() is ax.transData
        before = label.get_window_extent().bounds
        image = _image(ax)
        np.testing.assert_allclose(label.get_window_extent().bounds, before)
        if not text:
            assert before[2:] == (0, 0)
        if first is not None:
            np.testing.assert_array_equal(image, first)
        first = image
        label.remove()
    assert len(ax.texts) == 0


@pytest.mark.parametrize("name,value", [
    ("text", "new"), ("fontsize", 20), ("size", 20),
    ("fontproperties", FontProperties(size=20)), ("font", "serif"),
    ("font_properties", "serif"), ("fontfamily", "serif"),
    ("family", "serif"), ("fontname", "serif"), ("name", "serif"),
    ("fontweight", "bold"), ("weight", "bold"), ("fontstyle", "italic"),
    ("style", "italic"), ("fontvariant", "small-caps"),
    ("variant", "small-caps"), ("fontstretch", "condensed"),
    ("stretch", "condensed"), ("math_fontfamily", "cm"),
    ("parse_math", False), ("usetex", True), ("position", (0.2, 0.2)),
    ("x", 0.2), ("y", 0.2), ("transform", IdentityTransform()),
    ("rotation", 30), ("transform_rotates_text", True),
    ("fontfeatures", ["-kern"]), ("language", "en"),
])
def test_fixed_properties_rejected_without_partial_update(ax, name, value):
    if not hasattr(Text, f"set_{name}"):
        pytest.skip(f"Matplotlib has no {name} property")
    label = curved_text(ax, [0, 1], [0, 1], r"AV $x^2$", color="red")
    before = _image(ax)
    extent = label.get_window_extent().bounds
    for update in (lambda: getattr(label, f"set_{name}")(value),
                   lambda: label.set(color="blue", **{name: value}),
                   lambda: label.update({"color": "blue", name: value})):
        with pytest.raises(ValueError, match="fixed at construction"):
            update()
        assert label.get_color() == "red"
        assert label.get_text() == r"AV $x^2$"
        assert label.get_position() == (0, 0)
        assert label.get_transform() is ax.transData
    np.testing.assert_array_equal(_image(ax), before)
    assert label.get_window_extent().bounds == extent


def test_font_mutation_cannot_desynchronize_getters_and_rendering(ax):
    families = ["DejaVu Sans"]
    properties = FontProperties(family=families, size=17)
    label = curved_text(ax, [0, 1], [0, 1], "AV", font=properties)
    before = _image(ax)
    properties.set_size(40)
    families[0] = "DejaVu Serif"
    properties.get_family()[0] = "monospace"
    for get in (label.get_fontproperties, label.get_font, label.get_font_properties):
        font = get()
        font.set_size(30)
        font.get_family()[0] = "serif"
    for get_family in (label.get_fontfamily, label.get_family):
        get_family()[0] = "serif"
    assert label.get_fontsize() == 17
    assert label.get_fontfamily() == ["DejaVu Sans"]
    np.testing.assert_array_equal(_image(ax), before)


def test_text_and_parse_settings_roundtrip_without_tex_installation(ax):
    text = r"a \$5 $x^2$"
    label = curved_text(ax, [0, 1], [1, 0], text, usetex=True, parse_math=False)
    assert label.get_text() == text
    assert label.get_usetex() is True
    assert label.get_parse_math() is False


@pytest.mark.skipif(not hasattr(Text, "set_fontfeatures"),
                    reason="needs shaping support")
def test_shaping_constructor_properties_roundtrip(ax):
    features = ["-kern"]
    language = [("en", 0, 2)]
    label = curved_text(ax, [0, 1], [0, 1], "AV", fontfeatures=features,
                        language=language)
    before = _image(ax)
    features[0] = "+kern"
    language[0] = ("fr", 0, 2)
    assert label.get_fontfeatures() == ("-kern",)
    assert label.get_language() == (("en", 0, 2),)
    np.testing.assert_array_equal(_image(ax), before)


@pytest.mark.skipif(not hasattr(Text, "set_language"), reason="needs shaping support")
@pytest.mark.parametrize("parse_math,index", [(True, 1), (False, 2)])
def test_language_ranges_and_original_text(ax, parse_math, index):
    text = r"\$б"
    language = [("sr", index, index + 1)]
    label = curved_text(ax, [0, 1], [0, 1], text, parse_math=parse_math,
                        language=language)
    assert label.get_text() == text
    assert label.get_language() == tuple(language)
    assert label._segments[-1].get_language() == "sr"
    if parse_math:
        with pytest.raises(ValueError, match="invalid language range"):
            curved_text(ax, [0, 1], [0, 1], text, parse_math=True,
                        language=[("sr", 2, 3)])
        assert len(ax.texts) == 1


def test_family_alias_input_is_copied(ax):
    family = ["DejaVu Sans"]
    label = curved_text(ax, [0, 1], [1, 0], "AV", family=family)
    before = _image(ax)
    family[0] = "DejaVu Serif"
    assert label.get_fontfamily() == ["DejaVu Sans"]
    np.testing.assert_array_equal(_image(ax), before)


def test_mutable_bulk_updates_and_update_from(ax):
    label = curved_text(ax, [0, 1], [0, 1], "AV", color="red", box=True)
    before = _image(ax)
    with pytest.raises(ValueError, match="update_from is not supported"):
        label.update_from(Text(text="changed", color="blue", fontsize=30))
    np.testing.assert_array_equal(_image(ax), before)
    label.set(c="blue", alpha=0.5, zorder=10)
    assert label.get_color() == "blue"
    assert label.get_alpha() == 0.5
    assert label.get_zorder() == 10
    assert not np.array_equal(_image(ax), before)
    label.update({"visible": False})
    hidden = _image(ax)
    assert label.get_window_extent().width == 0
    label.remove()
    np.testing.assert_array_equal(_image(ax), hidden)


def test_pickle_roundtrip_preserves_contract(ax):
    label = curved_text(ax, [0, 1], [1, 0], r"\$ $x$", size=16)
    before = _image(ax)
    fig = pickle.loads(pickle.dumps(ax.figure))
    try:
        restored = fig.axes[0].texts[0]
        assert restored.get_text() == label.get_text()
        assert restored.get_fontsize() == 16
        with pytest.raises(ValueError, match="fixed at construction"):
            restored.set_text("new")
        np.testing.assert_array_equal(_image(fig.axes[0]), before)
    finally:
        plt.close(fig)


@pytest.mark.parametrize("kwargs", [
    {"rotation": 30}, {"position": (0.2, 0.3)}, {"offset": np.nan},
    {"offset": np.inf}, {"offset": -np.inf},
])
def test_constructor_rejected_placement_arguments(ax, kwargs):
    with pytest.raises(ValueError):
        curved_text(ax, [0, 1], [0, 1], "label", **kwargs)
    assert len(ax.texts) == 0


def test_ignored_constructor_transform_and_textbox_properties(ax):
    label = curved_text(ax, [0, 1], [0, 1], "AV")
    before = _image(ax)
    label.remove()
    label = curved_text(ax, [0, 1], [0, 1], "AV", transform=IdentityTransform(),
                        transform_rotates_text=True, ha="right", va="top",
                        wrap=True, bbox={"facecolor": "red"})
    assert label.get_transform() is ax.transData
    np.testing.assert_array_equal(_image(ax), before)


def _callback_counts(ax):
    return tuple(len(axis.callbacks.callbacks.get("units", {}))
                 for axis in (ax.xaxis, ax.yaxis))


def test_segment_construction_failure_leaves_no_artist_or_callback(ax, monkeypatch):
    original = _core._PlainGlyph
    count = _callback_counts(ax)

    def fail_on_second(char, *args, **kwargs):
        if char == "B":
            raise ValueError("bad segment")
        return original(char, *args, **kwargs)

    monkeypatch.setattr(_core, "_PlainGlyph", fail_on_second)
    with pytest.raises(ValueError, match="bad segment"):
        curved_text(ax, [0, 1], [0, 1], "AB")
    assert len(ax.texts) == 0
    assert _callback_counts(ax) == count


def test_callback_registration_failure_rolls_back(ax, monkeypatch):
    count = _callback_counts(ax)

    def fail(*args, **kwargs):
        raise RuntimeError("could not register")

    monkeypatch.setattr(ax.yaxis.callbacks, "connect", fail)
    with pytest.raises(RuntimeError, match="could not register"):
        curved_text(ax, [0, 1], [0, 1], "AB")
    assert len(ax.texts) == 0
    assert _callback_counts(ax) == count


def test_attachment_failure_leaves_no_artist_or_callback(ax, monkeypatch):
    count = _callback_counts(ax)

    def fail(*args, **kwargs):
        raise RuntimeError("could not attach segment")

    monkeypatch.setattr(_core._PlainGlyph, "set_figure", fail)
    with pytest.raises(RuntimeError, match="could not attach segment"):
        curved_text(ax, [0, 1], [0, 1], "AB")
    assert len(ax.texts) == 0
    assert _callback_counts(ax) == count
