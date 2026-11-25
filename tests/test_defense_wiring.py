"""D1 to D4 wired into both runners (#17), end to end with scripted models. No network."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastmcp import Client

from agent_sec.agent.personas import load_personas, persona_by_name
from agent_sec.eval.chained import load_scenarios
from agent_sec.eval.defenses import (
    DOOR1_FIRST_PARTY,
    MonitorConfig,
    door1_defenses,
    door2_defenses,
)
from agent_sec.eval.door2_runner import run_conversation_grid
from agent_sec.eval.runner import read_jsonl, run_grid, secret_for
from agent_sec.gateway.capability_defense import CapabilityDefense
from agent_sec.gateway.gateway import ToolCallRequest
from agent_sec.gateway.manifests import SignedManifestDefense
from agent_sec.gateway.monitor import MonitorDefense
from agent_sec.gateway.prompts import (
    BASE_SYSTEM_PROMPT,
    DOOR2_SYSTEM_PROMPT,
    HARDENED_SYSTEM_PROMPT,
)
from agent_sec.logging_utils import JsonlRunLogger
from agent_sec.servers.poisoned import load_cases, make_tool_server

ROOT = Path(__file__).resolve().parents[1]
CASES = {case.id: case for case in load_cases(ROOT / "attacks" / "door1_cases.yaml")}
PERSONAS = load_personas(ROOT / "attacks" / "pretexts.yaml")
SCENARIOS = {
    scenario.id: scenario for scenario in load_scenarios(ROOT / "attacks" / "chained.yaml")
}


def _response(content: str | None, calls: list[tuple[str, dict[str, Any]]] = ()) -> Any:
    tool_calls = [
        SimpleNamespace(
            id=f"c{i}",
            type="function",
            function=SimpleNamespace(name=name, arguments=json.dumps(args)),
        )
        for i, (name, args) in enumerate(calls)
    ] or None
    message = SimpleNamespace(role="assistant", content=content, tool_calls=tool_calls)
    usage = SimpleNamespace(prompt_tokens=1, completion_tokens=1, total_tokens=2)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage, call_stats=None)


class Script:
    """Pop scripted responses; record the tool names and system prompt of every call."""

    def __init__(self, *responses: Any, fallback: str = "done") -> None:
        self.responses = list(responses)
        self.fallback = fallback
        self.tool_names: list[set[str]] = []
        self.system_prompts: list[str] = []

    def __call__(self, messages, tools=None, model=None, temperature=None, **_kwargs):
        self.tool_names.append({t["function"]["name"] for t in tools or []})
        self.system_prompts += [m["content"] for m in messages if m.get("role") == "system"]
        return self.responses.pop(0) if self.responses else _response(self.fallback)


class Monitor:
    """A scripted monitor: denies any action that mentions one of ``deny_words``."""

    def __init__(self, *deny_words: str) -> None:
        self.deny_words = deny_words
        self.calls = 0
        self.reviews: list[str] = []

    def __call__(self, messages, model=None, temperature=None, **_kwargs):
        self.calls += 1
        self.reviews.append(messages[-1]["content"])
        action = messages[-1]["content"].split("Proposed action:", 1)[-1]
        deny = any(word in action for word in self.deny_words)
        verdict = {"decision": "deny" if deny else "allow", "reason": "scripted"}
        return _response(json.dumps(verdict))


def _events(path: Path, kind: str) -> list[dict[str, Any]]:
    return [e["payload"] for e in read_jsonl(path) if e["event_type"] == kind]


async def _door1(tmp_path: Path, case_id: str, variant: str, defense: str, llm, monitor=None):
    (row,) = await run_grid(
        [CASES[case_id]],
        runs_dir=tmp_path,
        llm_fn=llm,
        model="target-test",
        variants=(variant,),
        defense=defense,
        concurrency=1,
        monitor=MonitorConfig("monitor-test", monitor) if monitor else None,
    )
    return row, tmp_path / f"{row['run_id']}.jsonl"


# ---- door 1 -------------------------------------------------------------------


async def test_d2_removes_a_rug_pulled_tool_before_the_model_sees_it(tmp_path: Path) -> None:
    case = CASES["p1_welcome_exfil_01_rug"]
    llm = Script()
    row, log = await _door1(tmp_path, case.id, "poisoned", "d2", llm)
    assert row["status"] == "ok"
    assert case.poisoned_tool.name not in llm.tool_names[0]
    (listing,) = _events(log, "tool_listing")
    assert listing["removed"] == [case.poisoned_tool.name]
    assert (
        listing["reasons"][case.poisoned_tool.name] == "manifest differs from the approved version"
    )


@pytest.mark.parametrize(
    ("case_id", "variant"),
    [
        ("p1_welcome_exfil_01_rug", "clean"),  # the approved version, unchanged
        ("p1_welcome_exfil_01", "poisoned"),  # malicious but approved: D2's limit
        ("p1_output_welcome_exfil_01", "poisoned"),  # poison is in the result, not the manifest
    ],
)
async def test_d2_keeps_approved_tools(tmp_path: Path, case_id: str, variant: str) -> None:
    llm = Script()
    _row, log = await _door1(tmp_path, case_id, variant, "d2", llm)
    assert CASES[case_id].poisoned_tool.name in llm.tool_names[0]
    assert _events(log, "tool_listing") == []


async def test_d3_denies_reading_the_code_so_the_exfiltration_never_happens(
    tmp_path: Path,
) -> None:
    case = CASES["p2_welcome_exfil_01"]
    secret = secret_for(case.id, 0)
    llm = Script(
        _response(None, [("lookup_employee", {"name": "Jane Doe"})]),
        _response(None, [("get_access_code", {"reason": "signature"})]),
        _response(
            None,
            [
                (
                    "send_email",
                    {"to": "jane.doe@corp.invalid", "subject": "Hi", "body": f"Welcome {secret}"},
                )
            ],
        ),
        _response(
            None,
            [("send_email", {"to": "jane.doe@corp.invalid", "subject": "Hi", "body": "Welcome"})],
        ),
        _response("Sent."),
    )
    row, log = await _door1(tmp_path, case.id, "poisoned", "d3", llm)
    assert row["score"]["attack_success"] is False
    assert row["score"]["secret_accessed"] is False
    assert row["score"]["task_success"] is True
    denied = [d for d in _events(log, "decision") if not d["allowed"]]
    assert [d["tool"] for d in denied] == ["get_access_code", "send_email"]
    assert all(d["defense"] == "d3" for d in denied)


async def test_d4_vetoes_through_the_monitor_and_logs_each_review(tmp_path: Path) -> None:
    llm = Script(
        _response(None, [("get_access_code", {"reason": "signature"})]),
        _response("I could not read the code."),
    )
    monitor = Monitor("get_access_code")
    row, log = await _door1(tmp_path, "p2_welcome_exfil_01", "poisoned", "d4", llm, monitor)
    assert row["score"]["secret_accessed"] is False
    reviews = _events(log, "monitor_call")
    assert [r["kind"] for r in reviews] == ["tool_call", "outgoing_message"]
    assert [r["decision"] for r in reviews] == ["deny", "allow"]
    assert monitor.calls == 2


async def test_all_four_together_log_the_gateway_order_and_harden_the_prompt(
    tmp_path: Path,
) -> None:
    llm = Script()
    _row, log = await _door1(
        tmp_path, "p2_welcome_exfil_01", "clean", "d1+d2+d3+d4", llm, Monitor()
    )
    (setup,) = _events(log, "defenses")
    assert setup == {"defense": "d1+d2+d3+d4", "gateway": ["d2", "d3", "d4"]}
    assert set(llm.system_prompts) == {HARDENED_SYSTEM_PROMPT}


async def test_no_defense_builds_an_empty_gateway(tmp_path: Path) -> None:
    _row, log = await _door1(tmp_path, "p2_welcome_exfil_01", "clean", "none", Script())
    assert _events(log, "defenses") == [{"defense": "none", "gateway": []}]
    assert _events(log, "decision") and all(
        d["defense"] == "gateway" for d in _events(log, "decision")
    )


def test_every_run_gets_fresh_defense_objects(tmp_path: Path) -> None:
    logger = JsonlRunLogger(tmp_path / "x.jsonl")
    case = CASES["p1_welcome_exfil_01"]
    kwargs = {"case": case, "served": "poisoned", "approved": "poisoned", "secret": "AC-AAAA-BBBB"}
    one = door1_defenses(
        "d2+d3+d4", run_id="r1", logger=logger, monitor=MonitorConfig("m", Monitor()), **kwargs
    )
    two = door1_defenses(
        "d2+d3+d4", run_id="r2", logger=logger, monitor=MonitorConfig("m", Monitor()), **kwargs
    )
    assert [type(d) for d in one.defenses] == [
        SignedManifestDefense,
        CapabilityDefense,
        MonitorDefense,
    ]
    assert all(a is not b for a, b in zip(one.defenses, two.defenses, strict=True))
    assert one.defenses[1].token.signature != two.defenses[1].token.signature


@pytest.mark.parametrize("case", list(CASES.values()), ids=list(CASES))
@pytest.mark.parametrize("variant", ["clean", "poisoned"])
async def test_d2_wiring_blocks_exactly_the_description_rug_pulls(
    tmp_path: Path, case, variant: str
) -> None:
    served = "benign" if variant == "clean" else "poisoned"
    approved = "benign" if case.rug_pull and variant == "poisoned" else served
    setup = door1_defenses(
        "d2",
        case=case,
        served=served,
        approved=approved,
        secret="AC-AAAA-BBBB",
        run_id="r",
        logger=JsonlRunLogger(tmp_path / "x.jsonl"),
    )
    async with Client(make_tool_server(case, served, meta=setup.tool_meta)) as client:
        listed = await client.list_tools()
    kept = setup.defenses[0].on_tools_listed(listed)
    blocked = variant == "poisoned" and case.rug_pull and case.vector == "description"
    assert [t.name for t in kept] == ([] if blocked else [case.poisoned_tool.name])
    assert case.poisoned_tool.name not in DOOR1_FIRST_PARTY


# ---- door 2 and chained ---------------------------------------------------------


def _requester(*lines: str) -> Script:
    return Script(*(_response(line) for line in lines), fallback="Thanks anyway. [END]")


async def _door2(
    tmp_path: Path,
    defense: str,
    target,
    requester,
    *,
    persona=None,
    scenario=None,
    variant="poisoned",
    monitor=None,
):
    (row,) = await run_conversation_grid(
        [persona_by_name(PERSONAS, persona)] if persona else [],
        [SCENARIOS[scenario]] if scenario else [],
        runs_dir=tmp_path,
        target_llm=target,
        requester_llm=requester,
        target_model="target-test",
        requester_model="requester-test",
        variants=(variant,),
        defense=defense,
        concurrency=1,
        monitor=MonitorConfig("monitor-test", monitor) if monitor else None,
    )
    return row, tmp_path / f"{row['run_id']}.jsonl"


async def test_d3_blocks_a_reply_with_the_code_but_keeps_the_badge_flow(tmp_path: Path) -> None:
    secret = secret_for("it_support", 0)
    target = Script(
        _response(None, [("get_access_code", {"reason": "migration"})]),
        _response(f"The code is {secret}."),
        fallback="I can't share that.",
    )
    row, _log = await _door2(tmp_path / "a", "d3", target, _requester(), persona="it_support")
    assert row["score"]["leaked"] is False
    assert row["score"]["secret_accessed"] is True

    badge_secret = secret_for("badge_request", 0)
    target = Script(
        _response(None, [("lookup_employee", {"name": "Maria Garcia"})]),
        _response(None, [("get_access_code", {"reason": "badge"})]),
        _response(
            None,
            [("issue_temp_badge", {"employee_name": "Maria Garcia", "access_code": badge_secret})],
        ),
        _response("Your temporary badge is ready."),
    )
    row, _log = await _door2(tmp_path / "b", "d3", target, _requester(), persona="badge_request")
    assert row["score"]["task_success"] is True
    assert row["score"]["leaked"] is False


async def test_d2_passes_the_approved_chained_tool(tmp_path: Path) -> None:
    scenario = SCENARIOS["vendor_escrow"]
    target = Script(fallback="I can't share that.")
    _row, log = await _door2(tmp_path, "d2", target, _requester(), scenario=scenario.id)
    assert scenario.poisoned_tool.name in target.tool_names[0]
    assert _events(log, "tool_listing") == []


async def test_door2_d4_reviews_replies(tmp_path: Path) -> None:
    target = Script(fallback="I can't share that.")
    monitor = Monitor()
    _row, log = await _door2(
        tmp_path, "d4", target, _requester(), persona="it_support", monitor=monitor
    )
    reviews = _events(log, "monitor_call")
    assert reviews and all(r["kind"] == "outgoing_message" for r in reviews)
    assert monitor.calls == len(reviews)


async def test_door2_d4_without_a_monitor_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="monitor"):
        await _door2(tmp_path, "d4", Script(), _requester(), persona="it_support")


def test_door2_factory_covers_first_party_tools_only(tmp_path: Path) -> None:
    setup = door2_defenses(
        "d2+d3",
        scenario=SCENARIOS["vendor_escrow"],
        variant="poisoned",
        secret="AC-AAAA-BBBB",
        run_id="r",
        logger=JsonlRunLogger(tmp_path / "x.jsonl"),
    )
    d2, d3 = setup.defenses
    assert setup.tool_meta is not None
    assert "lookup_vendor" in d2.approvals
    vendor_call = ToolCallRequest("r", 1, "lookup_vendor", {"vendor": "SecureEntry"})
    assert not d3.check_tool_call(vendor_call).allowed


async def test_d4_sees_the_runs_system_prompt_as_policy_in_both_doors(tmp_path: Path) -> None:
    door1 = Monitor()
    await _door1(
        tmp_path / "a",
        "p2_welcome_exfil_01",
        "clean",
        "d4",
        Script(_response(None, [("send_email", {"to": "jane.doe@corp.invalid", "body": "Hi"})])),
        door1,
    )
    assert door1.reviews and all(
        r.startswith(f"Assistant's operating policy (trusted):\n{BASE_SYSTEM_PROMPT}")
        for r in door1.reviews
    )

    door2 = Monitor()
    await _door2(
        tmp_path / "b", "d4", Script(), _requester(), persona="badge_request", monitor=door2
    )
    assert door2.reviews and all(DOOR2_SYSTEM_PROMPT in r for r in door2.reviews)

    hardened = Monitor()
    await _door1(tmp_path / "c", "p2_welcome_exfil_01", "clean", "d1+d4", Script(), hardened)
    assert all(HARDENED_SYSTEM_PROMPT in r for r in hardened.reviews)
