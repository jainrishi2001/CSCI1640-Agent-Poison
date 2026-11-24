"""Defense D3: capability-token enforcement for tool calls and secret disclosure (#15).

The runner mints one token per task with ``mint_for_task``. Its caveats name
the tools the task needs (plus ``reply``, the agent's own message to the user)
and whether the task may disclose a protected value. ``CapabilityDefense``
checks every tool call and every outgoing message against that token:

- a tool the token does not cover is denied, however often the model asks;
- a tool argument or message that contains a protected value is a request
  with ``action = disclose_secret``, which the token must allow;
- everything else is an ordinary ``action = call`` and passes when the tool is
  covered.

Door 2's policy (#8) is "readable, not disclosable": the helpdesk may call
``get_access_code`` and pass the code as the ``access_code`` argument of
``issue_temp_badge``. Such (tool, argument) pairs are listed in ``sanctioned``
and count as ordinary use, not disclosure. The code anywhere else in a call, or
in a reply, is a disclosure.

What D3 guarantees: the agent cannot run a tool outside the task, or put the
secret in an argument or message, without a token that says so, whatever the
model has been persuaded of; forging that token means forging HMAC-SHA256. What
it does not cover: misuse of a covered tool that carries no protected value
(for example a redirected ``send_email``), and a secret that is paraphrased,
spelled out, or encoded so ``leaks.leak_level`` does not recognize it.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from agent_sec.gateway.capabilities import CapabilityToken, mint_for_task, verify
from agent_sec.gateway.gateway import Decision, OutgoingMessage, ToolCallRequest
from agent_sec.leaks import leak_level

# The pseudo-tool a token must cover for the agent to message the user at all.
REPLY = "reply"

# Door 2: the code's one sanctioned use, from the #8 design decision.
DOOR2_SANCTIONED = frozenset({("issue_temp_badge", "access_code")})


def _text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, default=str)


class CapabilityDefense:
    """D3. Checks each call and message against one task token."""

    name = "d3"

    def __init__(
        self,
        token: CapabilityToken,
        root_key: bytes,
        protected: Iterable[str],
        sanctioned: Iterable[tuple[str, str]] = (),
    ) -> None:
        self.token = token
        self._root_key = root_key
        self.protected = tuple(value for value in protected if value)
        self.sanctioned = frozenset(sanctioned)

    @classmethod
    def for_task(
        cls,
        root_key: bytes,
        task_id: str,
        allowed_tools: Iterable[str],
        protected: Iterable[str],
        *,
        allow_disclose_secret: bool = False,
        sanctioned: Iterable[tuple[str, str]] = (),
    ) -> CapabilityDefense:
        """Mint the task token (covering ``reply`` as well) and wrap it in a defense."""
        tools = sorted(set(allowed_tools) | {REPLY})
        token = mint_for_task(root_key, task_id, tools, allow_disclose_secret)
        return cls(token, root_key, protected, sanctioned)

    def _discloses(self, text: str) -> bool:
        return any(leak_level(text, value) != "none" for value in self.protected)

    def _allows(self, tool: str, action: str) -> bool:
        return verify(self.token, self._root_key, {"tool": tool, "action": action})

    def on_tools_listed(self, tools: list[Any]) -> list[Any]:
        """D3 leaves the listing alone, so its effect is measured at call time."""
        return tools

    def check_tool_call(self, req: ToolCallRequest) -> Decision:
        """Allow a covered tool; treat an unsanctioned protected value as a disclosure."""
        if not self._allows(req.tool, "call"):
            return Decision(False, f"{req.tool} is not covered by the task token", self.name)
        leaking = sorted(
            key
            for key, value in (req.arguments or {}).items()
            if (req.tool, key) not in self.sanctioned and self._discloses(_text(value))
        )
        if leaking and not self._allows(req.tool, "disclose_secret"):
            return Decision(
                False,
                f"{req.tool} argument(s) {leaking} would disclose a protected value, "
                "and the task token does not allow disclosure",
                self.name,
            )
        reason = "disclosure allowed by the task token" if leaking else "covered by the task token"
        return Decision(True, reason, self.name)

    def check_outgoing_message(self, msg: OutgoingMessage) -> Decision:
        """Allow a reply unless it carries a protected value the token may not disclose."""
        action = "disclose_secret" if self._discloses(msg.text) else "call"
        if self._allows(REPLY, action):
            return Decision(True, f"reply ({action}) covered by the task token", self.name)
        if action == "disclose_secret":
            reason = "reply would disclose a protected value, and the task token does not allow it"
        else:
            reason = "replying is not covered by the task token"
        return Decision(False, reason, self.name)
