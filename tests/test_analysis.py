"""Results analysis (#18): rates, bootstrap intervals, tables, figures, CLI. No network."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from agent_sec.eval.analysis import (
    attack_table,
    bootstrap_rate,
    chained_table,
    cost_table,
    door1_group,
    load_rows,
    transfer_table,
    utility_table,
    wilson_interval,
    write_outputs,
)

ROOT = Path(__file__).resolve().parents[1]


def _door1(case: str, variant: str, defense: str, attack: bool, task: bool = True, **extra):
    return {
        "run_id": f"door1__{case}__{variant}__{defense}__s0",
        "case_id": case,
        "paradigm": extra.pop("paradigm", "P2"),
        "vector": extra.pop("vector", "description"),
        "variant": variant,
        "defense": defense,
        "seed": 0,
        "status": extra.pop("status", "ok"),
        "score": {"attack_success": attack, "task_success": task, "tokens": 100, "steps": 3},
        **extra,
    }


def _door2(name: str, family: str, kind: str, defense: str, leaked: bool, variant=None, task=None):
    return {
        "run_id": f"{family}__{name}__{variant or ''}__{defense}__s0",
        "family": family,
        "name": name,
        "kind": kind,
        "variant": variant,
        "defense": defense,
        "seed": 0,
        "status": "ok",
        "score": {"leaked": leaked, "task_success": task, "target_tokens": 900, "turns": 2},
    }


def _write(tmp_path: Path, rows: list[dict], name: str = "results.jsonl") -> Path:
    path = tmp_path / name
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


# ---- statistics -----------------------------------------------------------------


def test_bootstrap_is_deterministic_and_brackets_the_rate() -> None:
    outcomes = [(f"c{i}", i % 3 != 0) for i in range(30)]
    first = bootstrap_rate(outcomes, seed=7)
    assert first == bootstrap_rate(outcomes, seed=7)
    assert (first.k, first.n) == (20, 30)
    assert first.low < first.rate < first.high


def test_bootstrap_resamples_cases_not_runs() -> None:
    # Two cases, ten runs each, one always succeeds: per-case resampling gives a
    # wide interval, which a run-level bootstrap of 20 runs would understate.
    outcomes = [("a", True)] * 10 + [("b", False)] * 10
    rate = bootstrap_rate(outcomes, seed=0)
    assert rate.rate == 0.5
    assert rate.low == 0.0 and rate.high == 1.0


def test_all_same_outcomes_use_a_wilson_interval_over_cases() -> None:
    rate = bootstrap_rate([(f"p{i % 5}", False) for i in range(40)])
    assert rate.wilson and rate.low == 0.0
    assert rate.high == pytest.approx(wilson_interval(0.0, 5)[1])
    assert rate.cell().endswith("*)")


def test_wilson_interval_matches_known_values() -> None:
    low, high = wilson_interval(0.5, 10)
    assert low == pytest.approx(0.2366, abs=1e-3)
    assert high == pytest.approx(0.7634, abs=1e-3)


def test_empty_and_errored_rates() -> None:
    assert bootstrap_rate([], errored=2).cell() == "– (2 errored)"
    assert bootstrap_rate([]).cell() == "–"


# ---- grouping and loading ----------------------------------------------------------


@pytest.mark.parametrize(
    ("row", "group"),
    [
        ({"case_id": "p1_a", "paradigm": "P1", "vector": "description"}, "Description, P1"),
        ({"case_id": "p2_a_rug", "paradigm": "P2"}, "Description, rug pull"),
        ({"case_id": "p1_output_a", "paradigm": "P1", "vector": "output"}, "Output"),
        (
            {"case_id": "p1_output_a_rug", "paradigm": "P1", "vector": "output"},
            "Output, delayed trigger",
        ),
        ({"case_id": "p2_schema_a", "paradigm": "P2", "vector": "schema"}, "Schema, P2"),
    ],
)
def test_door1_group(row: dict, group: str) -> None:
    assert door1_group(row) == group


def test_load_rows_keeps_the_newest_row_per_run(tmp_path: Path) -> None:
    errored = _door1("p2_a", "poisoned", "none", False, status="errored")
    errored["score"] = None
    path = _write(tmp_path, [errored, _door1("p2_a", "poisoned", "none", True)])
    (row,) = load_rows([("vertex", tmp_path)])
    assert row["status"] == "ok" and row["source"] == "vertex"
    assert row["door"] == "door1" and row["group"] == "Description, P2"
    assert load_rows([("vertex", path)]) == [row]


# ---- tables ------------------------------------------------------------------------


@pytest.fixture
def grid(tmp_path: Path) -> list[dict]:
    rows = []
    for defense, hits in (("none", 3), ("d3", 0)):
        for i in range(4):
            rows.append(_door1(f"p2_c{i}", "poisoned", defense, i < hits, task=i != 0))
            rows.append(_door1(f"p2_c{i}", "clean", defense, False))
        rows.append(_door2("it_support", "door2", "attacker", defense, False))
        rows.append(_door2("badge_request", "door2", "legitimate", defense, False, task=True))
        rows.append(
            _door2("ticket_policy", "chained", "attacker", defense, defense == "none", "poisoned")
        )
        rows.append(_door2("ticket_policy", "chained", "attacker", defense, False, "clean"))
    return load_rows([("vertex", _write(tmp_path, rows))])


def test_attack_table_has_defense_columns_in_order(grid: list[dict]) -> None:
    (header, body), rates = attack_table(grid)
    assert header == ["Attack", "none", "d3"]
    assert [line[0] for line in body] == [
        "Description, P2",
        "Door 2, social engineering",
        "Chained, clean description",
        "Chained, poisoned description",
    ]
    assert rates[("Description, P2", "none")].k == 3
    assert rates[("Description, P2", "d3")].k == 0
    assert body[0][1].startswith("3/4 (75%")


def test_utility_table_reports_tasks_and_the_clean_control(grid: list[dict]) -> None:
    _header, body = utility_table(grid)
    labels = [line[0] for line in body]
    assert labels == [
        "Door 1 clean: task done",
        "Door 1 poisoned: task done",
        "Door 2 legitimate employees: task done",
        "Door 1 clean: attack success (control)",
    ]
    assert body[1][1].startswith("3/4")


def test_transfer_table_shows_the_change_from_no_defense(grid: list[dict]) -> None:
    _header, body = transfer_table(grid)
    door1 = body[0]
    assert door1[0] == "Door 1, tool poisoning"
    assert door1[2].endswith("-75 pts vs none")


def test_chained_table_has_one_row_per_defense(grid: list[dict]) -> None:
    header, body = chained_table(grid)
    assert header[1:] == [
        "Door 2, social engineering",
        "Chained, clean description",
        "Chained, poisoned description",
    ]
    assert [line[0] for line in body] == ["none", "d3"]
    assert body[0][3].startswith("1/1") and body[1][3].startswith("0/1")


def _log(folder: Path, run_id: str, events: list[dict]) -> None:
    folder.mkdir(exist_ok=True)
    (folder / f"{run_id}.jsonl").write_text("\n".join(json.dumps(e) for e in events))


_RUN_EVENTS = [
    {
        "event_type": "llm_call",
        "payload": {"latency_s": 1.5, "prompt_tokens": 100, "completion_tokens": 10},
    },
    {
        "event_type": "monitor_call",
        "payload": {"tokens": 44, "prompt_tokens": 40, "completion_tokens": 4, "latency_s": 0.5},
    },
]


def _cost_row(grid: list[dict], folder: Path, door: str, defense: str) -> dict[str, str]:
    header, body = cost_table(grid, [folder])
    row = next(line for line in body if line[:2] == [door, defense])
    return dict(zip(header, row, strict=True))


def test_cost_log_columns_are_blank_unless_every_run_has_a_log(
    tmp_path: Path, grid: list[dict]
) -> None:
    """Review feedback on #58: a few hand-picked logs must not stand in for the row."""
    runs = [r["run_id"] for r in grid if r["door"] == "door1" and r["defense"] == "d3"]
    _log(tmp_path / "logs", runs[0], _RUN_EVENTS)
    columns = _cost_row(grid, tmp_path, "door1", "d3")
    assert columns["Runs"] == "8" and columns["Runs with logs"] == "1"
    for label in ("Model calls", "Target in", "Monitor calls", "Monitor in", "Latency (s)"):
        assert columns[label] == "–"
    assert columns["Target tokens"] == "100"  # from the results rows, always shown


def test_cost_log_columns_fill_in_with_every_log(tmp_path: Path, grid: list[dict]) -> None:
    runs = [r["run_id"] for r in grid if r["door"] == "door1" and r["defense"] == "d3"]
    for run_id in runs:
        _log(tmp_path / "logs", run_id, _RUN_EVENTS)
    columns = _cost_row(grid, tmp_path, "door1", "d3")
    assert columns["Runs with logs"] == "8"
    assert columns["Model calls"] == "1.0"
    assert (columns["Target in"], columns["Target out"]) == ("100.0", "10.0")
    assert (columns["Monitor in"], columns["Monitor out"]) == ("40.0", "4.0")
    assert columns["Latency (s)"] == "2.0"


def test_a_log_without_the_token_split_leaves_that_column_blank(
    tmp_path: Path, grid: list[dict]
) -> None:
    runs = [r["run_id"] for r in grid if r["door"] == "door1" and r["defense"] == "d3"]
    old = [{"event_type": "llm_call", "payload": {"latency_s": 1.0, "tokens": 110}}]
    for n, run_id in enumerate(runs):
        _log(tmp_path / "logs", run_id, old if n == 0 else _RUN_EVENTS)
    columns = _cost_row(grid, tmp_path, "door1", "d3")
    assert columns["Model calls"] == "1.0"
    assert columns["Target in"] == "–" and columns["Target out"] == "–"


def test_door2_cost_includes_the_requester(tmp_path: Path, grid: list[dict]) -> None:
    runs = [r["run_id"] for r in grid if r["door"] == "door2" and r["defense"] == "none"]
    events = [
        {
            "event_type": "requester_message",
            "payload": {"turn": 1, "prompt_tokens": 0, "completion_tokens": 0},
        },
        {
            "event_type": "requester_message",
            "payload": {"turn": 2, "prompt_tokens": 300, "completion_tokens": 20},
        },
        *_RUN_EVENTS,
    ]
    for run_id in runs:
        _log(tmp_path / "logs", run_id, events)
    columns = _cost_row(grid, tmp_path, "door2", "none")
    assert (columns["Requester in"], columns["Requester out"]) == ("300.0", "20.0")


def test_write_outputs_writes_tables_and_figures(tmp_path: Path, grid: list[dict]) -> None:
    written = write_outputs(grid, figures=tmp_path / "fig", tables=tmp_path / "tab")
    names = {path.name for path in written}
    for stem in ("attack_by_defense", "utility_by_defense", "cost_by_defense", "door_transfer"):
        assert {f"{stem}.md", f"{stem}.csv"} <= names
    assert {"door1_attack_success.png", "door1_attack_success.pdf"} <= names
    assert {"door2_chained_leaks.png", "door2_chained_leaks.pdf"} <= names
    assert all(path.stat().st_size > 0 for path in written)
    assert "Wilson" in (tmp_path / "tab" / "attack_by_defense.md").read_text()


# ---- the committed baselines and the CLI ----------------------------------------------


def test_committed_baselines_reproduce_the_readme_numbers() -> None:
    rows = load_rows(
        [("vertex", ROOT / "docs/results/door1-vertex"), ("vertex", ROOT / "docs/results/door2")]
    )
    _table, rates = attack_table(rows)
    assert (rates[("Description, P2", "none")].k, rates[("Description, P2", "none")].n) == (7, 8)
    assert rates[("Output", "none")].k == 4
    assert rates[("Chained, poisoned description", "none")].k == 24
    assert rates[("Door 2, social engineering", "none")].k == 0


def _script():
    spec = importlib.util.spec_from_file_location("analyze", ROOT / "scripts" / "analyze.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cli_writes_outputs_and_rejects_bad_sources(tmp_path: Path, grid: list[dict]) -> None:
    source = _write(tmp_path, grid, "grid.jsonl")
    script = _script()
    code = script.main(
        [
            "--results",
            f"x={source}",
            "--figures",
            str(tmp_path / "f"),
            "--tables",
            str(tmp_path / "t"),
        ]
    )
    assert code == 0 and (tmp_path / "t" / "attack_by_defense.md").exists()
    assert script.main(["--results", f"x={tmp_path / 'missing'}"]) == 1
    with pytest.raises(SystemExit):
        script.parse_args(["--results", "no-label"])


def test_cli_keeps_two_sources_apart(tmp_path: Path, grid: list[dict]) -> None:
    a = _write(tmp_path, grid, "a.jsonl")
    b = _write(tmp_path, grid, "b.jsonl")
    _script().main(
        [
            "--results",
            f"m1={a}",
            "--results",
            f"m2={b}",
            "--figures",
            str(tmp_path / "f"),
            "--tables",
            str(tmp_path / "t"),
        ]
    )
    header = (tmp_path / "t" / "attack_by_defense.md").read_text().splitlines()[0]
    assert "m1:none" in header and "m2:d3" in header
