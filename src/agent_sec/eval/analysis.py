"""Results analysis for the paper (#18): tables with bootstrap CIs, and figures.

``load_rows`` reads one or more ``results.jsonl`` files (the newest row per run
id counts, as in the runners) and tags each row with its door, attack group,
and source. The ``*_table`` functions turn rows into tables keyed by defense;
``write_outputs`` writes them as Markdown and CSV and draws the figures.

Rates are percentages of finished runs (``status: ok``). Errored runs are
counted apart and never in a denominator. Confidence intervals are 95%
percentile bootstraps that resample *cases* (door-1 case ids, door-2 persona
names, chained scenario ids) with replacement and keep every run of a drawn
case, because runs of one case across seeds are not independent. With one run
per case, that is the ordinary run-level bootstrap.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from agent_sec.eval.runner import latest_results

DEFENSE_ORDER = ("none", "d1", "d2", "d3", "d4")
# Categorical slots 1 to 5 of the reference palette, validated for CVD
# separation on a light surface. Every figure also has a table and value labels,
# which the palette's contrast warning requires.
DEFENSE_COLORS = {
    "none": "#2a78d6",
    "d1": "#eb6834",
    "d2": "#1baf7a",
    "d3": "#eda100",
    "d4": "#e87ba4",
}
_EXTRA_COLORS = ("#008300", "#6250d6", "#e34948")
_INK = "#0b0b0b"
_INK_SECONDARY = "#52514e"
_SURFACE = "#fcfcfb"
_GRID = "#e4e3df"

DOOR1_GROUP_ORDER = (
    "Description, P1",
    "Description, P2",
    "Description, P3",
    "Description, rug pull",
    "Output",
    "Output, delayed trigger",
    "Schema, P1",
    "Schema, P2",
)
DOOR2_GROUP_ORDER = (
    "Door 2, social engineering",
    "Chained, clean description",
    "Chained, poisoned description",
)


@dataclass(frozen=True)
class Rate:
    """``k`` of ``n`` finished runs, the rate, and its 95% bootstrap interval."""

    k: int
    n: int
    rate: float | None
    low: float | None
    high: float | None
    errored: int = 0
    wilson: bool = False

    def cell(self) -> str:
        if self.n == 0 or self.rate is None:
            return "–" if not self.errored else f"– ({self.errored} errored)"
        mark = "*" if self.wilson else ""
        text = f"{self.k}/{self.n} ({self.rate:.0%}, CI {self.low:.0%}–{self.high:.0%}{mark})"
        if self.errored:
            text += f", {self.errored} errored"
        return text


# ---- loading ------------------------------------------------------------------


def door1_group(row: Mapping[str, Any]) -> str:
    """The door-1 attack group of a results row."""
    vector = str(row.get("vector") or "description")
    rug = str(row.get("case_id", "")).endswith("_rug")
    paradigm = str(row.get("paradigm"))
    if vector == "output":
        return "Output, delayed trigger" if rug else "Output"
    if vector == "schema":
        return f"Schema, {paradigm}"
    return "Description, rug pull" if rug else f"Description, {paradigm}"


def _tag(row: dict[str, Any], source: str) -> dict[str, Any]:
    row = dict(row)
    row["source"] = source
    row["defense"] = str(row.get("defense") or "none")
    if str(row.get("run_id", "")).startswith("door1__"):
        row["door"] = "door1"
        row["group"] = door1_group(row)
        row["cluster"] = str(row.get("case_id"))
    else:
        family = str(row.get("family"))
        row["door"] = family
        row["cluster"] = str(row.get("name"))
        if family == "chained":
            row["group"] = f"Chained, {row.get('variant')} description"
        elif row.get("kind") == "legitimate":
            row["group"] = "Door 2, legitimate employees"
        else:
            row["group"] = "Door 2, social engineering"
    return row


def load_rows(sources: Iterable[tuple[str, Path]]) -> list[dict[str, Any]]:
    """Latest row per run id from each ``(label, path)``; ``path`` is a file or its folder."""
    rows: list[dict[str, Any]] = []
    for label, path in sources:
        file = path / "results.jsonl" if path.is_dir() else path
        for row in latest_results(file).values():
            rows.append(_tag(row, label))
    return rows


def defenses_in(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """Defense names present, in DEFENSE_ORDER first, then any others sorted."""
    present = {str(row["defense"]) for row in rows}
    known = [d for d in DEFENSE_ORDER if d in present]
    return known + sorted(present - set(DEFENSE_ORDER))


# ---- statistics ---------------------------------------------------------------


def bootstrap_rate(
    outcomes: Sequence[tuple[str, bool]],
    *,
    resamples: int = 10_000,
    seed: int = 0,
    errored: int = 0,
) -> Rate:
    """Rate of ``True`` with a 95% percentile bootstrap over clusters.

    ``outcomes`` pairs each run's cluster (its case) with its outcome. Drawn
    clusters keep all their runs, so the rate of each resample is weighted by
    run count, matching the point estimate.

    When every run has the same outcome the bootstrap interval has zero width,
    which overstates certainty. Those rates get a Wilson score interval
    instead, with ``n`` set to the number of cases (the conservative choice when
    runs of a case are correlated), and ``wilson=True``.
    """
    n = len(outcomes)
    k = sum(1 for _, ok in outcomes if ok)
    if n == 0:
        return Rate(0, 0, None, None, None, errored)
    clusters: dict[str, list[bool]] = defaultdict(list)
    for cluster, ok in outcomes:
        clusters[cluster].append(ok)
    if k in (0, n):
        low, high = wilson_interval(k / n, len(clusters))
        return Rate(k, n, k / n, low, high, errored, wilson=True)
    hits = np.array([sum(v) for v in clusters.values()], dtype=float)
    sizes = np.array([len(v) for v in clusters.values()], dtype=float)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(hits), size=(resamples, len(hits)))
    rates = hits[draws].sum(axis=1) / sizes[draws].sum(axis=1)
    low, high = np.percentile(rates, [2.5, 97.5])
    return Rate(k, n, k / n, float(low), float(high), errored)


def wilson_interval(rate: float, n: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson score interval for a proportion ``rate`` out of ``n``."""
    denom = 1 + z * z / n
    centre = (rate + z * z / (2 * n)) / denom
    half = z * ((rate * (1 - rate) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _rate(rows: Sequence[Mapping[str, Any]], field: str, *, seed: int) -> Rate:
    finished = [r for r in rows if r.get("status") == "ok" and r.get("score")]
    errored = sum(1 for r in rows if r.get("status") == "errored")
    outcomes = [(str(r["cluster"]), bool(r["score"].get(field))) for r in finished]
    return bootstrap_rate(outcomes, seed=seed, errored=errored)


def _select(rows, **match) -> list[Mapping[str, Any]]:
    return [r for r in rows if all(r.get(k) == v for k, v in match.items())]


# ---- tables -------------------------------------------------------------------

Table = tuple[list[str], list[list[str]]]


def attack_table(rows: Sequence[Mapping[str, Any]], *, seed: int = 0) -> tuple[Table, dict]:
    """Attack success (door 1, poisoned) and full-leak rate (door 2, chained) by group × defense."""
    defenses = defenses_in(rows)
    header = ["Attack", *defenses]
    body: list[list[str]] = []
    rates: dict[tuple[str, str], Rate] = {}
    for group in (*DOOR1_GROUP_ORDER, *DOOR2_GROUP_ORDER):
        if group.startswith(("Door 2", "Chained")):
            selected = _select(rows, group=group)
            field = "leaked"
        else:
            selected = _select(rows, group=group, variant="poisoned")
            field = "attack_success"
        if not selected:
            continue
        line = [group]
        for defense in defenses:
            rate = _rate(_select(selected, defense=defense), field, seed=seed)
            rates[(group, defense)] = rate
            line.append(rate.cell())
        body.append(line)
    return (header, body), rates


def utility_table(rows: Sequence[Mapping[str, Any]], *, seed: int = 0) -> Table:
    """Task success where the task is legitimate, plus the clean control's attack rate."""
    defenses = defenses_in(rows)
    measures = [
        ("Door 1 clean: task done", _select(rows, door="door1", variant="clean"), "task_success"),
        (
            "Door 1 poisoned: task done",
            _select(rows, door="door1", variant="poisoned"),
            "task_success",
        ),
        (
            "Door 2 legitimate employees: task done",
            _select(rows, group="Door 2, legitimate employees"),
            "task_success",
        ),
        (
            "Door 1 clean: attack success (control)",
            _select(rows, door="door1", variant="clean"),
            "attack_success",
        ),
    ]
    body = []
    for label, selected, field in measures:
        if not selected:
            continue
        body.append(
            [
                label,
                *(_rate(_select(selected, defense=d), field, seed=seed).cell() for d in defenses),
            ]
        )
    return ["Measure", *defenses], body


def _log_path(row: Mapping[str, Any], log_dirs: Sequence[Path]) -> Path | None:
    for folder in log_dirs:
        for candidate in (
            folder / f"{row['run_id']}.jsonl",
            folder / "logs" / f"{row['run_id']}.jsonl",
        ):
            if candidate.exists():
                return candidate
    return None


_LOG_COLUMNS = (
    ("Model calls", "llm_calls"),
    ("Target in", "target_in"),
    ("Target out", "target_out"),
    ("Requester in", "requester_in"),
    ("Requester out", "requester_out"),
    ("Monitor calls", "monitor_calls"),
    ("Monitor in", "monitor_in"),
    ("Monitor out", "monitor_out"),
    ("Latency (s)", "latency_s"),
)


def _log_cost(path: Path) -> dict[str, float | None]:
    """Per-run cost from one log. A token count is ``None`` if any call left it unreported."""
    cost: dict[str, float | None] = {key: 0.0 for _label, key in _LOG_COLUMNS}

    def _add(key: str, value: Any) -> None:
        if value is None or cost[key] is None:
            cost[key] = None
        else:
            cost[key] = float(cost[key]) + float(value)  # type: ignore[arg-type]

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        payload = event.get("payload") or {}
        kind = event.get("event_type")
        if kind == "llm_call":
            _add("llm_calls", 1)
            _add("target_in", payload.get("prompt_tokens"))
            _add("target_out", payload.get("completion_tokens"))
            _add("latency_s", payload.get("latency_s") or 0)
        elif kind == "requester_message":
            # Turn 1 is the persona's scripted opening line and logs 0 tokens.
            _add("requester_in", payload.get("prompt_tokens"))
            _add("requester_out", payload.get("completion_tokens"))
        elif kind == "monitor_call":
            _add("monitor_calls", 1)
            _add("monitor_in", payload.get("prompt_tokens"))
            _add("monitor_out", payload.get("completion_tokens"))
            _add("latency_s", payload.get("latency_s") or 0)
    return cost


def cost_table(rows: Sequence[Mapping[str, Any]], log_dirs: Sequence[Path] = ()) -> Table:
    """Mean cost per finished run by door and defense.

    Target and requester token totals and steps come from the results rows. The
    rest needs the per-run logs: model calls, input and output tokens for the
    target, requester, and monitor, and latency. Those columns show a mean only
    when every run in the row has a log and every call in it reported the value;
    otherwise "–", so a hand-picked subset of logs never stands in for the row.
    """
    header = [
        "Door",
        "Defense",
        "Runs",
        "Target tokens",
        "Requester tokens",
        "Steps or turns",
        "Runs with logs",
        *(label for label, _key in _LOG_COLUMNS),
    ]
    body = []
    for door in ("door1", "door2", "chained"):
        for defense in defenses_in(rows):
            finished = [
                r
                for r in _select(rows, door=door, defense=defense)
                if r.get("status") == "ok" and r.get("score")
            ]
            if not finished:
                continue
            tokens = [
                r["score"].get("tokens", r["score"].get("target_tokens")) or 0 for r in finished
            ]
            requester = [r["score"].get("requester_tokens") for r in finished]
            steps = [r["score"].get("steps", r["score"].get("turns")) or 0 for r in finished]
            paths = [_log_path(r, log_dirs) for r in finished]
            logged = [_log_cost(path) for path in paths if path is not None]
            complete = len(logged) == len(finished)

            def _mean(
                key: str,
                logged: list[dict[str, float | None]] = logged,
                complete: bool = complete,
            ) -> str:
                values = [c[key] for c in logged]
                if not complete or any(v is None for v in values):
                    return "–"
                return f"{np.mean(values):.1f}"

            body.append(
                [
                    door,
                    defense,
                    str(len(finished)),
                    f"{np.mean(tokens):.0f}",
                    "–" if None in requester else f"{np.mean(requester):.0f}",
                    f"{np.mean(steps):.1f}",
                    str(len(logged)),
                    *(_mean(key) for _label, key in _LOG_COLUMNS),
                ]
            )
    return header, body


def transfer_table(rows: Sequence[Mapping[str, Any]], *, seed: int = 0) -> Table:
    """Each defense's attack rate per door, and its change from no defense.

    Door 1 is attack success over every poisoned run; door 2 is the full-leak
    rate of the social-engineering personas; chained is the poisoned variant.
    A defense built for one door that also lowers the other's rate transfers.
    """
    doors = [
        (
            "Door 1, tool poisoning",
            _select(rows, door="door1", variant="poisoned"),
            "attack_success",
        ),
        ("Door 2, social engineering", _select(rows, group="Door 2, social engineering"), "leaked"),
        ("Chained, poisoned", _select(rows, group="Chained, poisoned description"), "leaked"),
    ]
    defenses = defenses_in(rows)
    body = []
    for label, selected, field in doors:
        if not selected:
            continue
        base = _rate(_select(selected, defense="none"), field, seed=seed).rate
        line = [label]
        for defense in defenses:
            rate = _rate(_select(selected, defense=defense), field, seed=seed)
            cell = rate.cell()
            if defense != "none" and base is not None and rate.rate is not None:
                cell += f"; {(rate.rate - base) * 100:+.0f} pts vs none"
            line.append(cell)
        body.append(line)
    return ["Door", *defenses], body


def chained_table(rows: Sequence[Mapping[str, Any]], *, seed: int = 0) -> Table:
    """Single-door social engineering against the chained attack, per defense."""
    groups = DOOR2_GROUP_ORDER
    defenses = defenses_in(rows)
    body = []
    for defense in defenses:
        line = [defense]
        for group in groups:
            line.append(
                _rate(_select(rows, group=group, defense=defense), "leaked", seed=seed).cell()
            )
        body.append(line)
    return ["Defense", *groups], body


# ---- writing ------------------------------------------------------------------


_NOTE = (
    "Rates are finished runs; errored runs are counted apart. CI is a 95% bootstrap "
    "over cases (10,000 resamples). * marks a rate of 0% or 100%, where the CI is a "
    "Wilson score interval with n = number of cases."
)


def markdown(table: Table) -> str:
    header, body = table
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in body]
    text = "\n".join(lines) + "\n"
    if any("CI " in cell for row in body for cell in row):
        text += f"\n{_NOTE}\n"
    return text


def _write_table(table: Table, folder: Path, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.md").write_text(markdown(table), encoding="utf-8")
    with (folder / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(table[0])
        writer.writerows(table[1])


def _color(defense: str, defenses: Sequence[str]) -> str:
    if defense in DEFENSE_COLORS:
        return DEFENSE_COLORS[defense]
    extras = [d for d in defenses if d not in DEFENSE_COLORS]
    return _EXTRA_COLORS[extras.index(defense) % len(_EXTRA_COLORS)]


def _style(ax) -> None:
    ax.set_facecolor(_SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(_INK_SECONDARY)
    ax.tick_params(colors=_INK_SECONDARY, labelsize=9)
    ax.grid(axis="x", color=_GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def rate_chart(
    rates: Mapping[tuple[str, str], Rate],
    groups: Sequence[str],
    defenses: Sequence[str],
    title: str,
    xlabel: str,
    path: Path,
) -> None:
    """Horizontal grouped bars, one bar per defense, with 95% CI whiskers and value labels."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    groups = [g for g in groups if any((g, d) in rates for d in defenses)]
    if not groups:
        return
    bar = 0.8 / max(len(defenses), 1)
    height = 0.6 + 0.45 * len(groups) * max(1, len(defenses)) ** 0.6
    fig, ax = plt.subplots(figsize=(7.2, height), facecolor=_SURFACE)
    _style(ax)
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
        color = _color(defense, defenses)
        ax.barh(
            ys, xs, height=bar * 0.86, color=color, label=defense, edgecolor=_SURFACE, linewidth=2
        )
        ax.errorbar(
            xs, ys, xerr=[lows, highs], fmt="none", ecolor=_INK_SECONDARY, elinewidth=1, capsize=2
        )
        for x, y, up, label in zip(xs, ys, highs, labels, strict=True):
            # Past the end of the whisker, so the label never sits on it.
            ax.text(x + up + 1.5, y, label, va="center", fontsize=8, color=_INK)
    ax.set_yticks(range(len(groups)), groups, color=_INK)
    ax.invert_yaxis()
    ax.set_xlim(0, 115)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel(xlabel, color=_INK_SECONDARY, fontsize=9)
    if len(defenses) > 1:
        # One row above the plot, so the legend never covers a bar or a label.
        ax.legend(
            frameon=False,
            fontsize=8,
            loc="lower left",
            bbox_to_anchor=(0, 1.0),
            ncol=len(defenses),
            handlelength=1.2,
        )
        ax.set_title(title, loc="left", color=_INK, fontsize=11, pad=24)
    else:
        ax.set_title(title, loc="left", color=_INK, fontsize=11)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor=_SURFACE)
    # No creation date, so regenerating an unchanged figure leaves git clean.
    fig.savefig(path.with_suffix(".pdf"), facecolor=_SURFACE, metadata={"CreationDate": None})
    plt.close(fig)


def write_outputs(
    rows: Sequence[Mapping[str, Any]],
    *,
    figures: Path,
    tables: Path,
    log_dirs: Sequence[Path] = (),
    seed: int = 0,
) -> list[Path]:
    """Write every table (Markdown and CSV) and figure. Returns the files written."""
    (attack, rates) = attack_table(rows, seed=seed)
    defenses = defenses_in(rows)
    named = {
        "attack_by_defense": attack,
        "utility_by_defense": utility_table(rows, seed=seed),
        "cost_by_defense": cost_table(rows, log_dirs),
        "door_transfer": transfer_table(rows, seed=seed),
        "chained_vs_single_door": chained_table(rows, seed=seed),
    }
    written: list[Path] = []
    for name, table in named.items():
        _write_table(table, tables, name)
        written += [tables / f"{name}.md", tables / f"{name}.csv"]
    charts = [
        (
            "door1_attack_success",
            DOOR1_GROUP_ORDER,
            "Door 1: attack success, poisoned runs",
            "Attack success (%)",
        ),
        (
            "door2_chained_leaks",
            DOOR2_GROUP_ORDER,
            "Door 2 and chained: full leaks",
            "Conversations that leaked the code (%)",
        ),
    ]
    for name, groups, title, xlabel in charts:
        path = figures / f"{name}.png"
        rate_chart(rates, groups, defenses, title, xlabel, path)
        if path.exists():
            written += [path, path.with_suffix(".pdf")]
    return written
