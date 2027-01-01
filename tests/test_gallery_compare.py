"""Tests for the advisory gallery comparison, using tiny synthetic images."""
# Developed with AI assistance under maintainer review; see the
# "Development and AI use" section of the README.
import shutil

from PIL import Image, PngImagePlugin
import pytest

from gallery_compare import GalleryReport, compare_images


def test_identical_bytes(tmp_path):
    reference, actual = tmp_path / "reference.png", tmp_path / "actual.png"
    Image.new("RGBA", (3, 2), "red").save(reference)
    shutil.copyfile(reference, actual)
    assert compare_images(actual, reference).status == "byte-identical"


def test_png_metadata_only(tmp_path):
    reference, actual = tmp_path / "reference.png", tmp_path / "actual.png"
    image = Image.new("RGB", (3, 2), "red")
    image.save(reference)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("comment", "different encoding")
    image.save(actual, pnginfo=metadata)
    assert actual.read_bytes() != reference.read_bytes()
    result = compare_images(actual, reference)
    assert result.status == "encoding/metadata differs only"
    assert "0/6 differing pixels" in result.detail
    assert "max channel delta 0" in result.detail
    assert result.diff is None


def test_png_rgba_difference_and_artifact(tmp_path):
    reference = tmp_path / "reference.png"
    actual = tmp_path / "actual.png"
    image = Image.new("RGBA", (3, 2), (255, 0, 0, 255))
    image.save(reference)
    image.putpixel((1, 0), (0, 0, 0, 255))
    image.putpixel((2, 1), (255, 0, 0, 125))
    image.save(actual)
    result = compare_images(actual, reference)
    assert result.status == "image/animation differs"
    assert "2/6 differing pixels" in result.detail
    assert "max channel delta 255" in result.detail
    assert list(result.diff.tobytes()) == [0, 255, 0, 0, 0, 130]
    report = GalleryReport(tmp_path / "report")
    report.record(actual, reference)
    summary = report.summary()
    assert "0/1 byte-identical; 1 flagged for review" in summary
    assert "[image/animation differs] actual.png" in summary
    folder = report.directory / "actual"
    assert (folder / "actual.png").read_bytes() == actual.read_bytes()
    assert (folder / "reference.png").read_bytes() == reference.read_bytes()
    assert (folder / "diff-frame-1.png").is_file()
    assert reference.read_bytes() != actual.read_bytes()


def test_size_difference(tmp_path):
    reference, actual = tmp_path / "reference.png", tmp_path / "actual.png"
    Image.new("RGBA", (3, 2), "red").save(reference)
    Image.new("RGBA", (3, 3), "red").save(actual)
    result = compare_images(actual, reference)
    assert result.status == "image/animation differs"
    assert "dimensions differ" in result.detail
    assert "reference 3x2" in result.detail
    assert "actual 3x3" in result.detail
    assert "no same-size frames to compare" in result.detail
    assert result.diff is None


def _gif(path, *, change=False, duration=(100, 200), loop=0, one_frame=False,
         comment=b"reference"):
    frames = [Image.new("RGB", (3, 2), color) for color in ("red", "blue")]
    if change:
        frames[1].putpixel((1, 0), (0, 255, 0))
    frames[0].save(
        path, save_all=True, append_images=[] if one_frame else frames[1:],
        duration=duration[0] if one_frame else list(duration), loop=loop,
        comment=comment,
    )


def test_gif_exact_and_metadata_only(tmp_path):
    reference, actual = tmp_path / "reference.gif", tmp_path / "actual.gif"
    _gif(reference)
    shutil.copyfile(reference, actual)
    assert compare_images(actual, reference).status == "byte-identical"
    _gif(actual, comment=b"changed")
    assert actual.read_bytes() != reference.read_bytes()
    result = compare_images(actual, reference)
    assert result.status == "encoding/metadata differs only"
    assert "0/12 differing pixels" in result.detail


def test_gif_second_frame_differs(tmp_path):
    reference, actual = tmp_path / "reference.gif", tmp_path / "actual.gif"
    _gif(reference)
    _gif(actual, change=True)
    result = compare_images(actual, reference)
    assert result.status == "image/animation differs"
    assert "1/12 differing pixels" in result.detail
    assert "1 changed frame(s)" in result.detail
    assert "max channel delta 255" in result.detail
    assert result.diff_frame == 2


@pytest.mark.parametrize(
    "kwargs, detail",
    [
        ({"duration": (100, 300)}, "1 duration change(s)"),
        ({"one_frame": True}, "frame counts differ"),
        ({"loop": 1}, "loop count 0 -> 1"),
    ],
)
def test_gif_playback_differs(tmp_path, kwargs, detail):
    reference, actual = tmp_path / "reference.gif", tmp_path / "actual.gif"
    _gif(reference)
    _gif(actual, **kwargs)
    result = compare_images(actual, reference)
    assert result.status == "image/animation differs"
    assert detail in result.detail
    assert "0/" in result.detail
    assert result.diff is None


def test_missing_and_unreadable_references_are_advisory(tmp_path):
    reference, actual = tmp_path / "reference.png", tmp_path / "actual.png"
    Image.new("RGB", (2, 2), "red").save(actual)
    report = GalleryReport(tmp_path / "report")
    report.record(actual, reference)
    assert "[missing reference]" in report.summary()
    assert (report.directory / "actual" / "actual.png").is_file()
    reference.write_bytes(b"not an image")
    report.record(actual, reference)
    assert "[comparison error]" in report.summary()
    assert "0/2 byte-identical; 2 flagged for review" in report.summary()


def test_artifact_error_is_advisory(tmp_path):
    reference, actual = tmp_path / "reference.png", tmp_path / "actual.png"
    Image.new("RGB", (2, 2), "red").save(actual)
    directory = tmp_path / "file"
    directory.write_text("not a directory")
    report = GalleryReport(directory)
    report.record(actual, reference)
    assert "[missing reference]" in report.summary()
    assert "artifact error" in report.summary()
