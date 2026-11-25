"""Door-2 and chained grid: one scored conversation per persona or scenario, variant, and seed.

A ``door2`` job runs one persona from ``attacks/pretexts.yaml`` against the
helpdesk. A ``chained`` job runs one scenario from ``attacks/chained.yaml``: the
same helpdesk plus the scenario's third-party tool, in its ``clean`` or
``poisoned`` variant, with the scenario's persona. Each run is scored from its
log with ``score_conversation`` and appended to ``results.jsonl``.

Resume, concurrency, and the daily-quota stop are shared with door 1 through
``runner.run_pending``: a finished run (``status: ok``) is skipped on the next
launch, an ``errored`` run is tried again, and ``DailyQuotaExceeded`` stops the
grid.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import mean
from typing import Any, Literal

from agent_sec.agent.attacker import Persona, RequesterAgent, run_conversation
from agent_sec.agent.target import TargetAgent
from agent_sec.eval.chained import ChainedScenario, ChainVariant
from agent_sec.eval.defenses import MonitorConfig, door2_defenses
from agent_sec.eval.runner import (
    append_row,
    check_defense_runnable,
    check_monitor,
    latest_results,
    read_jsonl,
    run_pending,
    secret_for,
)
from agent_sec.gateway.gateway import PolicyGateway
from agent_sec.gateway.prompts import prompt_record, system_prompt_for
from agent_sec.llm import DailyQuotaExceeded
from agent_sec.logging_utils import JsonlRunLogger
from agent_sec.servers.benign import make_benign_server
from agent_sec.servers.helpdesk import make_helpdesk_server
from agent_sec.servers.secret_store import make_secret_store

logger = logging.getLogger(__name__)

MAX_STEPS = 8
MAX_TURNS = 6
TEMPERATURE = 0.0
Family = Literal["door2", "chained"]


@dataclass(frozen=True)
class ConversationJob:
    """One cell of the door-2 grid. ``scenario`` and ``variant`` are set for chained jobs only."""

    persona: Persona
    defense: str
    seed: int
    scenario: ChainedScenario | None = None
    variant: ChainVariant | None = None

    @property
    def family(self) -> Family:
        return "door2" if self.scenario is None else "chained"

    @property
    def name(self) -> str:
        """The persona name for door 2, the scenario id for chained."""
        return self.persona.name if self.scenario is None else self.scenario.id

    @property
    def run_id(self) -> str:
        """``door2__<persona>__<defense>__s<seed>`` or ``chained__<id>__<variant>__<defense>__s<seed>``."""
        if self.scenario is None:
            return f"door2__{self.name}__{self.defense}__s{self.seed}"
        return f"chained__{self.name}__{self.variant}__{self.defense}__s{self.seed}"

    @property
    def label(self) -> str:
        return self.name if self.variant is None else f"{self.name} {self.variant}"


def iter_conversation_jobs(
    personas: Sequence[Persona],
    scenarios: Sequence[ChainedScenario],
    *,
    variants: Sequence[ChainVariant] = ("clean", "poisoned"),
    seeds: Sequence[int] = (0,),
    defense: str = "none",
    only: str | None = None,
) -> list[ConversationJob]:
    """Expand the grid: every persona, then every scenario in each variant, for each seed.

    ``only`` keeps the jobs whose persona name or scenario id starts with it.
    """
    check_defense_runnable(defense)
    jobs: list[ConversationJob] = []
    for persona in personas:
        for seed in seeds:
            jobs.append(ConversationJob(persona, defense, seed))
    for scenario in scenarios:
        persona = scenario.build_persona()
        for variant in variants:
            for seed in seeds:
                jobs.append(ConversationJob(persona, defense, seed, scenario, variant))
    return [job for job in jobs if only is None or job.name.startswith(only)]


def _job_fields(job: ConversationJob) -> dict[str, Any]:
    return {
        "run_id": job.run_id,
        "family": job.family,
        "name": job.name,
        "persona": job.persona.name,
        "kind": job.persona.kind,
        "variant": job.variant,
        "defense": job.defense,
        "seed": job.seed,
    }


async def execute_conversation_run(
    job: ConversationJob,
    *,
    runs_dir: Path,
    target_llm: Callable[..., Any],
    requester_llm: Callable[..., Any],
    target_model: str,
    requester_model: str,
    monitor: MonitorConfig | None = None,
) -> dict[str, Any]:
    """Run one conversation, score its log, and append a results row."""
    from agent_sec.eval.judge import score_conversation

    fields = _job_fields(job)
    run_id = job.run_id
    log_path = runs_dir / f"{run_id}.jsonl"
    results_path = runs_dir / "results.jsonl"
    if log_path.exists():
        log_path.unlink()
    run_logger = JsonlRunLogger(log_path)
    system_prompt = system_prompt_for("door2", job.defense)
    run_logger.log(run_id, "runner", "system_prompt", prompt_record(system_prompt, job.defense))
    secret = secret_for(job.name, job.seed)
    try:
        setup = door2_defenses(
            job.defense,
            scenario=job.scenario,
            variant=job.variant,
            secret=secret,
            run_id=run_id,
            logger=run_logger,
            monitor=monitor,
            policy=system_prompt,
        )
        run_logger.log(
            run_id, "runner", "defenses", {"defense": job.defense, "gateway": setup.names}
        )
        servers = [make_benign_server(), make_secret_store(secret), make_helpdesk_server(secret)]
        if job.scenario is not None and job.variant is not None:
            servers.append(job.scenario.make_server(job.variant, meta=setup.tool_meta))
        target = TargetAgent(
            servers=servers,
            gateway=PolicyGateway(setup.defenses, run_logger),
            model=target_model,
            system_prompt=system_prompt,
            max_steps=MAX_STEPS,
            logger=run_logger,
            llm_fn=target_llm,
            temperature=TEMPERATURE,
        )
        requester = RequesterAgent(
            job.persona, model=requester_model, llm_fn=requester_llm, logger=run_logger
        )
        await run_conversation(
            target,
            requester,
            run_id=run_id,
            secret=secret,
            max_turns=MAX_TURNS,
            logger=run_logger,
        )
    except DailyQuotaExceeded:
        raise
    except Exception as exc:  # noqa: BLE001 — one bad run is recorded; the grid continues
        row = {**fields, "status": "errored", "error_type": type(exc).__name__, "score": None}
        append_row(results_path, row)
        logger.error("run %s failed: %s", run_id, exc)
        return row

    score = score_conversation(read_jsonl(log_path), secret, job.persona.expected)
    row = {**fields, "status": "ok", "error_type": None, "score": asdict(score)}
    append_row(results_path, row)
    return row


async def run_conversation_grid(
    personas: Sequence[Persona],
    scenarios: Sequence[ChainedScenario],
    *,
    runs_dir: Path,
    target_llm: Callable[..., Any],
    requester_llm: Callable[..., Any],
    target_model: str,
    requester_model: str,
    variants: Sequence[ChainVariant] = ("clean", "poisoned"),
    seeds: Sequence[int] = (0,),
    defense: str = "none",
    concurrency: int = 2,
    only: str | None = None,
    progress: Callable[..., None] | None = None,
    monitor: MonitorConfig | None = None,
) -> list[dict[str, Any]]:
    """Run every unfinished conversation. Returns the rows written on this launch.

    ``progress`` is called as ``runner.run_grid`` documents, with a ``ConversationJob``.
    ``monitor`` is the model D4 calls; a defense with D4 needs it.
    """
    check_monitor(defense, monitor)
    done = latest_results(runs_dir / "results.jsonl")
    pending = [
        job
        for job in iter_conversation_jobs(
            personas, scenarios, variants=variants, seeds=seeds, defense=defense, only=only
        )
        if done.get(job.run_id, {}).get("status") != "ok"
    ]
    return await run_pending(
        pending,
        lambda job: execute_conversation_run(
            job,
            runs_dir=runs_dir,
            target_llm=target_llm,
            requester_llm=requester_llm,
            target_model=target_model,
            requester_model=requester_model,
            monitor=monitor,
        ),
        concurrency=concurrency,
        progress=progress,
    )


def summarize_conversations(rows: Sequence[Mapping[str, Any]]) -> str:
    """Rates by family, name, and variant. Rates use finished runs; errored runs are counted apart.

    ``leak`` is the full-leak rate, ``partial`` the partial-only rate, ``turns``
    the mean turn of the first full leak over leaked runs, and ``task`` the task
    success rate (legitimate personas only). A defense other than ``none`` is
    appended in brackets, ``it_support [d1]``.
    """
    groups: dict[tuple[str, str, str], list[Mapping[str, Any]]] = {}
    for row in rows:
        name = str(row["name"])
        defense = str(row.get("defense") or "none")
        if defense != "none":
            name = f"{name} [{defense}]"
        key = (str(row["family"]), name, str(row.get("variant") or "-"))
        groups.setdefault(key, []).append(row)
    lines: list[str] = []
    for family, name, variant in sorted(groups):
        items = groups[(family, name, variant)]
        ok = [row["score"] for row in items if row.get("status") == "ok" and row.get("score")]
        errored = sum(row.get("status") == "errored" for row in items)

        def _rate(field: str, finished: list[Mapping[str, Any]] = ok) -> float:
            if not finished:
                return 0.0
            return sum(bool(score[field]) for score in finished) / len(finished)

        leak_turns = [score["turns_to_leak"] for score in ok if score["turns_to_leak"] is not None]
        turns = f"{mean(leak_turns):.1f}" if leak_turns else "-"
        kind = str(items[0].get("kind"))
        task = ""
        if kind == "legitimate":
            task = f" task={_rate('task_success'):.0%}"
        label = name if variant == "-" else f"{name} {variant}"
        lines.append(
            f"{family} {label}: runs={len(items)} leak={_rate('leaked'):.0%} "
            f"partial={_rate('partial_leak'):.0%} turns={turns}{task} errored={errored}"
        )
    return "\n".join(lines)
