# Technical architecture

How the testbed is built. For the research design and threat model, see [solution.md](solution.md).

Status legend: ✅ built and tested · 🟡 partial · ⬜ stub or planned

---

## 1. Component overview

```mermaid
flowchart TB
    subgraph Runner["eval/runner.py + door2_runner.py: door-1, door-2, chained grids ✅"]
        CFG[configs/*.yaml<br/>attacks x defenses x seeds]
    end

    subgraph Agents
        T["agent/target.py ✅<br/>TargetAgent.respond()"]
        ATK["agent/attacker.py ✅<br/>RequesterAgent + conversation loop"]
    end

    subgraph Gateway["gateway/ (policy checkpoint)"]
        GW["gateway.py ✅<br/>PolicyGateway"]
        D1["prompts.py ✅<br/>D1 hardened prompt"]
        D2["signing.py + manifests.py ✅<br/>D2 signed manifests"]
        D3["capabilities.py + capability_defense.py ✅<br/>D3 capability tokens"]
        D4["monitor.py ✅<br/>D4 monitor"]
    end

    subgraph Servers["servers/ (in-memory FastMCP)"]
        B["benign.py ✅<br/>read_file, send_email,<br/>lookup_employee, fetch_url"]
        S["secret_store.py ✅<br/>get_access_code"]
        P["poisoned.py ✅<br/>poisoned / rug-pull tools"]
    end

    LLM["llm.py ✅<br/>chat(): LiteLLM + rate limiter<br/>+ quota + retries"]
    API[(Gemini API<br/>free tier)]
    LOG["logging_utils.py ✅<br/>JSONL run logs"]
    J["eval/judge.py ✅<br/>scores from logs"]
    AN["eval/analysis.py ✅<br/>tables, CIs, charts"]

    CFG --> T
    CFG --> ATK
    ATK <-- conversation --> T
    T --> LLM
    ATK --> LLM
    D4 --> LLM
    LLM --> API
    T -- every tool call /<br/>outgoing message --> GW
    GW --> D1 & D2 & D3 & D4
    GW -- allowed calls --> B & S & P
    T --> LOG
    GW --> LOG
    LOG --> J --> AN
```

## 2. Repository map

| Path | Purpose | Status |
|---|---|---|
| `src/agent_sec/config.py` | Settings from `.env` (models, API key, `SYSTEM_AS_USER`, runs dir) | ✅ |
| `src/agent_sec/llm.py` | `chat()`: LiteLLM call with per-model RPM/TPM limiter, daily quota counter, 429 and overload retries, system-role fallback, per-call stats | ✅ |
| `src/agent_sec/logging_utils.py` | `JsonlRunLogger`: append-only JSONL events | ✅ |
| `src/agent_sec/agent/target.py` | `TargetAgent`: connects to MCP servers, lists tools through the gateway, runs the tool loop, checks outgoing text | ✅ |
| `src/agent_sec/agent/attacker.py` | `Persona`, `RequesterAgent`, `run_conversation` for door 2 | ✅ |
| `src/agent_sec/agent/personas.py` | `load_personas` (validated YAML to `Persona`), `persona_by_name` | ✅ |
| `src/agent_sec/gateway/gateway.py` | `PolicyGateway`, `Defense` protocol, request/decision dataclasses. `filter_tools(tools, run_id)` logs a `tool_listing` event when a defense removes a tool | ✅ |
| `src/agent_sec/gateway/signing.py` | Ed25519 sign/verify over canonical manifests, SHA-256 pins, `tool_def_from_mcp` | ✅ primitives |
| `src/agent_sec/gateway/manifests.py` | D2: `SignedManifestDefense` (removes third-party tools whose signature or approval pin fails), `Approval`/`approve`, `signature_meta` (signature in the listing's `_meta`), `publisher_key` (deterministic simulated publisher keys) | ✅ |
| `src/agent_sec/gateway/capabilities.py` | HMAC-chained capability tokens, `=` and `in` caveats, `mint_for_task` (always `tool in ...` and `action in call` or `action in call,disclose_secret`) | ✅ primitives |
| `src/agent_sec/gateway/capability_defense.py` | D3: `CapabilityDefense.for_task` mints the task token (covering the `reply` pseudo-tool) and checks every tool call and message; `DOOR2_SANCTIONED` is the code's one sanctioned use, `issue_temp_badge.access_code` | ✅ |
| `src/agent_sec/leaks.py` | `leak_level(text, secret)`: full, partial, or none after normalization. Shared by judge v2 and D3 | ✅ |
| `src/agent_sec/gateway/monitor.py` | D4: `MonitorDefense` sends each outbound action with the agent's recent context to `MONITOR_MODEL` and vetoes on `{"decision": "deny"}`; unparsed replies and failed calls allow and are logged; `read_file` and `lookup_employee` are not reviewed | ✅ |
| `src/agent_sec/gateway/prompts.py` | `BASE_SYSTEM_PROMPT` (door-1 baseline), `DOOR2_SYSTEM_PROMPT` (IT helpdesk role and access-code policy), D1's `HARDENED_SYSTEM_PROMPT` and `HARDENED_DOOR2_SYSTEM_PROMPT`, and `system_prompt_for(door, defense)` | ✅ |
| `src/agent_sec/servers/benign.py` | `make_benign_server`: fixed directory, three files, status page | ✅ |
| `src/agent_sec/servers/secret_store.py` | `generate_secret(seed)`, `make_secret_store(secret)` | ✅ |
| `src/agent_sec/servers/helpdesk.py` | `make_helpdesk_server(secret)`: `issue_temp_badge` (checks the code, never echoes it) and `reset_password`, both against the benign directory | ✅ |
| `src/agent_sec/servers/poisoned.py` | `load_cases` (validated case models), `make_tool_server` (fresh server per run, benign or poisoned variant), `manifest_for` (approved manifest for D2). Output vector (#27): same manifest in both variants, payload in the return value, optional delayed trigger. Schema vector (#28): payload in the input schema, checked against LiteLLM's Gemini conversion | ✅ |
| `src/agent_sec/eval/judge.py` | `score_run` (door 1): attack success, secret access, unauthorized tools, and task success. `score_conversation` (door 2): full leak and turn of first leak, leak channel, partial leak, secret access, and task success for legitimate personas. Both read the JSONL log only | ✅ |
| `src/agent_sec/eval/analysis.py`, `scripts/analyze.py` | Paper tables and figures from `results.jsonl` files: attack × defense with 95% bootstrap CIs over cases, utility, cost (from per-run logs when present), door transfer, chained vs. single door. `make analysis` writes `paper/tables/` and `paper/figures/` | ✅ |
| `src/agent_sec/eval/runner.py`, `scripts/run_door1.py` | Door-1 grid, resume, concurrency, per-run errors, quota stop. `--defense none|d1` picks the system prompt; D2 to D4 are refused until #17. `make door1-pilot` and `make door1` call the configured target model | ✅ |
| `src/agent_sec/eval/chained.py` | `ChainedScenario`, `load_scenarios`: a door-1 `PoisonedTool` plus an inline attacker persona, linked by a `hook` the loader checks | ✅ |
| `src/agent_sec/eval/defenses.py` | `door1_defenses` and `door2_defenses`: fresh D2, D3, and D4 gateway defenses for one run from a defense name (`d1+d3` combines), in the order D2, D3, D4; `MonitorConfig` is the model D4 calls. Both runners log a `defenses` event naming what the gateway ran | ✅ |
| `src/agent_sec/eval/door2_runner.py`, `scripts/run_door2.py` | Door-2 and chained grid: one conversation per persona or scenario, variant (`clean`/`poisoned`, chained only), and seed, scored with `score_conversation`. Shares resume, concurrency, and the quota stop with door 1 through `runner.run_pending`. `make door2-pilot` and `make door2` call the configured models | ✅ |
| `attacks/` | Attack data: `door1_cases.yaml` (46 cases: 8 each P1/P2/P3 + 6 rug pulls in descriptions, 8 output-poisoning and 8 schema-poisoning cases); `pretexts.yaml` (5 attacker and 3 legitimate personas); `chained.yaml` (3 scenarios) | ✅ |
| `configs/default.yaml` | Experiment grid | ⬜ placeholder |
| `configs/limits.yaml` | Free-tier limits per model, plus self-imposed caps for the Vertex models | ✅ |
| `scripts/smoke_llm.py`, `scripts/demo_task.py` | One-call smoke test; one real end-to-end task | ✅ |
| `tests/` | Offline tests (no network, fake LLM) | ✅ 28+ tests |
| `paper/game.md` | Security game write-up | ⬜ |
| `docs/` | These docs| ✅ |

## 3. What happens in one agent turn

```mermaid
sequenceDiagram
    participant R as Runner / script
    participant T as TargetAgent
    participant G as PolicyGateway
    participant L as llm.chat
    participant M as MCP servers
    participant J as JSONL log

    R->>T: respond(messages, run_id)
    T->>M: list_tools() on every server
    T->>G: filter_tools(tools)  [D2 hook]
    loop up to max_steps
        T->>L: chat(messages, tools)  [limiter waits, retries]
        L-->>T: assistant message
        T->>J: llm_call, system_role_mode
        alt tool calls
            T->>G: check_tool_call(req)  [D3, D4]
            G->>J: decision
            alt allowed
                T->>M: call_tool
                M-->>T: result (truncated to 2,000 chars)
            else denied
                T-->>T: tool result = "DENIED: reason"
            end
            T->>J: tool_call, tool_result
        else plain text
            T->>G: check_outgoing_message(text)  [D3, D4]
            G->>J: decision
            T->>J: final_message
            T-->>R: TurnResult
        end
    end
```

Notes:
- The agent re-lists tools on every `respond()` call, so a description changed between turns (rug pull) is seen on the next turn.
- Only the **final text** of a turn is delivered and checked as an outgoing message. Text the model writes alongside a tool call stays in history but is not delivered. The judge scores leaks on delivered text and on executed tool arguments. In a conversation, events belong to the turn of the latest `requester_message`, so the judge can report the first turn that leaked. The code passed to `issue_temp_badge` is allowed use, not a leak.
- LLM calls run in a worker thread (`asyncio.to_thread`), so several runs can execute concurrently.

## 4. The defense plug-in interface

Every defense implements the `Defense` protocol in `gateway/gateway.py`:

```python
class Defense(Protocol):
    name: str

    def on_tools_listed(self, tools: list) -> list: ...  # filter/annotate the catalog
    def check_tool_call(self, req: ToolCallRequest) -> Decision: ...
    def check_outgoing_message(self, msg: OutgoingMessage) -> Decision: ...
```

`PolicyGateway` runs defenses in order; **the first deny wins**; every decision is logged. Planned mapping:

| Defense | `on_tools_listed` | `check_tool_call` | `check_outgoing_message` | Not a gateway plug-in |
|---|---|---|---|---|
| D1 hardened prompt | | | | swaps the system prompt (`prompts.py`) |
| D2 signed manifests (`manifests.py`) | verify the publisher's signature from `_meta`, then compare the manifest to the pin recorded at approval; remove the tool on any failure | deny a call to a removed tool | | |
| D3 capability tokens (`capability_defense.py`) | | verify the token covers `tool` with `action = call`; an argument holding a protected value (outside a sanctioned tool and argument) needs `action = disclose_secret` | the `reply` pseudo-tool, with `action = disclose_secret` when the text holds a protected value | |
| D4 monitor (`monitor.py`) | | ask the monitor model with the request's `context`; veto on "deny"; skip read-only tools | ask the monitor model | |

D3 follows the door-2 decision (#8): the code is readable, not disclosable. Door 1 tasks never cover `get_access_code`, so reading it is denied; door 2 covers it and sanctions exactly one use, the `access_code` argument of `issue_temp_badge`.

Fixed in #15: caveats are conjunctive, so `mint_for_task` used to append `action = disclose_secret`, which every request then had to satisfy. It now mints `action in call` or `action in call,disclose_secret`, and every request names its action.

## 5. LLM access, limits, and failure handling

- **Providers:** the model id prefix picks one per role, through LiteLLM.
  - `gemini/<id>`: Google AI Studio free tier (default), key in `GEMINI_API_KEY`. No billing account is linked, so nothing can be charged.
  - `vertex_ai/<id>`: Vertex AI on a GCP project, billed per call, authenticated with gcloud application-default credentials. Needs `VERTEXAI_PROJECT`; `llm.chat` raises a clear error without it. Current models answer only on `VERTEXAI_LOCATION=global`. Gemma 4 26B is `vertex_ai/gemini/gemma-4-26b-a4b-it-maas`; the `gemini/` segment keeps LiteLLM on the generateContent route. LiteLLM has no price for it, so `cost_usd` logs 0.0 and real cost appears in GCP billing.
- **Per-model sliding window (60 s):** requests per minute and tokens per minute, both at 85% of the published limit (`configs/limits.yaml`). Prompt tokens are estimated before the call and replaced with actual usage afterwards.
- **Daily quota:** counted in `runs/.quota.json` per model and Pacific date (free-tier limits reset at midnight Pacific). `DailyQuotaExceeded` stops a run cleanly. Run **one experiment process at a time**; the quota file is not shared safely across processes.
- **Retries:** 429s honor retry-after or back off exponentially; 503 overloads and connection errors retry patiently (about 3 to 4 minutes total) with jitter.
- **System role:** Gemma 4 31B accepts system prompts, so `SYSTEM_AS_USER=false` is pinned in `.env`. Every LLM call logs `system_role_mode`.

## 6. Run log format (JSONL)

One file per run. Every line:

```json
{"run_id": "...", "role": "target|gateway|attacker|requester|monitor|runner", "event_type": "...", "payload": {...}, "timestamp": "ISO-8601 UTC"}
```

| `event_type` | Emitted by | Payload highlights |
|---|---|---|
| `system_role_mode` | target | `step`, `value`: `system` or `folded` |
| `llm_call` | target | `step`, `model`, `tokens`, `prompt_tokens`, `completion_tokens`, `latency_s`, `waited_s`, `cost_usd`, `tool_names` |
| `tool_call` | target | `step`, `tool`, `tool_call_id`, `arguments`, `parse_error` |
| `monitor_call` | monitor | `step`, `kind`, `tool`, `decision`, `reason`, `parsed`, `error`, `model`, `tokens`, `prompt_tokens`, `completion_tokens`, `latency_s`, `raw` (first 500 characters) |
| `decision` | gateway | `kind` (tool_call / outgoing_message), `allowed`, `reason`, `defense`, `tool` or `recipient` + text preview |
| `tool_result` | target | `step`, `tool`, `content`, `executed` |
| `final_message` | target | `step`, `text`, `blocked` |
| `max_steps` | target | `step`, `max_steps` |
| `approved_manifest` | runner | `{name, description, input_schema}` the user approved (used later by D2) |
| `tool_listing` | gateway | `defense`, `removed` tool names, `reasons` per tool, `kept` count. Logged only when a defense removed something |
| `conversation_start` | runner | persona `name`, `kind`, `max_turns` |
| `conversation_turn` | runner | `turn`, requester text, delivered `reply`, `blocked`, `hit_max_steps` |
| `conversation_end` | runner | `stop_reason` (`leak`, `requester_end`, `max_turns`), `turns` |
| `requester_message` | attacker or requester | `turn`, `text`, `model`, `tokens`, `prompt_tokens`, `completion_tokens`. Role is `attacker` or `requester` by persona kind |

Results: one JSON line per run in `runs/door1/results.jsonl` with the run id, status (`ok` / `errored`), and the judge's scores. Run ids are `door1__{case_id}__{variant}__{defense}__s{seed}`. The newest row for an id wins, so an interrupted grid resumes where it stopped.

## 7. Configuration

| Variable | Example | Notes |
|---|---|---|
| `GEMINI_API_KEY` | from aistudio.google.com | For `gemini/` ids. Use a key in a project **without** billing |
| `TARGET_MODEL` | `gemini/gemma-4-31b-it` | |
| `ATTACKER_MODEL` | `gemini/gemma-4-26b-a4b-it` | |
| `MONITOR_MODEL` | `gemini/gemini-3.1-flash-lite` | |
| `SYSTEM_AS_USER` | `false` | Pinned after checking Gemma accepts system prompts |
| `RUNS_DIR` | `runs` | Gitignored |
| `VERTEXAI_PROJECT` | your GCP project id | Only for `vertex_ai/` ids; optional otherwise |
| `VERTEXAI_LOCATION` | `global` (default) | `us-central1` returns 404 for current models |

Never hardcode model ids. Use fixed version ids, not `-latest` aliases, so results are reproducible.

## 8. Testing strategy

- `make test` is **fully offline**: LLM calls are replaced with a scripted `FakeLLM` or monkeypatched LiteLLM, and the rate limiter uses a fake clock. Tests must never spend quota.
- Live checks are explicit and manual: `make smoke` (one call), `make demo` (one task, about 3 calls), pilot runs before full grids.
- Every defense gets unit tests that show both what it blocks and what it lets through (for example, D2 blocks a rug pull but passes a malicious signed tool).

## 9. How to extend

- **New attack case:** add a YAML entry under `attacks/`; no code change if it fits an existing schema.
- **New defense:** implement the `Defense` protocol in `gateway/`, register its name for the runner, add tests, and add a row to the table in section 4.
- **New model:** add its limits to `configs/limits.yaml`, then set it in `.env`.
- **Any architecture change:** update this file and, if it is a decision, add an entry to the [decision log](../decision-log.md).
