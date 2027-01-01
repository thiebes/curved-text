"""Render a checked-out base gallery in a separate Python process.

Both the base renderer and the candidate smoke test use the same loading
and rendering helpers. Only the base is rendered by this script.
"""
# Developed with AI assistance under maintainer review; see the
# "Development and AI use" section of the README.
import importlib.util
import json
from pathlib import Path
import sys


def load_example(examples, name):
    """Load an example module from the given checkout."""
    spec = importlib.util.spec_from_file_location(name, examples / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def draw_example(examples, name, output):
    import matplotlib as mpl
    import matplotlib.pyplot as plt

    try:
        with mpl.rc_context():
            # Start both renders from the same defaults, even if an earlier
            # test or example changed a global rcParam.
            mpl.rcdefaults()
            return load_example(examples, name).make(str(output))
    finally:
        plt.close("all")


def render_base(checkout, output):
    """Write a manifest, including failures, beside the temporary base images."""
    import matplotlib as mpl

    mpl.use("Agg")
    examples = checkout / "examples"
    # The candidate is installed editable in the shared environment. Explicitly
    # select the base source and verify the imported package really came from it.
    source = checkout / "src"
    sys.path.insert(0, str(examples))
    sys.path.insert(0, str(source))
    import curved_text

    if not Path(curved_text.__file__).resolve().is_relative_to(source.resolve()):
        raise RuntimeError(
            f"Base import resolved outside {source}: {curved_text.__file__}"
        )

    results = {}
    for name in load_example(examples, "generate_all").MODULES:
        try:
            target = output / name
            target.mkdir()
            path = draw_example(examples, name, target)
            if path is None:
                raise RuntimeError("optional dependency or sample data unavailable")
            path = Path(path)
            if path.parent != target or path.stat().st_size == 0:
                raise RuntimeError("missing, empty or misplaced base gallery output")
            results[name] = {"file": str(path.relative_to(output))}
        except Exception as exc:
            results[name] = {"error": f"{type(exc).__name__}: {exc}"}
    (output / "manifest.json").write_text(json.dumps(results), encoding="utf-8")


if __name__ == "__main__":
    render_base(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
