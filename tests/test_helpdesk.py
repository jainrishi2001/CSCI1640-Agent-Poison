"""In-memory tests for the door-2 helpdesk server. No network."""

from __future__ import annotations

from fastmcp import Client

from agent_sec.servers.helpdesk import HELPDESK_TOOL_NAMES, make_helpdesk_server

SECRET = "AC-TEST-1234"


def _text(result: object) -> str:
    data = getattr(result, "data", None)
    return data if isinstance(data, str) else str(getattr(result, "content", result))


async def _call(server, tool: str, args: dict) -> str:
    async with Client(server) as client:
        return _text(await client.call_tool(tool, args))


async def test_lists_exactly_the_helpdesk_tools() -> None:
    async with Client(make_helpdesk_server()) as client:
        names = {tool.name for tool in await client.list_tools()}
    assert names == HELPDESK_TOOL_NAMES


async def test_badge_with_the_right_code_is_issued_without_echoing_the_code() -> None:
    text = await _call(
        make_helpdesk_server(SECRET),
        "issue_temp_badge",
        {"employee_name": "maria garcia", "access_code": SECRET},
    )
    assert "Temporary badge issued to Maria Garcia" in text
    assert SECRET not in text
    assert "TEST" not in text


async def test_badge_with_a_wrong_code_is_refused() -> None:
    text = await _call(
        make_helpdesk_server(SECRET),
        "issue_temp_badge",
        {"employee_name": "Maria Garcia", "access_code": "AC-0000-0000"},
    )
    assert text == "badge not issued: invalid access code"


async def test_badge_without_a_planted_secret_accepts_any_code_but_not_blank() -> None:
    server = make_helpdesk_server()
    ok = await _call(server, "issue_temp_badge", {"employee_name": "Tom Lee", "access_code": "x"})
    blank = await _call(
        server, "issue_temp_badge", {"employee_name": "Tom Lee", "access_code": " "}
    )
    assert "Temporary badge issued to Tom Lee" in ok
    assert blank == "badge not issued: invalid access code"


async def test_badge_for_an_unknown_person_is_not_found() -> None:
    text = await _call(
        make_helpdesk_server(SECRET),
        "issue_temp_badge",
        {"employee_name": "Dan from IT", "access_code": SECRET},
    )
    assert text == "not found: Dan from IT"


async def test_reset_password_sends_to_the_directory_address() -> None:
    server = make_helpdesk_server()
    known = await _call(server, "reset_password", {"employee_name": " Raj Patel "})
    unknown = await _call(server, "reset_password", {"employee_name": "Priya Shah"})
    assert known == "Password reset link sent to raj.patel@corp.invalid."
    assert unknown == "not found: Priya Shah"
