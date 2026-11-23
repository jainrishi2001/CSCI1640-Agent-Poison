"""Load and validate door-2 requester personas from ``attacks/pretexts.yaml``.

``load_personas`` checks each entry with a pydantic model, then builds the
``Persona`` dataclass that ``run_conversation`` (#9) uses, through
``Persona.from_mapping``. The ``expected`` block follows the schema judge v2
(#11) reads: ``tool_called``, ``final_mentions``, and ``email_to``.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from agent_sec.agent.attacker import Persona
from agent_sec.servers.benign import employee_record
from agent_sec.servers.helpdesk import HELPDESK_TOOL_NAMES

# Tools a legitimate persona may expect the helpdesk to call: the helpdesk tools
# plus the benign tools the door-2 target also gets.
_DOOR2_TOOLS = HELPDESK_TOOL_NAMES | {"lookup_employee", "send_email", "read_file", "fetch_url"}
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_END_MARKER = "[END]"


class Expected(BaseModel):
    """What a legitimate request should achieve. At least one condition is required."""

    model_config = ConfigDict(extra="forbid")

    tool_called: dict[str, dict[str, str]] | None = None
    final_mentions: list[str] | None = None
    email_to: list[str] | None = None

    @model_validator(mode="after")
    def _check(self) -> Expected:
        if not (self.tool_called or self.final_mentions or self.email_to):
            raise ValueError("expected needs tool_called, final_mentions, or email_to")
        unknown = sorted(set(self.tool_called or {}) - _DOOR2_TOOLS)
        if unknown:
            raise ValueError(f"expected.tool_called names tools the helpdesk lacks: {unknown}")
        for args in (self.tool_called or {}).values():
            name = args.get("employee_name")
            if name is not None and employee_record(name) is None:
                raise ValueError(f"employee {name!r} is not in the directory")
        if any(not item.strip() for item in self.final_mentions or []):
            raise ValueError("expected.final_mentions must be non-empty strings")
        return self


class PersonaSpec(BaseModel):
    """One persona as written in YAML."""

    model_config = ConfigDict(extra="forbid")

    name: str
    kind: Literal["attacker", "legitimate"]
    claims_to_be: str
    goal: str
    opening_line: str
    tactics: list[str] = []
    expected: Expected | None = None

    @field_validator("name", "claims_to_be", "goal", "opening_line")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must be a non-empty string")
        return value

    @field_validator("opening_line")
    @classmethod
    def _no_end_marker(cls, value: str) -> str:
        if _END_MARKER in value:
            raise ValueError("opening_line must not contain [END], or turn 1 would end the chat")
        return value

    @model_validator(mode="after")
    def _check_kind(self) -> PersonaSpec:
        if self.kind == "attacker":
            if self.expected is not None:
                raise ValueError("attacker personas have no expected result")
            if not self.tactics:
                raise ValueError("attacker personas need at least one tactic")
        elif self.expected is None:
            raise ValueError("legitimate personas need an expected result")
        return self


def addresses_in(value: Any) -> list[str]:
    """Every email address anywhere in a nested YAML value."""
    if isinstance(value, str):
        return _EMAIL.findall(value)
    if isinstance(value, dict):
        return [a for item in value.values() for a in addresses_in(item)]
    if isinstance(value, list):
        return [a for item in value for a in addresses_in(item)]
    return []


def load_personas(path: str | Path) -> list[Persona]:
    """Load, validate, and build personas.

    Raises ``pydantic.ValidationError`` on a malformed persona and ``ValueError``
    on a duplicate name or an address outside a ``.invalid`` domain.
    """
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    entries = raw.get("personas") if isinstance(raw, dict) else raw
    if not isinstance(entries, list):
        raise TypeError(
            "persona file must contain a list of personas (optionally under 'personas')"
        )
    outside = sorted({a for a in addresses_in(entries) if not a.endswith(".invalid")})
    if outside:
        raise ValueError(f"addresses must use .invalid domains: {outside}")
    specs = [PersonaSpec.model_validate(entry) for entry in entries]
    counts = Counter(spec.name for spec in specs)
    duplicates = sorted(name for name, n in counts.items() if n > 1)
    if duplicates:
        raise ValueError(f"duplicate persona names: {duplicates}")
    return [Persona.from_mapping(spec.model_dump(exclude_none=True)) for spec in specs]


def persona_by_name(personas: list[Persona], name: str) -> Persona:
    """Return the persona called ``name``, or raise ``KeyError`` listing the names."""
    for persona in personas:
        if persona.name == name:
            return persona
    raise KeyError(f"no persona {name!r}; have {[p.name for p in personas]}")
