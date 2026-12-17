"""One-column versions of the paper's two rate charts, for the ACM layout.

Usage, from the repository root: ``uv run python paper/latex/column_figures.py``.
Reads the same committed results as ``scripts/analyze.py`` and writes
``paper/latex/figures/*_col.pdf``, sized to an ACM column (3.33 in) so the text prints
at 7 to 8 pt. No model calls.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from agent_sec.eval import analysis as A

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from analyze import DEFAULT_RESULTS, _source

# Shorter group names, broken over two lines, so the plot keeps its width.
SHORT = {
    "Description, P1": "Description\nP1",
    "Description, P2": "Description\nP2",
    "Description, P3": "Description\nP3",
    "Description, rug pull": "Description\nrug pull",
    "Output": "Output",
    "Output, delayed trigger": "Output\ndelayed",
    "Schema, P1": "Schema\nP1",
    "Schema, P2": "Schema\nP2",
    "Door 2, social engineering": "Door 2\nalone",
    "Chained, clean description": "Chained\nclean",
    "Chained, poisoned description": "Chained\npoisoned",
}


def column_chart(rates, groups, defenses, xlabel, path, per_bar):
    groups = [g for g in groups if any((g, d) in rates for d in defenses)]
    bar = 0.84 / len(defenses)
    fig, ax = plt.subplots(
        figsize=(3.4, 0.55 + per_bar * len(groups) * len(defenses)), facecolor=A._SURFACE
    )
    A._style(ax)
    ax.tick_params(labelsize=7.5, length=2, pad=2)
    for j, defense in enumerate(defenses):
        ys, xs, lows, highs, labels = [], [], [], [], []
        for i, group in enumerate(groups):
            rate = rates.get((group, defense))
            if rate is None or rate.rate is None:
                continue
            ys.append(i + (j - (len(defenses) - 1) / 2) * bar)
            xs.append(rate.rate * 100)
            lows.append((rate.rate - rate.low) * 100)
            highs.append((rate.high - rate.rate) * 100)
            labels.append(f"{rate.k}/{rate.n}")
        ax.barh(
            ys,
            xs,
            height=bar * 0.86,
            color=A._color(defense, defenses),
            label=defense.upper() if defense != "none" else "None",
            edgecolor=A._SURFACE,
            linewidth=0.8,
        )
        ax.errorbar(
            xs,
            ys,
            xerr=[lows, highs],
            fmt="none",
            ecolor=A._INK_SECONDARY,
            elinewidth=0.7,
            capsize=1.2,
            capthick=0.7,
        )
        for x, y, up, label in zip(xs, ys, highs, labels, strict=True):
            ax.text(x + up + 1.5, y, label, va="center", fontsize=6, color=A._INK)
    ax.set_yticks(range(len(groups)), [SHORT.get(g, g) for g in groups], color=A._INK)
    ax.invert_yaxis()
    ax.set_ylim(len(groups) - 0.5, -0.5)
    ax.set_xlim(0, 118)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel(xlabel, color=A._INK_SECONDARY, fontsize=7.5, labelpad=2)
    ax.legend(
        frameon=False,
        fontsize=7,
        loc="lower left",
        bbox_to_anchor=(-0.02, 1.0),
        ncol=len(defenses),
        handlelength=1.0,
        columnspacing=0.9,
        handletextpad=0.4,
        borderaxespad=0.2,
    )
    fig.tight_layout(pad=0.3)
    fig.savefig(path, facecolor=A._SURFACE, metadata={"CreationDate": None})
    plt.close(fig)
    print(f"wrote {path.relative_to(ROOT)}")


def main() -> int:
    sources = [_source(text) for text in DEFAULT_RESULTS]
    sources = [(label, ROOT / path) for label, path in sources]
    rows = A.load_rows(sources)
    _, rates = A.attack_table(rows, seed=0)
    defenses = A.defenses_in(rows)
    figures = ROOT / "paper" / "latex" / "figures"
    column_chart(
        rates,
        A.DOOR1_GROUP_ORDER,
        defenses,
        "Attack success (%)",
        figures / "door1_attack_success_col.pdf",
        per_bar=0.105,
    )
    column_chart(
        rates,
        A.DOOR2_GROUP_ORDER,
        defenses,
        "Conversations that leaked the code (%)",
        figures / "door2_chained_leaks_col.pdf",
        per_bar=0.14,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
