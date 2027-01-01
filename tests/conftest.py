"""Shared test setup: force a headless backend before pyplot is imported."""
import os
from pathlib import Path

import matplotlib
import pytest

from gallery_compare import GalleryReport

matplotlib.use("Agg")


def pytest_addoption(parser):
    parser.addoption(
        "--gallery-compare", action="store_true", default=False,
        help="Report gallery image differences without failing the smoke tests.",
    )


@pytest.fixture(scope="session")
def gallery_report(request):
    if not (request.config.getoption("--gallery-compare")
            or os.environ.get("CURVED_TEXT_GALLERY_COMPARE")):
        return None
    directory = os.environ.get("CURVED_TEXT_GALLERY_REPORT_DIR")
    report = GalleryReport(Path(directory) if directory else None)
    request.config._gallery_report = report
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
            report.directory.mkdir(parents=True, exist_ok=True)
            (report.directory / "report.txt").write_text(summary, encoding="utf-8")
        except Exception as exc:
            terminalreporter.write_line(f"Could not save gallery report: {exc}")
