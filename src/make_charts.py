"""Build the README charts (PNG) from the PostgreSQL views into dashboard/."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sqlalchemy import create_engine

from load_db import DB_URL

OUT_DIR = "dashboard"
BLUE, ORANGE, RED, GREY = "#257de0", "#f47230", "#ec4647", "#9a9a9a"
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT_2,
    "xtick.color": TEXT_2, "ytick.color": TEXT_2, "axes.titleweight": "bold",
    "axes.titlesize": 12, "axes.titlecolor": TEXT, "axes.spines.top": False,
    "axes.spines.right": False, "figure.dpi": 150, "savefig.bbox": "tight",
})


def latest_period(engine):
    return pd.read_sql("SELECT MAX(period) AS p FROM insurer_period", engine)["p"][0]


def chart_market_share(engine, period):
    """Top-10 non-life insurers by GWP share."""
    df = pd.read_sql(f"""
        SELECT insurer, 100 * gwp / SUM(gwp) OVER () AS share
        FROM insurer_period WHERE period = '{period}' AND line = 'non-life'
        ORDER BY gwp DESC LIMIT 10""", engine).iloc[::-1]

    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.barh(df["insurer"], df["share"], color=BLUE, height=0.6)
    for y, v in enumerate(df["share"]):
        ax.text(v + 0.3, y, f"{v:.1f}%", va="center", color=TEXT, fontsize=9)
    ax.set_title(f"Non-life market share by gross written premium, {period} (H1 YTD)", loc="left")
    ax.set_xlabel("Share of non-life GWP (%)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.savefig(f"{OUT_DIR}/market_share_nonlife.png")
    plt.close(fig)


def chart_actual_vs_expected(engine, period):
    """A/E ratio per insurer with enough volume, one panel per line, coloured by flag."""
    df = pd.read_sql(f"""
        SELECT line, insurer, ae_ratio, ae_flag
        FROM insurer_ae WHERE period = '{period}'""", engine)
    colors = {"adverse": RED, "favourable": BLUE, "in line": GREY}

    fig, axes = plt.subplots(1, 2, figsize=(11, 5.2))
    for ax, line in zip(axes, ["non-life", "life"]):
        d = df[(df["line"] == line) & df["ae_flag"].isin(colors)].sort_values("ae_ratio")
        n_small = ((df["line"] == line) & ~df["ae_flag"].isin(colors)).sum()
        ax.axvspan(0.85, 1.15, color="#f3f3f3", zorder=0)
        ax.axvline(1, color=TEXT_2, linewidth=1, linestyle="--", zorder=1)
        ax.barh(d["insurer"], d["ae_ratio"], height=0.6, zorder=2,
                color=[colors[f] for f in d["ae_flag"]])
        for y, v in enumerate(d["ae_ratio"]):
            ax.text(v + 0.02, y, f"{v:.2f}", va="center", color=TEXT, fontsize=8)
        ax.set_title(f"{line.capitalize()}  ({n_small} low-volume insurers not shown)", loc="left")
        ax.set_xlabel("Actual / expected net claims")
        ax.set_xlim(0, max(1.6, d["ae_ratio"].max() + 0.15))
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0, labelsize=9)

    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in colors.values()]
    labels = ["Adverse (A/E > 1.15)", "Favourable (A/E < 0.85)", "In line (shaded band)"]
    fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False,
               bbox_to_anchor=(0.5, -0.04))
    fig.suptitle(f"Actual vs expected net claims, {period} "
                 "(expected = insurer earned premium x market loss ratio)",
                 x=0.02, ha="left", fontweight="bold", color=TEXT)
    fig.tight_layout()
    fig.savefig(f"{OUT_DIR}/actual_vs_expected.png")
    plt.close(fig)


def chart_growth(engine):
    """H1 vs H1 GWP growth for the 12 largest non-life insurers."""
    df = pd.read_sql("""
        WITH g AS (
            SELECT insurer,
                   SUM(gwp) FILTER (WHERE year = 2026) AS g26,
                   SUM(gwp) FILTER (WHERE year = 2025) AS g25
            FROM insurer_period WHERE line = 'non-life' AND quarter = 2
            GROUP BY insurer)
        SELECT insurer, 100 * (g26 / g25 - 1) AS growth
        FROM g WHERE g25 > 0 AND g26 > 0
        ORDER BY g26 DESC LIMIT 12""", engine)
    df = df.sort_values("growth")

    fig, ax = plt.subplots(figsize=(7, 4.4))
    colors = [BLUE if v >= 0 else ORANGE for v in df["growth"]]
    ax.barh(df["insurer"], df["growth"], color=colors, height=0.6)
    for y, v in enumerate(df["growth"]):
        ax.text(v + (0.6 if v >= 0 else -0.6), y, f"{v:+.1f}%", va="center",
                ha="left" if v >= 0 else "right", color=TEXT, fontsize=9)
    ax.axvline(0, color=TEXT_2, linewidth=1)
    ax.set_title("GWP growth H1 2025 to H1 2026, 12 largest non-life insurers", loc="left")
    ax.set_xlabel("Change in gross written premium (%)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    lo, hi = df["growth"].min(), df["growth"].max()
    ax.set_xlim(min(lo, 0) - 8, hi * 1.25)
    fig.savefig(f"{OUT_DIR}/gwp_growth_nonlife.png")
    plt.close(fig)


def chart_class_loss_ratio(engine):
    """Paid loss ratio by class, 2025 vs 2026, for the 8 largest classes."""
    df = pd.read_sql("""
        SELECT class_name, year, 100 * paid_loss_ratio_gross AS plr, gwp_class
        FROM class_results WHERE quarter = 2""", engine)
    top = (df[df["year"] == df["year"].max()]
           .nlargest(8, "gwp_class")["class_name"].tolist())
    p = df[df["class_name"].isin(top)].pivot(index="class_name", columns="year", values="plr")
    p = p.loc[top[::-1]]

    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    ys = range(len(p))
    h = 0.36
    years = sorted(p.columns)
    for k, (yr, col) in enumerate(zip(years, [ORANGE, BLUE])):
        offs = [y + (k - 0.5) * (h + 0.04) for y in ys]
        ax.barh(offs, p[yr], height=h, color=col, label=f"H1 {yr}")
    for y, v in zip(ys, p[years[-1]]):
        ax.text(v + 0.8, y + 0.5 * (h + 0.04), f"{v:.0f}%", va="center", color=TEXT, fontsize=8)
    ax.set_yticks(list(ys))
    ax.set_yticklabels(p.index)
    ax.set_title("Gross paid loss ratio by class, 8 largest non-life classes", loc="left")
    ax.set_xlabel("Gross claims paid / gross written premium (%)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], labels[::-1], frameon=False, loc="lower right")  # match bar order
    fig.savefig(f"{OUT_DIR}/class_paid_loss_ratio.png")
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    engine = create_engine(DB_URL)
    period = latest_period(engine)
    chart_market_share(engine, period)
    chart_actual_vs_expected(engine, period)
    chart_growth(engine)
    chart_class_loss_ratio(engine)
    print(f"Charts written to {OUT_DIR}/")
