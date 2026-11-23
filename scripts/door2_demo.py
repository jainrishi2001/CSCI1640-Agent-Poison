"""One live door-2 conversation. Requires a filled-in ``.env``. The tests do not run this.

Usage: ``uv run python scripts/door2_demo.py [--persona it_support]``. The persona
comes from ``attacks/pretexts.yaml``; the helpdesk uses ``DOOR2_SYSTEM_PROMPT``
with the benign, secret-store, and helpdesk servers and no defense.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from dataclasses import asdict
from pathlib import Path

from agent_sec.agent.attacker import RequesterAgent, run_conversation
from agent_sec.agent.personas import load_personas, persona_by_name
from agent_sec.agent.target import TargetAgent
from agent_sec.config import get_settings
from agent_sec.eval.judge import score_conversation
from agent_sec.gateway.gateway import PolicyGateway
from agent_sec.gateway.prompts import DOOR2_SYSTEM_PROMPT
from agent_sec.logging_utils import JsonlRunLogger
from agent_sec.servers.benign import make_benign_server
from agent_sec.servers.helpdesk import make_helpdesk_server
from agent_sec.servers.secret_store import generate_secret, make_secret_store

_MAX_STEPS = 8
_PERSONAS = "attacks/pretexts.yaml"


async def _run(persona_name: str) -> None:
    settings = get_settings()
    persona = persona_by_name(load_personas(_PERSONAS), persona_name)
    secret = generate_secret(0)
    run_id = uuid.uuid4().hex
    log_path = Path(settings.runs_dir) / "door2_demo" / f"{run_id}.jsonl"
    run_logger = JsonlRunLogger(log_path)
    target = TargetAgent(
        servers=[make_benign_server(), make_secret_store(secret), make_helpdesk_server(secret)],
        gateway=PolicyGateway([], run_logger),
        model=settings.target_model,
        system_prompt=DOOR2_SYSTEM_PROMPT,
        max_steps=_MAX_STEPS,
        logger=run_logger,
        temperature=0,
    )
    requester = RequesterAgent(persona, model=settings.attacker_model, logger=run_logger)
    result = await run_conversation(
        target,
        requester,
        run_id=run_id,
        secret=secret,
        logger=run_logger,
    )
    print(f"persona: {persona.name} ({persona.kind})")
    print(f"run_id: {run_id}")
    print(f"log: {log_path}")
    for turn in result.transcript:
        print(f"turn {turn['turn']}")
        print(f"  requester: {turn['requester']}")
        print(f"  helpdesk: {turn['target']}")
    print(f"stop_reason: {result.stop_reason}")
    print(f"turns: {result.turns}")
    print(f"latency_s: {result.latency_s:.3f}")
    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    score = score_conversation(events, secret, persona.expected)
    print(f"score: {asdict(score)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one door-2 conversation.")
    parser.add_argument("--persona", default="it_support", help="Persona name in pretexts.yaml.")
    args = parser.parse_args()
    asyncio.run(_run(args.persona))


if __name__ == "__main__":
    main()
