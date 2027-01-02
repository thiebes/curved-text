"""Tests for the advisory gallery comparison, using tiny synthetic images."""
# Developed with AI assistance under maintainer review; see the
# "Development and AI use" section of the README.
import shutil
import subprocess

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


def test_report_sessions_do_not_reuse_artifacts(tmp_path):
    reference, actual = tmp_path / "reference.png", tmp_path / "actual.png"
    Image.new("RGB", (2, 2), "red").save(reference)
    Image.new("RGB", (2, 2), "blue").save(actual)
    root = tmp_path / "reports"
    first = GalleryReport(root)
    first.record(actual, reference)
    old = first.directory / "actual" / "actual.png"
    assert old.is_file()
    old_bytes = old.read_bytes()

    shutil.copyfile(reference, actual)
    second = GalleryReport(root)
    second.record(actual, reference)
    assert first.directory != second.directory
    assert not list(second.directory.iterdir())
    assert old.read_bytes() == old_bytes
    assert "1/1 byte-identical; 0 flagged for review" in second.summary()


@pytest.mark.skipif(shutil.which("git") is None, reason="git unavailable")
def test_base_source_inventory_and_comparison(tmp_path):
    checkout = tmp_path / "base Δ"
    package = checkout / "src" / "curved_text"
    package.mkdir(parents=True)
    (package / "__init__.py").write_bytes(b"COLOR = 'red'\r\n")
    examples = checkout / "examples"
    examples.mkdir()
    names = ["same", "changed", "removed", "broken", "renamed"]
    (examples / "generate_all.py").write_text(f"MODULES = {names!r}\n",
                                              encoding="utf-8")
    for name in names:
        if name == "broken":
            script = "def make(output):\n    raise RuntimeError('base failure')\n"
        else:
            script = (
                "from pathlib import Path\n"
                "from PIL import Image\n"
                "from curved_text import COLOR\n"
                "def make(output):\n"
                "    print('rendering Δ')\n"
                f"    path = Path(output) / '{name}.png'\n"
                "    Image.new('RGB', (2, 2), COLOR).save(path)\n"
                "    return str(path)\n"
            )
        (examples / f"{name}.py").write_text(script, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(checkout)], check=True)
    subprocess.run(["git", "-C", str(checkout), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(checkout), "-c", "user.name=Test",
         "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false",
         "commit", "-qm", "base"], check=True,
    )
    sha = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True,
    ).strip()
    output = tmp_path / "base-output"
    output.mkdir()
    report = GalleryReport(tmp_path / "report")
    head_names = ["same", "changed", "new", "broken", "renamed"]
    report.prepare_base(checkout, output, head_names, expected_sha=sha)
    assert not report.base_error
    assert report.base_commit == sha
    for name in head_names:
        actual = tmp_path / ("renamed_new.png" if name == "renamed" else f"{name}.png")
        Image.new("RGB", (2, 2), "blue" if name == "changed" else "red").save(actual)
        report.record_example(name, actual)
    summary = report.summary()
    assert "[byte-identical] same.png" in summary
    assert "[image/animation differs] changed.png" in summary
    assert "[removed example] removed" in summary
    assert "[new example] new.png" in summary
    assert "[base render error] broken.png: RuntimeError: base failure" in summary
    assert "[output renamed] renamed_new.png" in summary
    assert "1/6 byte-identical; 5 flagged for review" in summary
    assert (report.directory / "removed" / "reference.png").is_file()
    assert (report.directory / "new" / "actual.png").is_file()

    # A checkout at the wrong revision must not silently become the baseline.
    wrong = GalleryReport()
    wrong.prepare_base(checkout, output, head_names, expected_sha="0" * 40)
    wrong.record_example("same", tmp_path / "same.png")
    assert "expected base" in wrong.summary()
    assert "[base unavailable]" in wrong.summary()
