# Contributing

Bug reports, feature requests, and pull requests are welcome. By participating
you agree to abide by the [Code of Conduct](CODE_OF_CONDUCT.md).

See the [authorship policy](AUTHORSHIP.md) for how contributions are recognized
and how software authorship is determined, and the [contributor list](CONTRIBUTORS.md)
for acknowledgment of contributions.

## Reporting issues

Open an issue on the [issue tracker](https://github.com/thiebes/curved-text/issues).
For a bug, please include a short script that reproduces the problem, the
matplotlib and numpy versions, and what you expected to see.

## Development install

Clone the repository, create a virtual environment so the install does not
touch your system packages, and install the package in editable mode with the
test and example dependencies:

```bash
git clone https://github.com/thiebes/curved-text
cd curved-text
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate (cmd) or .venv\Scripts\Activate.ps1 (PowerShell)
python -m pip install -e ".[test,examples]"
```

## Design notes

Read the [design notes](docs/design.md) before you change placement,
layout, the conversion of the curve, or the typesetting of math. They state
the decisions the code depends on, and the reasons for them. Update them when
a change alters the design. The "Rules for changes" section lists the
constraints that protect it.

### Where documentation lives

Each topic has one owner page. Keep the full text there and link to it from the
others.

- [README.md](README.md) is also the PyPI page, so its links to the site, the
  Gallery, and images are absolute URLs.
- [docs/usetex.md](docs/usetex.md) owns the usetex content for users.
- [examples/README.md](examples/README.md) is the Gallery.
- The docstrings in `src/curved_text/_core.py` own the parameter reference.
- [docs/api.md](docs/api.md) defines the public API contract.
- [docs/compatibility.md](docs/compatibility.md) explains how the contract and
  platform support can change.
- [docs/design.md](docs/design.md) owns the design decisions and their reasons.

## Running the tests

```bash
pytest -q
```

To run one test, or the tests whose names contain a word, use:

```bash
pytest tests/test_core.py::test_anchor_shifts_label_along_curve
pytest -k kern
```

[tests/test_api.py](tests/test_api.py) checks the public contract, including
constructor parity, original text, property updates and failure cleanup.
[tests/test_core.py](tests/test_core.py) covers placement, mathtext, dates
and other units, gaps, kerning, usetex, the casing, crowding, layout,
picking, redraws, exports and input validation. Add regression tests to
the relevant file when you change behavior.

[tests/test_examples.py](tests/test_examples.py) runs every figure script the
gallery lists, so a change that breaks one fails there. A figure whose
requirement is missing is skipped: seaborn and pandas, LaTeX with `dvipng`, or
the `Stocks.csv` sample data, which matplotlib 3.5 does not include. The
`jacksboro_fault_dem.npz` sample data is skipped the same way. Set the
environment variable `CURVED_TEXT_GALLERY_COMPLETE` to `1` to make such a skip
fail instead, as the continuous integration (CI) jobs with gallery extras
do. The module skips itself in a source distribution, which
includes `tests/` but not `examples/`.

For pull requests, the complete-gallery Linux job also compares the gallery
produced by the tested merge commit against the gallery rendered from the
exact PR base commit. Both use the same installed Python packages, backend,
fonts and TeX installation. The base is rendered once in a separate process
from its own source checkout; the candidate images are reused from the
existing smoke tests. To reproduce a comparison locally, select a clean base
checkout and run from the candidate checkout with its test and example
dependencies installed:

```bash
git worktree add --detach /tmp/curved-text-base BASE_SHA
pytest -q --gallery-compare=/tmp/curved-text-base tests/test_examples.py
git worktree remove /tmp/curved-text-base
```

Replace `BASE_SHA` with the commit you want to compare against.

The pytest terminal summary and CI job summary identify byte-identical files,
encoding/metadata-only differences, changed pixels or animation playback,
new, removed or renamed outputs, and unavailable or failed base renders.
For changed files the report gives dimensions, frame counts, changed RGBA
pixel counts and fractions across comparable frames, and the maximum channel
difference (0 to 255). GIF frame counts, durations, and loop counts are compared
as well. CI retains a `gallery-comparison` artifact with the report, actual
and base reference files where available, and a grayscale maximum-channel
difference image for the frame with the most changed pixels where possible
(black means unchanged). To save the same evidence locally, set
`CURVED_TEXT_GALLERY_REPORT_DIR` to a directory before running the comparison.
Each invocation creates its own `run-*` subdirectory, so existing reports
and images are never overwritten or mixed with the new run.

Image differences, base rendering failures, and comparison errors are
advisory only. The existing failures for missing required candidate output or
rendering errors remain blocking. Review flagged differences before accepting
intentional changes. The comparison never rewrites the committed images.
It records the base commit and rendering environment, reducing unrelated
differences from dependency versions. It does not check whether the published
gallery is up to date, or detect changes due solely to a dependency upgrade
shared by both renders. Regenerate committed examples explicitly when needed,
as described below.

For the full Linux suite, install the packages listed in `TEX_PACKAGES` in
[ci.yml](.github/workflows/ci.yml) and add `dvipng` for example 16. Use
the full `cm-super` package. The minimal package can pass the initial
checks but lacks some font sizes used by the literal-character tests.
With the test and example extras installed, check the executables and
fonts before running the suite.

```bash
python .github/scripts/check_tex.py --full --gallery
CURVED_TEXT_GALLERY_COMPLETE=1 python -m pytest -q -rs
```

Inspect the skip summary. Missing TeX tools or preamble fonts can cause
skips. The environment variable makes a missing gallery output fail the
test. See the [LaTeX guide](docs/usetex.md#requirements) for the subset
needed to draw a curved label.

### Continuous integration

Pull requests run these jobs, shown in the checks list under these names:

| Check | What it checks | Fails the build |
| ------- | ------------- | ------------- |
| `lint` | `ruff check .` and `mypy src`, on Python 3.13 | Yes |
| `docs / build` | The documentation builds with warnings as errors | Yes |
| `test (3.9)` through `test (3.12)` | Linux regression tests on each Python version, with optional skips reported | Yes |
| `test (3.13, usetex)` | Full Linux suite, LaTeX, all 28 gallery outputs and the advisory comparison on pull requests | Yes |
| `floor` | Python 3.9 with NumPy 1.20.0, Matplotlib 3.5.0 and LaTeX | Yes |
| `platform (windows-latest)`, `platform (macos-latest)` | Python 3.13, stable Matplotlib, Agg, non-TeX suite, all gallery examples and selected LaTeX tests | Yes |
| `build` | Build both distributions with the hash-pinned publishing tools | Yes |
| `distributions (ubuntu-latest)`, `distributions (windows-latest)`, `distributions (macos-latest)` | Separate wheel and source installs on Python 3.13 using the same two artifacts | Yes |
| `prerelease` | The suite against the newest matplotlib pre-release | No: a failure does not turn the pull request red, so read the job log |

Keep the Linux matrix in sync with the Python classifiers in `pyproject.toml`.
To reproduce the minimum versions, use a fresh Python 3.9 environment with
the Linux TeX packages above. The pandas pin is a test dependency compatible
with NumPy 1.20.0.

```bash
python -m pip install -e ".[test]" numpy==1.20.0 matplotlib==3.5.0 pandas==1.4.4
python .github/scripts/check_tex.py --full
python -m pytest -q -rs
```

Older Matplotlib versions can lack shaping, language and legend features
or sample data. Jobs without the gallery extras can also skip seaborn.
Inspect the `-rs` summary for unexpected skips. On Windows and macOS, install
`.[test,examples]` and set `CURVED_TEXT_GALLERY_COMPLETE=1`. Run
`python -m pytest -q -rs -m "not latex"` for the regression suite and 27
examples. The `latex` marker distinguishes tests that need real TeX tools
from tests that simulate them. The platform jobs install TinyTeX, run
`python .github/scripts/check_tex.py --gallery` and require the six cases
listed in [ci.yml](.github/workflows/ci.yml), including example 16. A missing
tool, required font or gallery output fails the job. Only the Linux job
compares gallery bytes, within a single environment.

To reproduce the distribution checks, start with an empty `dist/` directory
and a clean Python 3.13 environment. The helper creates two temporary virtual
environments outside the checkout. Each uses an isolated Python interpreter
to check the installed package location, metadata, dependencies, and a mixed
text and math label in PNG, SVG, PDF, PS and EPS.

```bash
python -m pip install --require-hashes -r .github/requirements/publish.txt
python -m build --no-isolation
python .github/scripts/check_distributions.py
```

## Linting and type checking

The project uses [ruff](https://docs.astral.sh/ruff/) for linting and
[mypy](https://mypy-lang.org/) for type checking. Install them and run both
before opening a pull request:

```bash
pip install ruff mypy
ruff check .
mypy src
```

Both also run in CI.

## Regenerating the example gallery

The figures under [examples/images/](examples/images/) are produced by the
scripts in [examples/](examples/). If a change affects the rendered output,
regenerate them so the gallery stays in sync:

```bash
python examples/generate_all.py
```

For comparison with the committed gallery, use `matplotlib==3.10.9` in a
separate environment. Font selection, TeX, other dependencies and image
encoding can still change the files. A byte difference alone does not tell
you whether any pixels changed.

To inspect a new render without overwriting tracked files, use a fresh
output directory. Run these commands from the repository root.

```bash
mkdir ../gallery-review
python tests/gallery_base.py . ../gallery-review
```

Check `../gallery-review/manifest.json` for an output file for every script.
The helper records skips and errors in the manifest, so a successful exit
alone is insufficient. Compare each output with its counterpart under
`examples/images/`, including the frames and timing of the animation.
Check the script, caption and alt text against the figure. Explain any
intentional differences and commit only the affected assets.

Regenerating needs the `examples` extra (seaborn and pandas) for the one
integration figure. It needs a LaTeX installation with `dvipng` for the usetex
figure. It needs a matplotlib that includes the `Stocks.csv` sample data (3.5
does not) for the seaborn, stock price, and measured data figures, and the
`jacksboro_fault_dem.npz` sample data for the topographic map. Each of those
scripts skips its figure when its requirement is missing, so the other figures
still regenerate.

To add a figure:

1. Write `examples/example_NN_name.py` with a `make(images_dir)` function that
   saves the figure into `images_dir` as `NN_name.png` (or `NN_name.gif` for
   an animation) and returns that path, or returns `None` when an optional
   requirement is missing. Use the next free number `NN`. Take the colors, the
   figure size, and the save call from `examples/_style.py`, so that the figure
   follows the gallery's house style (see the House style section of
   [examples/README.md](examples/README.md)).
2. Add the module name to `MODULES` in `examples/generate_all.py`.
   `tests/test_examples.py` then runs it.
3. Run `python examples/generate_all.py` and commit the new image.
4. Add an entry to [examples/README.md](examples/README.md): a `###` heading in
   one of the `##` groups, a short paragraph, the image, and a link to the
   script. The image's alt text says what the figure shows and gives the values
   that appear only inside the image. Use absolute links under
   `https://raw.githubusercontent.com/thiebes/curved-text/main/examples/images/`
   for images and `https://github.com/thiebes/curved-text/blob/main/examples/`
   for scripts. Check new assets locally before merging.

## Building the documentation

The documentation is built with [Sphinx](https://www.sphinx-doc.org/). Install
the docs dependencies and build the HTML locally with the flags that CI uses,
so that a warning fails the build on your machine too:

```bash
python -m pip install -e ".[docs]"
sphinx-build -W --keep-going -b html docs docs/_build/html
```

Open `docs/_build/html/index.html` to preview. Check the rendered API
reference, run the edited examples and follow links to changed sections.
For absolute links to the project site, check the corresponding local HTML
page and section anchor. The live site still shows the previous version
until the Pages workflow deploys the changes from `main`.

## Dependencies and workflows

The `docs` job installs the pinned, hash-checked requirements in
`.github/requirements/docs.txt`, and then installs the project with
`--no-index`. If you change the `docs` extra, a runtime dependency, or the
`[build-system]` requirement in `pyproject.toml`, regenerate that file, or the
job fails. The header of the file gives the command, which needs
[uv](https://docs.astral.sh/uv/) and a file `docs.in` that the repository does
not contain. Create `docs.in` at the repository root with the single line
`setuptools>=77.0.0`, run the command from the header, and commit only the
regenerated `docs.txt`. The file `publish.txt` follows the same pattern, with
`build` and `setuptools>=77.0.0` on separate lines in `publish.in`.

The actions in `.github/workflows/` are pinned to commit SHAs (the identifiers
of exact commits), each with a comment that names the version. Keep that form
when you edit a workflow. Dependabot proposes monthly updates to the pinned
requirement files (`docs.txt` and `publish.txt`) and to the actions. The `uv`
version that CI installs is the exception: it is set by hand in `UV_VERSION`
in `ci.yml`.

## Pull requests

- Branch off `main` and keep each pull request focused on a single change.
- For changes to the API, rendering or platform support, include a compatibility
  assessment in the pull request. Follow the
  [compatibility policy](docs/compatibility.md#reviewing-changes).
- Add or update tests for any behavior change, and update the docstrings and
  the relevant docs or example when the public API or rendered output changes.
- Add a short entry to [CHANGELOG.md](CHANGELOG.md) under the `## Unreleased`
  heading, describing the change from a user's point of view. If the heading is
  missing, add it above the newest version, with `### Added`, `### Changed`, or
  `### Fixed` subheadings, as the file does.
- Make sure `pytest`, `ruff check .`, `mypy src`, and the documentation build
  all pass. Run the suite against the lowest supported matplotlib when the
  change depends on the matplotlib version.

## Releasing

For 1.0.0, follow the [release checklist](https://github.com/thiebes/curved-text/issues/108).
The maintainer [approved the compatibility policy](https://github.com/thiebes/curved-text/pull/112#issuecomment-8297319345)
in #112. Obtain separate maintainer approval to cut the release.
In the 1.0.0 release pull request, remove the temporary development notice
from the README, describe the clone as an option for development, and
restore the version-based site title in `docs/conf.py`.

The maintainer makes releases. Open a release pull request that:

- Updates `version` in `pyproject.toml`.
- Updates `version` and `date-released` in `CITATION.cff` with the release
  version and actual release date. Keep the concept DOI unchanged.
- Renames the `## Unreleased` heading in [CHANGELOG.md](CHANGELOG.md) to
  exactly `## X.Y.Z`. The workflow finds the release notes by that line, so
  a date in the heading gives empty notes.
- Checks that the author names and order match in `CITATION.cff`,
  `.zenodo.json` (creators), and `pyproject.toml` (authors). Update them
  together when authorship changes, using the authors' agreed citation names
  and ORCIDs where the metadata format supports them. Preserve the
  [authorship order](AUTHORSHIP.md#authorship-order). Update the contributor
  acknowledgments as appropriate. Follow the [authorship policy](AUTHORSHIP.md)
  and obtain the contributor's consent before adding them as an author.
  Use name-only entries for `authors` in `pyproject.toml` so the generated
  `Author` metadata preserves their order; put the maintainer contact
  information in `maintainers`.

The DOI in `CITATION.cff` and the README badge is the Zenodo concept DOI for
the project. Preserve it across releases; every archived version has its own
DOI that researchers can use to identify the specific release.

After the pull request is merged and CI on `main` passes, tag the merge commit
with an annotated tag and push the tag:

```bash
git tag -a vX.Y.Z -m "Release X.Y.Z" <merge commit>
git push origin vX.Y.Z
```

The tag starts the publish workflow. The workflow stops if the tag does not
match the version in `pyproject.toml`; a manual run from a branch stops too,
because a branch has no version tag. Otherwise it builds the distribution and
publishes it to the Python Package Index (PyPI) through trusted publishing from
the `pypi` environment. It then creates the matching GitHub release from the
CHANGELOG section for that version.

Watch the Publish run in the Actions tab, then check the new version on PyPI
and the GitHub release. When the Zenodo archive of the release appears, verify
its version, creator list and order, and version-specific DOI. Preserve the
authorship metadata of previous releases except when correcting an error in
the record itself. If you add an image or text to the release page by
hand, do it after the run, because a re-run replaces the release notes with the
CHANGELOG section. If the version check fails, nothing is published: delete the
tag locally and on the remote, fix the version, and tag again. A version that
is already on PyPI cannot be replaced, so the fix is the next version.
