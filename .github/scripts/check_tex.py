"""Fail before pytest can skip a required TeX tool or preamble font."""
import argparse
import shutil
import subprocess

from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextToPath

parser = argparse.ArgumentParser()
parser.add_argument("--gallery", action="store_true", help="check TeX ticks")
parser.add_argument("--full", action="store_true", help="check Linux fonts")
args = parser.parse_args()

tools = ["latex", "kpsewhich"]
if args.gallery:
    tools.append("dvipng")
for tool in tools:
    if not shutil.which(tool):
        raise SystemExit(f"Required TeX executable missing from PATH: {tool}")
    subprocess.run([tool, "--version"], check=True)

files = ["type1cm.sty", "type1ec.sty", "cmr10.pfb", "cmss10.pfb", "cmmi10.pfb"]
if args.full:
    files += ["cmtt12.pfb", "lmodern.sty", "lmss17.pfb", "mathptmx.sty",
              "times.sty", "utmr8a.pfb", "helvet.sty", "uhvr8a.pfb"]
for name in files:
    result = subprocess.run(["kpsewhich", name], capture_output=True)
    if result.returncode or not result.stdout.strip():
        raise SystemExit(f"kpsewhich cannot find {name}")

# Exercise matplotlib's actual preamble, escaping and DVI outline extraction.
sample = (r"a\% \textless{}\textgreater{}\textbar{}"
          r"\textbackslash{}\textasciitilde{} $\sqrt{x}$")
vertices, _ = TextToPath().get_text_path(FontProperties(), sample, ismath="TeX")
if not len(vertices):
    raise SystemExit("TeX produced an empty outline")
