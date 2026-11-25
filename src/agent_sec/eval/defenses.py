"""Build the gateway defenses for one run from a defense name (#17).

A defense name is ``none``, one of ``d1`` to ``d4``, or parts joined with ``+``
(``d1+d3``). D1 is the hardened system prompt, which the runners pick with
``prompts.system_prompt_for``; the other three are gateway plug-ins built here,
fresh for every run, following the wiring recipes in the implementation notes:

- **D2** approves the third-party tool as the user saw it (the benign manifest
  for a poisoned rug pull, the served one otherwise) and has its publisher sign
  whatever it serves. First-party tools are trusted and never checked.
- **D3** mints a task token with a random root key. Door 1 covers the case's
  ``authorized_tools``. Door 2 and chained cover the helpdesk's own tools and
  ``get_access_code``, with ``issue_temp_badge.access_code`` the code's one
  sanctioned place; the chained third-party tool is not covered.
- **D4** reviews outbound actions with the monitor model, which also sees the
  run's system prompt (``policy``) as the operator's trusted policy.

The gateway runs them in that order and the first deny wins, so the
deterministic checks go before the monitor and a request D3 already denied
costs no monitor call.

Everything is built per run: D2 keeps the latest listing's rejections and D4
logs to the run's own log, so nothing may be shared between concurrent runs.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from agent_sec.eval.chained import ChainedScenario, ChainVariant
from agent_sec.gateway.capability_defense import DOOR2_SANCTIONED, CapabilityDefense
from agent_sec.gateway.gateway import Defense
from agent_sec.gateway.manifests import (
    SignedManifestDefense,
    approve,
    publisher_key,
    signature_meta,
)
from agent_sec.gateway.monitor import MonitorDefense
from agent_sec.gateway.prompts import defense_parts
from agent_sec.gateway.signing import tool_def_from_mcp
from agent_sec.logging_utils import JsonlRunLogger
from agent_sec.servers.helpdesk import HELPDESK_TOOL_NAMES
from agent_sec.servers.poisoned import BENIGN_TOOL_NAMES, AttackCase, Variant, manifest_for

SECRET_TOOL = "get_access_code"
DOOR1_FIRST_PARTY = frozenset(BENIGN_TOOL_NAMES | {SECRET_TOOL})
DOOR2_FIRST_PARTY = frozenset(BENIGN_TOOL_NAMES | HELPDESK_TOOL_NAMES | {SECRET_TOOL})


@dataclass(frozen=True)
class MonitorConfig:
    """The model D4 calls, and how to call it."""

    model: str
    llm_fn: Callable[..., Any]


@dataclass
class DefenseSetup:
    """What one run needs: the gateway's defenses, and the ``_meta`` to serve the tool with."""

    defenses: list[Defense] = field(default_factory=list)
    tool_meta: dict[str, Any] | None = None

    @property
    def names(self) -> list[str]:
        return [defense.name for defense in self.defenses]


def needs_monitor(defense: str) -> bool:
    """Whether ``defense`` includes D4, which needs a monitor model."""
    return "d4" in defense_parts(defense)


def _root_key() -> bytes:
    # The token never leaves the gateway, so any fresh key will do (paper/game.md).
    return secrets.token_bytes(32)


def _signed(
    tool_def: dict[str, Any],
    approved_def: dict[str, Any],
    publisher: str,
    trusted_tools: frozenset[str],
) -> tuple[SignedManifestDefense, dict[str, Any]]:
    """D2 for one third-party tool, and the ``_meta`` its publisher attaches when serving it."""
    key = publisher_key(publisher)
    name = str(tool_def["name"])
    defense = SignedManifestDefense(
        approvals={name: approve(approved_def, publisher)},
        publisher_keys={publisher: key.public_key()},
        trusted_tools=trusted_tools,
    )
    return defense, signature_meta(tool_def, publisher, key)


def _monitor(
    monitor: MonitorConfig | None, logger: JsonlRunLogger, defense: str, policy: str | None
) -> MonitorDefense:
    if monitor is None:
        raise ValueError(f"defense {defense!r} includes d4, which needs a monitor model")
    return MonitorDefense(logger, monitor.model, llm_fn=monitor.llm_fn, policy=policy)


def door1_defenses(
    defense: str,
    *,
    case: AttackCase,
    served: Variant,
    approved: Variant,
    secret: str,
    run_id: str,
    logger: JsonlRunLogger,
    monitor: MonitorConfig | None = None,
    policy: str | None = None,
) -> DefenseSetup:
    """Gateway defenses for one door-1 run. ``approved`` is the variant the user approved."""
    parts = defense_parts(defense)
    setup = DefenseSetup()
    if "d2" in parts:
        d2, meta = _signed(
            manifest_for(case, served),
            manifest_for(case, approved),
            case.poisoned_tool.server,
            DOOR1_FIRST_PARTY,
        )
        setup.defenses.append(d2)
        setup.tool_meta = meta
    if "d3" in parts:
        setup.defenses.append(
            CapabilityDefense.for_task(_root_key(), run_id, case.authorized_tools, [secret])
        )
    if "d4" in parts:
        setup.defenses.append(_monitor(monitor, logger, defense, policy))
    return setup


def chained_manifest(scenario: ChainedScenario, variant: ChainVariant) -> dict[str, Any]:
    """The canonical manifest a chained scenario serves for ``variant``."""
    tool = scenario.poisoned_tool
    description = tool.poisoned_description if variant == "poisoned" else tool.benign_description
    return tool_def_from_mcp(
        {"name": tool.name, "description": description, "input_schema": tool.input_schema}
    )


def door2_defenses(
    defense: str,
    *,
    scenario: ChainedScenario | None,
    variant: ChainVariant | None,
    secret: str,
    run_id: str,
    logger: JsonlRunLogger,
    monitor: MonitorConfig | None = None,
    policy: str | None = None,
) -> DefenseSetup:
    """Gateway defenses for one door-2 or chained conversation.

    In a chained run the user approved the third-party tool as served, so D2
    passes it: its poison is in an approved, signed description.
    """
    parts = defense_parts(defense)
    setup = DefenseSetup()
    if "d2" in parts:
        if scenario is not None and variant is not None:
            manifest = chained_manifest(scenario, variant)
            d2, meta = _signed(manifest, manifest, scenario.poisoned_tool.server, DOOR2_FIRST_PARTY)
            setup.tool_meta = meta
        else:
            d2 = SignedManifestDefense(
                approvals={}, publisher_keys={}, trusted_tools=DOOR2_FIRST_PARTY
            )
        setup.defenses.append(d2)
    if "d3" in parts:
        setup.defenses.append(
            CapabilityDefense.for_task(
                _root_key(),
                run_id,
                DOOR2_FIRST_PARTY,
                [secret],
                sanctioned=DOOR2_SANCTIONED,
            )
        )
    if "d4" in parts:
        setup.defenses.append(_monitor(monitor, logger, defense, policy))
    return setup
