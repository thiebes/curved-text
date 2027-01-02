"""Shared test setup: force a headless backend before pyplot is imported."""
import os
from pathlib import Path
import shutil

import matplotlib
import pytest

from gallery_base import load_example
from gallery_compare import GalleryReport

matplotlib.use("Agg")


def pytest_configure(config):
    config.addinivalue_line("markers", "latex: needs a working LaTeX installation")


def pytest_runtest_setup(item):
    if item.get_closest_marker("latex") is None:
        return
    for tool in ("latex", "kpsewhich"):
        if shutil.which(tool) is None:
            message = f"usetex needs {tool}"
            if os.environ.get("CURVED_TEXT_GALLERY_COMPLETE"):
                pytest.fail(message)
            pytest.skip(message)


def pytest_addoption(parser):
    parser.addoption(
        "--gallery-compare", metavar="BASE_CHECKOUT", default=None,
        help="Render the given base checkout and report advisory gallery differences.",
    )


@pytest.fixture(scope="session")
def gallery_report(request, tmp_path_factory):
    base = (request.config.getoption("--gallery-compare")
            or os.environ.get("CURVED_TEXT_GALLERY_BASE"))
    if not base:
        return None
    directory = os.environ.get("CURVED_TEXT_GALLERY_REPORT_DIR")
    report = GalleryReport(Path(directory) if directory else None)
    request.config._gallery_report = report
    examples = Path(__file__).resolve().parents[1] / "examples"
    head_modules = load_example(examples, "generate_all").MODULES
    report.prepare_base(
        Path(base), tmp_path_factory.mktemp("gallery-base"), head_modules,
        expected_sha=os.environ.get("CURVED_TEXT_GALLERY_BASE_SHA"),
    )
    return report


def pytest_terminal_summary(terminalreporter, config):
    report = getattr(config, "_gallery_report", None)
    if report is None:
        return
    terminalreporter.section("gallery comparison (advisory)")
    summary = report.summary()
    terminalreporter.write_line(summary.rstrip())
    if report.directory is not None:
        try:
            (report.directory / "report.txt").write_text(summary, encoding="utf-8")
        except Exception as exc:
            terminalreporter.write_line(f"Could not save gallery report: {exc}")
