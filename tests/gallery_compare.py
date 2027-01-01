"""Advisory byte and decoded-pixel comparisons for the gallery smoke test."""
# Developed with AI assistance under maintainer review; see the
# "Development and AI use" section of the README.
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import shutil
import subprocess
from typing import Optional
import zlib

import matplotlib as mpl
from matplotlib import ft2font
import numpy as np
from PIL import Image

# Keep in sync with the gallery regeneration instructions in CONTRIBUTING.md.
REFERENCE_MATPLOTLIB = "3.10.9"


@dataclass
class Comparison:
    status: str
    detail: str = ""
    diff: Optional[Image.Image] = None
    diff_frame: int = 0


def compare_images(actual: Path, reference: Path) -> Comparison:
    """Compare file bytes, then all decoded RGBA frames and GIF playback."""
    if not reference.is_file():
        return Comparison("missing reference", str(reference.name))
    if actual.read_bytes() == reference.read_bytes():
        return Comparison("byte-identical")

    with Image.open(actual) as a, Image.open(reference) as r:
        # Pillow's sequential seek decodes GIF frames onto their logical canvas
        # (including the disposal and transparency of preceding frames).
        na, nr = a.n_frames, r.n_frames
        size_a, size_r = a.size, r.size
        loop_a, loop_r = a.info.get("loop"), r.info.get("loop")
        changed = compared = changed_frames = max_delta = 0
        duration_changes = 0
        first_duration_change = ""
        diff = None
        diff_frame = 0
        most_changed = 0
        same_size = size_a == size_r

        for i in range(min(na, nr)):
            a.seek(i)
            r.seek(i)
            if a.info.get("duration") != r.info.get("duration"):
                duration_changes += 1
                if not first_duration_change:
                    first_duration_change = (
                        f"first at frame {i + 1}: {r.info.get('duration')} -> "
                        f"{a.info.get('duration')} ms"
                    )
            if a.size != r.size:
                same_size = False
                continue
            # Signed subtraction avoids wrapping on uint8. One changed pixel
            # means any of its four channels changed, including alpha.
            ap = np.asarray(a.convert("RGBA"), dtype=np.int16)
            rp = np.asarray(r.convert("RGBA"), dtype=np.int16)
            delta = np.abs(ap - rp).max(axis=2)
            n = int(np.count_nonzero(delta))
            compared += delta.size
            changed += n
            max_delta = max(max_delta, int(delta.max()))
            changed_frames += int(n > 0)
            if n > most_changed:
                most_changed = n
                diff_frame = i + 1
                diff = Image.fromarray(delta.astype(np.uint8))

    # Report the denominator only for the overlapping, same-size frames.
    # A size or frame-count change is itself a difference even if every
    # comparable pixel is identical.
    detail = (
        f"reference {size_r[0]}x{size_r[1]}, {nr} frame(s); "
        f"actual {size_a[0]}x{size_a[1]}, {na} frame(s)"
    )
    if compared:
        detail += (
            f"; {changed:,}/{compared:,} differing pixels "
            f"({changed / compared:.4%}), {changed_frames} changed frame(s), "
            f"max channel delta {max_delta}"
        )
    else:
        detail += "; no same-size frames to compare"
    if not same_size:
        detail += "; dimensions differ"
    if na != nr:
        detail += "; frame counts differ"
    if duration_changes:
        detail += f"; {duration_changes} duration change(s) ({first_duration_change})"
    if loop_a != loop_r:
        detail += f"; loop count {loop_r} -> {loop_a}"
    if diff is not None:
        detail += f"; diff image: frame {diff_frame} (most changed pixels)"

    if changed or not same_size or na != nr or duration_changes or loop_a != loop_r:
        return Comparison("image/animation differs", detail, diff, diff_frame)
    return Comparison("encoding/metadata differs only", detail)


def rendering_environment() -> str:
    packages = []
    for package in ("matplotlib", "numpy", "Pillow", "seaborn", "pandas"):
        try:
            packages.append(f"{package} {version(package)}")
        except PackageNotFoundError:
            packages.append(f"{package} not installed")
    tools = []
    for executable in ("latex", "dvipng"):
        try:
            output = subprocess.run(
                [executable, "--version"], capture_output=True, text=True,
                timeout=5, check=True,
            ).stdout.splitlines()
            tools.append(output[0] if output else f"{executable}: version unavailable")
        except (OSError, subprocess.SubprocessError):
            tools.append(f"{executable}: version unavailable")
    return (
        f"Python {platform.python_version()}, {platform.platform()}\n"
        f"{', '.join(packages)}\n"
        f"Backend {mpl.get_backend()}, FreeType {ft2font.__freetype_version__}, "
        f"zlib {zlib.ZLIB_RUNTIME_VERSION}\n"
        f"{'; '.join(tools)}\n"
        f"Gallery reference matplotlib: {REFERENCE_MATPLOTLIB}"
    )


class GalleryReport:
    """Collect advisory results, optionally retaining evidence for review."""

    def __init__(self, directory: Optional[Path] = None):
        self.directory = directory
        self.results = []

    def record(self, actual: Path, reference: Path) -> None:
        # Comparison and evidence collection should never turn a successfully
        # rendered gallery image into a failing smoke test.
        try:
            result = compare_images(actual, reference)
        except Exception as exc:
            result = Comparison("comparison error", f"{type(exc).__name__}: {exc}")

        if self.directory is not None and result.status != "byte-identical":
            try:
                folder = self.directory / actual.stem
                folder.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(actual, folder / f"actual{actual.suffix}")
                if reference.is_file():
                    shutil.copyfile(reference, folder / f"reference{reference.suffix}")
                if result.diff is not None:
                    result.diff.save(folder / f"diff-frame-{result.diff_frame}.png")
            except Exception as exc:
                result.detail += f"; artifact error: {type(exc).__name__}: {exc}"
        line = f"[{result.status}] {actual.name}: {result.detail}".rstrip(": ")
        self.results.append((result.status, line))

    def summary(self) -> str:
        try:
            environment = rendering_environment()
        except Exception as exc:
            environment = (
                f"Rendering environment unavailable: {type(exc).__name__}: {exc}"
            )
        identical = sum(status == "byte-identical" for status, _ in self.results)
        return "\n".join([
            "Gallery image comparison (advisory; differences do not fail tests)",
            environment,
            f"{identical}/{len(self.results)} byte-identical; "
            f"{len(self.results) - identical} flagged for review.",
            *(line for _, line in self.results),
        ]) + "\n"
