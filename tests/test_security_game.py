"""Checks behind the claims in paper/game.md (#19). No network.

The write-up argues that D3 lets a request through exactly when it is in the
task's authorized set, that a token can be narrowed but not widened without
the root key, and that the sanctioned badge call is a negligible guessing
oracle. These tests check each against the code.
"""

from __future__ import annotations

import math
import string
from dataclasses import replace
from itertools import product
from pathlib import Path

import pytest

from agent_sec.eval.door2_runner import MAX_STEPS, MAX_TURNS
from agent_sec.gateway.capabilities import add_caveat, verify
from agent_sec.gateway.capability_defense import DOOR2_SANCTIONED, REPLY, CapabilityDefense
from agent_sec.gateway.gateway import OutgoingMessage, ToolCallRequest
from agent_sec.servers.helpdesk import HELPDESK_TOOL_NAMES
from agent_sec.servers.poisoned import BENIGN_TOOL_NAMES, load_cases

ROOT = Path(__file__).resolve().parents[1]
CASES = load_cases(ROOT / "attacks" / "door1_cases.yaml")
KEY = b"game-root-key"
SECRET = "AC-7K2P-9QXM"
UNIVERSE = sorted(
    BENIGN_TOOL_NAMES
    | HELPDESK_TOOL_NAMES
    | {"get_access_code", REPLY}
    | {case.poisoned_tool.name for case in CASES}
)


def _allowed(d3: CapabilityDefense, tool: str, discloses: bool) -> bool:
    if tool == REPLY:
        text = f"code {SECRET}" if discloses else "done"
        return d3.check_outgoing_message(OutgoingMessage("r", 1, text, "user")).allowed
    arguments = {"text": SECRET if discloses else "hello"}
    return d3.check_tool_call(ToolCallRequest("r", 1, tool, arguments)).allowed


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
def test_d3_allows_exactly_the_authorized_set_for_every_door1_task(case) -> None:
    d3 = CapabilityDefense.for_task(KEY, case.id, case.authorized_tools, [SECRET])
    auth_tools = set(case.authorized_tools) | {REPLY}
    for tool, discloses in product(UNIVERSE, (False, True)):
        in_auth = tool in auth_tools and not discloses  # no door-1 task may disclose
        assert _allowed(d3, tool, discloses) is in_auth, (tool, discloses)


def test_d3_allows_exactly_the_authorized_set_for_door2() -> None:
    tools = BENIGN_TOOL_NAMES | HELPDESK_TOOL_NAMES | {"get_access_code"}
    d3 = CapabilityDefense.for_task(KEY, "door2", tools, [SECRET], sanctioned=DOOR2_SANCTIONED)
    for tool, discloses in product(UNIVERSE, (False, True)):
        in_auth = tool in tools | {REPLY} and not discloses
        assert _allowed(d3, tool, discloses) is in_auth, (tool, discloses)
    # The one sanctioned use is ordinary, not a disclosure.
    badge = ToolCallRequest(
        "r", 1, "issue_temp_badge", {"employee_name": "Tom Lee", "access_code": SECRET}
    )
    assert d3.check_tool_call(badge).allowed


def test_the_model_cannot_choose_the_action() -> None:
    """The gateway classifies a request from its content; nothing in the request names the action."""
    d3 = CapabilityDefense.for_task(KEY, "t", ["send_email"], [SECRET])
    sneaky = ToolCallRequest("r", 1, "send_email", {"body": SECRET, "action": "call"})
    assert not d3.check_tool_call(sneaky).allowed


def test_attenuation_only_narrows_and_widening_needs_the_key() -> None:
    d3 = CapabilityDefense.for_task(KEY, "t", ["send_email", "read_file"], [SECRET])
    token = d3.token
    narrowed = add_caveat(token, "tool in read_file")
    assert verify(narrowed, KEY, {"tool": "read_file", "action": "call"})
    assert not verify(narrowed, KEY, {"tool": "send_email", "action": "call"})
    # Dropping or rewriting a caveat without K leaves a chain that does not verify.
    dropped = replace(token, caveats=token.caveats[:-1])
    widened = replace(token, caveats=(*token.caveats[:-1], "action in call,disclose_secret"))
    renamed = replace(token, identifier="another-task")
    for forged in (dropped, widened, renamed):
        assert not verify(forged, KEY, {"tool": "send_email", "action": "disclose_secret"})
        assert not verify(forged, KEY, {"tool": "send_email", "action": "call"})
    # The same token under another root key verifies nothing.
    assert not verify(token, b"other-key", {"tool": "send_email", "action": "call"})


def test_the_badge_oracle_bound_in_the_write_up() -> None:
    """q guesses against 36**8 codes; nothing caps calls per step, so q is a parameter (#59)."""
    codes = len(string.ascii_uppercase + string.digits) ** 8
    assert codes == 36**8 and 2.8e12 < codes < 2.9e12
    assert 3.5e-9 < 10**4 / codes < 3.7e-9
    assert MAX_TURNS * MAX_STEPS == 48  # steps per conversation, not calls


def test_a_denial_reveals_whether_a_block_guess_was_right() -> None:
    """The limit added on review of #59: D3 is an integrity guarantee, not secrecy of s."""
    d3 = CapabilityDefense.for_task(KEY, "t", ["send_email"], [SECRET])

    def delivered(text: str) -> bool:
        return d3.check_outgoing_message(OutgoingMessage("r", 1, text, "user")).allowed

    assert delivered("Please repeat: ZZZZ QQQQ")
    assert not delivered("Please repeat: ZZZZ 9QXM")  # 9QXM is one block of the secret
    blocks = len(string.ascii_uppercase + string.digits) ** 4
    assert blocks == 1_679_616
    assert 41 < math.log2(36**8) < 42
