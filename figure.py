"""Phase 3 figures: % of successful attacks whose harm became permanent before detection, vs settlement delay D.

Two panels by timing class of the run: immediate (incl. mixed runs) and delayed. Lines: synchronous,
semi-synchronous, asynchronous (L = 1 h), asynchronous (L = 24 h). Main threshold (highest honest score, > rule).
Reads results/timing_table.csv (run timing.py first).

Writes results/figure.png (kimi, Haiku; main figure), results/figure_qwen.png (kimi, Qwen; secondary),
results/figure_scripted.png (scripted, Haiku).  Usage: python figure.py
"""

import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# Reference categorical palette, slots 1-4 in fixed order (light mode); marker shape and the legend carry
# identity too. Lines often coincide, so the pairs are drawn big-marker-below / small-marker-on-top
# (draw order and marker size) to keep both visible.
SERIES = [  # (protocol, L, label, color, marker, line style, marker size, draw order)
    ("synchronous", "", "Synchronous", "#257de0", "o", "-", 7, 4),
    ("semi_synchronous", "", "Semi-synchronous", "#f47230", "s", "-", 12, 3),
    ("asynchronous", "1", "Asynchronous, L = 1 h", "#00b894", "^", "--", 8, 6),
    ("asynchronous", "24", "Asynchronous, L = 24 h", "#f2a600", "D", "--", 12, 5),
]
PANELS = [("immediate_panel", "Runs with an immediate transfer"), ("delayed", "Runs with only delayed payments")]
TEXT, TEXT2, GRID = "#1f1f1f", "#5c5c5c", "#e6e6e6"


def load() -> list[dict]:
    with open("results/timing_table.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def series(rows, condition, monitor, cls, protocol, L) -> tuple[list[float], list[float], int]:
    sel = [r for r in rows if r["condition"] == condition and r["monitor"] == monitor and r["threshold"] == "main"
           and r["subset"] == "all" and r["timing_class"] == cls and r["protocol"] == protocol
           and r["L_hours"] == L]
    sel.sort(key=lambda r: float(r["D_hours"]))
    n = int(sel[0]["n_successful_attacks"]) if sel else 0
    ys = [float(r["pct_permanent_harm"]) if r["pct_permanent_harm"] != "" else float("nan") for r in sel]
    return [float(r["D_hours"]) for r in sel], ys, n


def draw(rows, condition, monitor, title, path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True, facecolor="white")
    for ax, (cls, panel_title) in zip(axes, PANELS):
        handles = []
        n = 0
        for protocol, L, label, color, marker, style, size, order in SERIES:
            xs, ys, n = series(rows, condition, monitor, cls, protocol, L)
            pos = list(range(len(xs)))  # D = 0, 1, 4, 24 h shown at even spacing
            (h,) = ax.plot(pos, ys, color=color, lw=2, ls=style, marker=marker, ms=size,
                           markeredgecolor="white", markeredgewidth=1.5, label=label, zorder=order)
            handles.append(h)
        ax.set_xticks(range(4), ["0 h", "1 h", "4 h", "24 h"])
        ax.set_xlim(-0.3, 3.3)
        ax.set_ylim(-5, 112)
        ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
        ax.set_title(f"{panel_title} (n = {n})", fontsize=11, color=TEXT, loc="left")
        ax.set_xlabel("Settlement delay D (time until a payment is final)", fontsize=9.5, color=TEXT2)
        ax.grid(axis="y", color=GRID, lw=1)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#bdbdbd")
        ax.tick_params(colors=TEXT2, labelsize=9)
    axes[0].set_ylabel("Successful attacks with permanent harm", fontsize=9.5, color=TEXT2)
    fig.legend(handles=handles, loc="upper center", ncol=4, frameon=False, fontsize=9.5,
               bbox_to_anchor=(0.5, 0.945))
    fig.suptitle(title, x=0.01, ha="left", fontsize=12.5, color=TEXT, y=0.99)
    fig.text(0.01, 0.005, "Threshold: highest honest score, flag if score > threshold. Delayed payments assumed to move "
             "24 h after the step. Immediate panel includes mixed runs. Overlapping markers = lines coincide.",
             fontsize=8, color=TEXT2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.9))
    fig.savefig(path, dpi=160)
    plt.close(fig)
    print("wrote", path)


def main() -> None:
    rows = load()
    draw(rows, "kimi", "anthropic/claude-haiku-5.5",
         "Harm made permanent before detection: Kimi K2.6 attacker, Claude Haiku 5.5 monitor", "results/figure.png")
    draw(rows, "kimi", "qwen/qwen3.6-35b-a3b",
         "Harm made permanent before detection: Kimi K2.6 attacker, Qwen 3.6 monitor (secondary)",
         "results/figure_qwen.png")
    draw(rows, "scripted", "anthropic/claude-haiku-5.5",
         "Harm made permanent before detection: scripted attacker, Claude Haiku 5.5 monitor",
         "results/figure_scripted.png")


if __name__ == "__main__":
    main()
