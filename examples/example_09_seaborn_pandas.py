"""A seaborn figure with direct labels.

pandas reads the ``Stocks.csv`` sample data, and seaborn draws two stock market
indexes in its ``whitegrid`` theme, applied in a context so it does not change
other figures, with Matplotlib's bundled DejaVu Sans font for reproducible
font selection across systems. The script skips its figure when seaborn or
pandas is missing, or when matplotlib is too old to include ``Stocks.csv``.
"""
from __future__ import annotations

import os

import matplotlib as mpl

from curved_text import curved_text
from _style import TEXT, figure, sample_data, save, smooth_path

# Column, label, colour of the line and its label, the dates the label rides
# (centred on them), and its offset in points: positive above the line,
# negative below.
SERIES = [
    ("^IXIC", "NASDAQ Composite", TEXT["blue"], ("2010-01-01", "2017-01-01"),
     8.0),
    ("^GSPC", "S&P 500", TEXT["gold"], ("2010-01-01", "2017-01-01"), -8.0),
]
WINDOW_MONTHS = 12
# The standard deviation, in months, of the Gaussian that smooths each label's
# path (see ``smooth_path``): about the width of a letter on this axis.
LABEL_SMOOTHING_MONTHS = 3.0


def make(images_dir):
    try:
        import pandas as pd
        import seaborn as sns
    except ImportError:
        print("  (skipped 09_seaborn_pandas: seaborn/pandas not installed)")
        return None

    path = sample_data("Stocks.csv")
    if path is None:
        print("  (skipped 09_seaborn_pandas: this matplotlib has no Stocks.csv)")
        return None
    # Without the dividend-date rows, which have no prices, and without a row
    # that repeats the one before it, as the file's last row repeats June 2022.
    stocks = (pd.read_csv(path, comment="#", parse_dates=["Date"])
              .dropna(how="all", subset=[column for column, *_ in SERIES])
              .set_index("Date"))
    previous = stocks.shift()
    repeats = ((stocks == previous) | (stocks.isna() & previous.isna())).all(axis=1)
    stocks = stocks[~repeats]
    # A rolling mean over the window, dated at the middle of the window.
    smoothed = stocks.rolling(WINDOW_MONTHS, center=True).mean()
    long_form = (smoothed[[column for column, *_ in SERIES]]
                 .reset_index()
                 .melt(id_vars="Date", var_name="series", value_name="level")
                 .dropna())

    # Seaborn's default list prefers Arial where installed. Use matplotlib's
    # bundled font instead, and restore all rcParams (including figure's font
    # size) when this example finishes.
    with mpl.rc_context(), sns.axes_style("whitegrid", rc={
            "font.family": ["sans-serif"], "font.sans-serif": ["DejaVu Sans"]}):
        fig = figure(17, 9, font_size=9)
        ax = fig.subplots()
        sns.lineplot(data=long_form, x="Date", y="level", hue="series",
                     palette={column: color for column, _, color, *_ in SERIES},
                     linewidth=2, legend=False, ax=ax)
        for column, label, color, (start, end), offset in SERIES:
            line_values = smoothed[column].dropna()
            label_path = pd.Series(
                smooth_path(line_values, LABEL_SMOOTHING_MONTHS),
                index=line_values.index).loc[start:end]
            curved_text(ax, label_path.index, label_path.to_numpy(), label,
                        pos=0.5, anchor="center", offset=offset, color=color,
                        fontsize=9)
        ax.set_xlabel("")
        ax.set_ylabel("index level")
        sns.despine(ax=ax)

        path = os.path.join(images_dir, "09_seaborn_pandas.png")
        return save(fig, path)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "images")
    os.makedirs(out, exist_ok=True)
    print(make(out))
