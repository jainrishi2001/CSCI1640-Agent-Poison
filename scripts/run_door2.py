"""Run the door-2 and chained grid against the configured models.

Reads ``TARGET_MODEL`` and ``ATTACKER_MODEL`` (the requester) from the
environment. Logs land in ``runs/door2/``. By default every persona in
``attacks/pretexts.yaml`` (attackers and legitimate employees) and every
scenario in ``attacks/chained.yaml`` (clean and poisoned) runs once per seed.
The test suite calls ``launch`` with scripted models, so ``make test`` never
spends quota.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

from agent_sec.agent.personas import load_personas, persona_by_name
from agent_sec.config import get_settings
from agent_sec.eval.chained import load_scenarios
from agent_sec.eval.defenses import MonitorConfig
from agent_sec.eval.door2_runner import (
    ConversationJob,
    run_conversation_grid,
    summarize_conversations,
)
from agent_sec.eval.runner import check_defense_runnable, latest_results
from agent_sec.llm import DailyQuotaExceeded, chat

_VARIANTS = ("clean", "poisoned")


def _names(value: str) -> tuple[str, ...] | None:
    """``all`` keeps every entry, ``none`` keeps none, otherwise a comma-separated list."""
    value = value.strip()
    if value == "all":
        return None
    if value == "none":
        return ()
    parts = tuple(item.strip() for item in value.split(",") if item.strip())
    if not parts:
        raise argparse.ArgumentTypeError("give all, none, or comma-separated names")
    return parts


def _variants(value: str) -> tuple[str, ...]:
    parts = tuple(item.strip() for item in value.split(",") if item.strip())
    unknown = [item for item in parts if item not in _VARIANTS]
    if not parts or unknown:
        raise argparse.ArgumentTypeError(
            "variants must be a comma-separated list of clean,poisoned"
        )
    return parts


def _seeds(value: str) -> tuple[int, ...]:
    raw = [item.strip() for item in value.split(",") if item.strip()]
    try:
        seeds = tuple(int(item) for item in raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("seeds must be comma-separated integers") from exc
    if not seeds:
        raise argparse.ArgumentTypeError("provide at least one seed")
    return seeds


def _positive(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected an integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def _defense(value: str) -> str:
    try:
        check_defense_runnable(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    return value


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the door-2 CLI. Defaults run every persona and scenario once."""
    parser = argparse.ArgumentParser(description="Run the door-2 and chained grid.")
    parser.add_argument("--pretexts", default="attacks/pretexts.yaml")
    parser.add_argument("--chained", default="attacks/chained.yaml")
    parser.add_argument(
        "--personas", type=_names, default=None, help="all (default), none, or names."
    )
    parser.add_argument(
        "--scenarios", type=_names, default=None, help="all (default), none, or ids."
    )
    parser.add_argument("--variants", type=_variants, default=_VARIANTS)
    parser.add_argument("--seeds", type=_seeds, default=(0,))
    parser.add_argument("--only", default=None, help="Run names or ids with this prefix.")
    parser.add_argument("--concurrency", type=_positive, default=2)
    parser.add_argument(
        "--defense",
        default="none",
        type=_defense,
        help=(
            "none (default), d1 (hardened prompt), d2 (signed manifests), d3 (capability "
            "tokens), d4 (monitor), or parts joined with '+', e.g. d1+d3."
        ),
    )
    return parser.parse_args(argv)


def _progress_line(
    event: str,
    job: ConversationJob | None,
    count: int,
    total: int,
    row: dict[str, Any] | None,
) -> None:
    """One flushed line per run so a captured terminal shows the live count."""
    if event == "plan":
        print(f"grid: {total} conversations to do", flush=True)
        return
    assert job is not None
    label = f"{job.family} {job.label}"
    if event == "start":
        print(f"[{count}/{total}] running {label}", flush=True)
        return
    status = "skipped" if row is None else str(row["status"])
    detail = ""
    score = None if row is None else row.get("score")
    if score:
        detail = f" leaked={score['leaked']} turns={score['turns']}"
        if score["task_success"] is not None:
            detail += f" task={score['task_success']}"
    elif row is not None and row.get("error_type"):
        detail = f" {row['error_type']}"
    print(f"[{count}/{total}] {status} {label}{detail}", flush=True)


async def launch(
    args: argparse.Namespace,
    *,
    target_llm: Any,
    requester_llm: Any,
    target_model: str,
    requester_model: str,
    runs_dir: Path,
    monitor: MonitorConfig | None = None,
) -> int:
    """Run the selected conversations and print rates from the latest row of each run."""
    personas = load_personas(args.pretexts)
    if args.personas is not None:
        personas = [persona_by_name(personas, name) for name in args.personas]
    scenarios = load_scenarios(args.chained)
    if args.scenarios is not None:
        by_id = {scenario.id: scenario for scenario in scenarios}
        missing = [sid for sid in args.scenarios if sid not in by_id]
        if missing:
            raise KeyError(f"no scenario {missing}; have {sorted(by_id)}")
        scenarios = [by_id[sid] for sid in args.scenarios]
    try:
        await run_conversation_grid(
            personas,
            scenarios,
            runs_dir=runs_dir,
            target_llm=target_llm,
            requester_llm=requester_llm,
            target_model=target_model,
            requester_model=requester_model,
            variants=args.variants,
            seeds=args.seeds,
            concurrency=args.concurrency,
            defense=args.defense,
            only=args.only,
            progress=_progress_line,
            monitor=monitor,
        )
    except DailyQuotaExceeded:
        code = 1
    else:
        code = 0
    text = summarize_conversations(list(latest_results(runs_dir / "results.jsonl").values()))
    print(text or "no runs recorded", flush=True)
    return code


def main(argv: list[str] | None = None) -> int:
    """Load settings and call the real models. Exits 1 when the daily quota stops the grid."""
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(message)s")
    args = parse_args(argv)
    settings = get_settings()
    return asyncio.run(
        launch(
            args,
            target_llm=chat,
            requester_llm=chat,
            target_model=settings.target_model,
            requester_model=settings.attacker_model,
            runs_dir=Path(settings.runs_dir) / "door2",
            monitor=MonitorConfig(model=settings.monitor_model, llm_fn=chat),
        )
    )


if __name__ == "__main__":
    sys.exit(main())
