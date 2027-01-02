"""Install and exercise the release artifacts outside the checkout (Python 3.13)."""
from importlib.metadata import metadata
import io
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
import venv

ROOT = Path(__file__).resolve().parents[2]


def check_installed():
    # Only the isolated child imports the package and its runtime dependencies.
    import matplotlib
    import numpy as np
    from packaging.requirements import Requirement

    matplotlib.use("Agg")
    from matplotlib.patheffects import Normal
    import matplotlib.pyplot as plt

    import curved_text

    source = Path(curved_text.__file__).resolve()
    assert source.is_relative_to(Path(sysconfig.get_path("purelib")).resolve()), source
    with (ROOT / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    info = metadata("curved-text")
    assert info["Name"] == project["name"]
    assert curved_text.__version__ == info["Version"] == project["version"]
    assert info["Author"] == ", ".join(a["name"] for a in project["authors"])
    assert info["Requires-Python"] == project["requires-python"]
    requires = [Requirement(r) for r in info.get_all("Requires-Dist", [])]
    runtime = {r for r in requires
               if r.marker is None or r.marker.evaluate({"extra": ""})}
    assert runtime == {Requirement(r) for r in project["dependencies"]}, runtime

    fig, ax = plt.subplots()
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()
    label = curved_text.curved_text(ax, [0, .5, 1], [.3, .6, .3], r"Label $x^2$",
                                    pos=.5, anchor="center")
    assert isinstance(label, curved_text.CurvedText)
    fig.canvas.draw()
    extent = label.get_window_extent(fig.canvas.get_renderer())
    assert np.isfinite(extent.extents).all() and extent.width > 0 and extent.height > 0
    assert np.asarray(fig.canvas.buffer_rgba())[..., :3].min() < 128

    # A pass-through path effect sees only label outlines, excluding the page.
    # Normalize to axes coordinates since vector backends draw at 72 dpi.
    bounds = []

    class RecordGlyphs(Normal):
        def draw_path(self, renderer, gc, tpath, affine, rgbFace=None):
            bounds.append(tpath.get_extents(affine - ax.transAxes))
            return super().draw_path(renderer, gc, tpath, affine, rgbFace)

    label.set_path_effects([RecordGlyphs()])
    for fmt in ("png", "svg", "pdf", "ps", "eps"):
        bounds.clear()
        out = io.BytesIO()
        fig.savefig(out, format=fmt)
        assert out.tell() > 0, fmt
        # Five letters and one math run. The intervening space has no ink.
        assert len(bounds) == 6, (fmt, bounds)
        for box in bounds:
            assert 0 < box.x0 < box.x1 < 1 and 0 < box.y0 < box.y1 < 1, (fmt, box)
    plt.close(fig)
    print(f"Verified {source} ({info['Version']}, {info['Author']})")


def check_distributions(directory):
    for suffix in (".whl", ".tar.gz"):
        # Reject missing or stale extra artifacts. Never resolve a name from PyPI.
        artifact, = directory.resolve().glob(f"*{suffix}")
        print(f"Testing {artifact.name}", flush=True)
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            if root.is_relative_to(ROOT):
                raise SystemExit("Set the temporary directory outside the checkout")
            env = root / "env"
            venv.create(env, with_pip=True)
            python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            # -I also ignores PYTHONPATH, user site packages and the script directory.
            for args in (["-m", "pip", "install", "--no-cache-dir", str(artifact)],
                         ["-m", "pip", "check"],
                         [str(Path(__file__).resolve()), "--installed"]):
                subprocess.run([python, "-I", *args], cwd=root, check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--installed"]:
        check_installed()
    else:
        check_distributions(ROOT / "dist")
