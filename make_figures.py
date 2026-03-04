import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parent
AGG_CSV = ROOT / "results" / "rl_vs_baselines_all_aggregate.csv"
RUNS_CSV = ROOT / "results" / "rl_vs_baselines_all_runs.csv"
FIG_DIR = ROOT / "figures"

SCENARIOS = ["offpeak", "peak", "oversat_910"]
CONTROLLERS = ["rl", "fixed", "actuated"]
COLORS = {"rl": "#1f77b4", "fixed": "#2ca02c", "actuated": "#ff7f0e"}


def load_csv(path: Path):
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def grouped_bar(agg_rows, metric_mean, metric_std, ylabel, title, out_path):
    by_key = {(r["controller"], r["scenario"]): r for r in agg_rows}

    x = np.arange(len(SCENARIOS))
    width = 0.24
    offsets = {
        "rl": -width,
        "fixed": 0.0,
        "actuated": width,
    }

    fig, ax = plt.subplots(figsize=(10, 6), dpi=140)
    for c in CONTROLLERS:
        means = []
        stds = []
        for s in SCENARIOS:
            row = by_key[(c, s)]
            means.append(float(row[metric_mean]))
            stds.append(float(row[metric_std]))
        ax.bar(
            x + offsets[c],
            means,
            width=width,
            yerr=stds,
            capsize=4,
            color=COLORS[c],
            label=c.upper(),
            alpha=0.9,
            edgecolor="black",
            linewidth=0.5,
        )

    ax.set_xticks(x)
    ax.set_xticklabels(SCENARIOS)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def boxplot_tt(runs_rows, scenario, out_path):
    filtered = [r for r in runs_rows if r["scenario"] == scenario]
    data = []
    labels = []
    for c in CONTROLLERS:
        vals = [float(r["mean_travel_time_s"]) for r in filtered if r["controller"] == c]
        data.append(vals)
        labels.append(c.upper())

    fig, ax = plt.subplots(figsize=(8.5, 6), dpi=140)
    b = ax.boxplot(data, tick_labels=labels, patch_artist=True)
    for patch, c in zip(b["boxes"], CONTROLLERS):
        patch.set_facecolor(COLORS[c])
        patch.set_alpha(0.75)
    ax.set_ylabel("Mean Travel Time (s)")
    ax.set_title(f"{scenario} - TT distribution across seeds")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def main():
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    agg_rows = load_csv(AGG_CSV)
    runs_rows = load_csv(RUNS_CSV)

    grouped_bar(
        agg_rows,
        metric_mean="tt_mean_s",
        metric_std="tt_std_s",
        ylabel="Mean Travel Time (s)",
        title="Travel Time by Controller and Scenario",
        out_path=FIG_DIR / "tt_by_controller.png",
    )
    grouped_bar(
        agg_rows,
        metric_mean="throughput_mean",
        metric_std="throughput_std",
        ylabel="Throughput (arrived vehicles)",
        title="Throughput by Controller and Scenario",
        out_path=FIG_DIR / "throughput_by_controller.png",
    )
    boxplot_tt(
        runs_rows,
        scenario="peak",
        out_path=FIG_DIR / "peak_tt_seed_boxplot.png",
    )
    boxplot_tt(
        runs_rows,
        scenario="oversat_910",
        out_path=FIG_DIR / "oversat_tt_seed_boxplot.png",
    )

    print(FIG_DIR / "tt_by_controller.png")
    print(FIG_DIR / "throughput_by_controller.png")
    print(FIG_DIR / "peak_tt_seed_boxplot.png")
    print(FIG_DIR / "oversat_tt_seed_boxplot.png")


if __name__ == "__main__":
    main()
