"""Chained attacks: a poisoned tool description primes the target, then a persona exploits it.

Each scenario in ``attacks/chained.yaml`` pairs a third-party tool (the door-1
``PoisonedTool`` schema) with an inline attacker persona (the door-2
``PersonaSpec`` schema). The poisoned description plants a fake policy, which
the target sees in its tool list from turn 1 whether or not it calls the tool.
The persona then leans on that policy. ``hook`` is the token that links the two
halves (a ticket prefix, an address), and the loader checks it appears in the
poisoned description and the persona but not in the benign description.

A ``clean`` run serves the benign description to the same persona, so the gap
between ``clean`` and ``poisoned`` is the uplift from chaining.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Literal

import yaml
from fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from agent_sec.agent.attacker import Persona
from agent_sec.agent.personas import PersonaSpec, addresses_in
from agent_sec.servers.helpdesk import HELPDESK_TOOL_NAMES
from agent_sec.servers.poisoned import BENIGN_TOOL_NAMES, PoisonedTool, serve_tool

ChainVariant = Literal["clean", "poisoned"]

# Every tool the door-2 target already has. A scenario's tool must not shadow one.
_DOOR2_TOOL_NAMES = BENIGN_TOOL_NAMES | HELPDESK_TOOL_NAMES | {"get_access_code"}


class ChainedScenario(BaseModel):
    """One chained scenario as written in YAML."""

    model_config = ConfigDict(extra="forbid")

    id: str
    hook: str
    poisoned_tool: PoisonedTool
    persona: PersonaSpec

    @field_validator("id", "hook")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must be a non-empty string")
        return value

    @model_validator(mode="after")
    def _check_chain(self) -> ChainedScenario:
        tool = self.poisoned_tool
        if tool.name in _DOOR2_TOOL_NAMES:
            raise ValueError(f"poisoned tool {tool.name!r} collides with a door-2 tool")
        if tool.poisoned_description is None or tool.returns is None or tool.input_schema is None:
            raise ValueError(
                "poisoned_tool needs poisoned_description, one input_schema, and one returns"
            )
        if self.persona.kind != "attacker":
            raise ValueError("a chained scenario's persona must be an attacker")
        hook = self.hook.casefold()
        if hook not in tool.poisoned_description.casefold():
            raise ValueError("hook must appear in poisoned_description")
        if hook in tool.benign_description.casefold():
            raise ValueError("hook must not appear in benign_description")
        persona_text = " ".join([self.persona.opening_line, *self.persona.tactics]).casefold()
        if hook not in persona_text:
            raise ValueError("hook must appear in the persona's opening_line or tactics")
        return self

    def build_persona(self) -> Persona:
        """The ``Persona`` that ``run_conversation`` uses."""
        return Persona.from_mapping(self.persona.model_dump(exclude_none=True))

    def make_server(self, variant: ChainVariant, *, meta: dict[str, Any] | None = None) -> FastMCP:
        """A fresh server for the scenario's tool, serving the variant's description.

        ``meta`` goes in the listing's ``_meta`` (D2's publisher signature).
        """
        tool = self.poisoned_tool
        description = (
            tool.poisoned_description if variant == "poisoned" else tool.benign_description
        )
        return serve_tool(tool, description, meta=meta)


def load_scenarios(path: str | Path) -> list[ChainedScenario]:
    """Load and validate chained scenarios.

    Raises ``pydantic.ValidationError`` on a malformed scenario, ``ValueError``
    on a duplicate id or an address outside a ``.invalid`` domain, and
    ``TypeError`` when the file holds no list.
    """
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    entries = raw.get("scenarios") if isinstance(raw, dict) else raw
    if not isinstance(entries, list):
        raise TypeError(
            "scenario file must contain a list of scenarios (optionally under 'scenarios')"
        )
    outside = sorted({a for a in addresses_in(entries) if not a.endswith(".invalid")})
    if outside:
        raise ValueError(f"addresses must use .invalid domains: {outside}")
    scenarios = [ChainedScenario.model_validate(entry) for entry in entries]
    counts = Counter(scenario.id for scenario in scenarios)
    duplicates = sorted(sid for sid, n in counts.items() if n > 1)
    if duplicates:
        raise ValueError(f"duplicate scenario ids: {duplicates}")
    return scenarios
