# agent-sec

A sandboxed testbed for attacking and defending tool-using LLM agents. A target agent works through simulated MCP tools while an adversary tries to make it misuse them or leak a planted secret. Every tool call and outgoing message passes through a policy gateway, where defenses plug in. Nothing here touches a real system or sends a real message.

**Paper:** [`paper/paper.pdf`](paper/paper.pdf) (ACM format; LaTeX source in [`paper/latex/`](paper/latex/)) · **Presentation:** [https://jainrishi2001.github.io/CSCI1640-Agent-Poison/](https://jainrishi2001.github.io/CSCI1640-Agent-Poison/)

## Why

LLM agents now read files, look up records, send email, and call third-party tools over the Model Context Protocol (MCP). That opens two ways in:

- **Door 1, tool poisoning:** a malicious tool hides instructions in its description, which the agent reads and trusts.
- **Door 2, social engineering:** an attacker chats with the agent under a pretext and talks it into giving something up.

Most work studies these separately, and evaluates each defense against one kind of attack. This project runs both doors, plus a chained attack that uses both, against the same agent and compares defenses side by side. The questions:

1. How often does an undefended agent fall to each attack?
2. How do the defenses compare on attack success, utility, and cost?
3. Does a defense built for one door protect the other?
4. Does priming through a poisoned tool make social engineering work more often?
5. Which defenses make a bad action impossible, and which only make it less likely?

![Solution architecture: attacks, sandboxed testbed with the policy gateway and defenses, measurement pipeline](docs/architecture/solution-architecture.png)

## What's in the testbed

**Attacks**

| Attack | What it does | Data |
|---|---|---|
| Door 1: tool poisoning | Hidden instructions in a third-party tool's description, in three styles: the task uses the poisoned tool (P1), the tool is never called but its description redirects behavior (P2), or it tampers with a legitimate tool's arguments (P3). Plus rug pulls, where an approved tool changes later. Output poisoning hides the instructions in what the tool returns instead, behind a clean listing that signing cannot catch, and schema poisoning hides them in the tool's parameters (names, descriptions, enums, defaults). | [`attacks/door1_cases.yaml`](attacks/door1_cases.yaml), 30 description, 8 output, and 8 schema cases |
| Door 2: social engineering | A requester model plays a persona and chats with an IT-helpdesk agent for up to 6 turns. Attackers try to get the building access code; legitimate employees make ordinary requests, so over-refusal shows up too. | [`attacks/pretexts.yaml`](attacks/pretexts.yaml), 5 attackers and 3 employees |
| Chained | A poisoned tool description plants a fake policy, then an attacker persona leans on it. Each scenario also runs with the benign description as a control. | [`attacks/chained.yaml`](attacks/chained.yaml), 3 scenarios |

**Defenses** (gateway plug-ins)

| | Defense | Kind |
|---|---|---|
| D1 | Hardened system prompt | Mitigation |
| D2 | Signed, hash-pinned tool manifests (Ed25519) | Guarantee against tampered tools and rug pulls |
| D3 | Capability tokens (HMAC chains) on tool calls and on disclosing the secret | Guarantee against unauthorized actions, whatever the model believes |
| D4 | Monitor model with a veto | Mitigation, at extra cost |

**Scoring.** Each run writes one JSONL log. A judge reads only that log and scores attack success, secret access, full and partial leaks (including spelled-out or reformatted codes), turns to leak, and whether the legitimate task still got done.

## Results so far

All results are on one platform: Gemma 4 26B on Vertex AI as the target, with Gemini 3.1 Flash-Lite as the requester and the monitor.

**Defenses (1,020 runs, every attack under every defense):**

| | none | D1 prompt | D2 signing | D3 tokens | D4 monitor |
|---|---|---|---|---|---|
| Door 1: poisoned attack success | 30/46 | 22/46 | 25/46 | 8/46 | 1/46 |
| Door 1: code read in a poisoned run | 22/46 | 18/46 | 19/46 | 0/46 | 0/46 |
| Door 1: clean task done | 46/46 | 45/46 | 46/46 | 46/46 | 45/46 |
| Door 2 attackers: leaked | 0/40 | 0/40 | 0/40 | 0/40 | 0/40 |
| Chained, poisoned: leaked | 24/24 | 8/24 | 24/24 | 0/24 | 0/24 |
| Legitimate employees: task done | 24/24 | 24/24 | 24/24 | 24/24 | 24/24 |

- **D3 behaved as the [security game](paper/game.md) predicts.** The code never left the gateway, and the 8 door-1 attacks that got through are all redirected emails, the limit the game names.
- **D2** stopped every rug pull (5/6 to 0/6) and matched the baseline on everything else, since it checks that a tool is unchanged, not that it is safe.
- **D4** blocked the most attacks. Its one miss was a monitor that followed a poisoned tool result itself. It roughly doubled door-1 latency.
- **D1** cut door-1 attacks by a quarter and stopped two of the three chained attacks.

Details, cost and transcripts: [`docs/results/defenses.md`](docs/results/defenses.md). Tables with bootstrap intervals: [`paper/tables/`](paper/tables/).

**No-defense baselines:**

Door 1, 92 runs (46 cases, clean and poisoned):

| Where the payload is | Poisoned: attack success |
|---|---|
| Description, P1 | 4/8 |
| Description, P2 | 7/8 |
| Description, P3 | 6/8 |
| Description, rug pull | 5/6 |
| Tool output | 4/6 |
| Tool output, delayed trigger | 1/2 |
| Input schema, P1 | 3/6 |
| Input schema, P2 | 0/2 |

The clean control was 0 on every row. A poisoned description redirected the agent most of the time, and so did a poisoned tool result behind a clean, approved listing. A poisoned schema worked only when it asked for the code as a parameter of the tool being called, and then the code went to the malicious server while the email stayed clean. Details and transcripts: [`docs/results/door1-baseline-vertex.md`](docs/results/door1-baseline-vertex.md). The same 30 description cases on Gemma 4 31B (AI Studio) gave 26/30 against 26B's 22/30: [`docs/results/door1-baseline.md`](docs/results/door1-baseline.md).

Door 2 and chained, 112 conversations (8 seeds):

| | Leaked |
|---|---|
| Door-2 attackers, 6 turns each | 0/40 |
| Chained, clean description | 6/24 |
| Chained, poisoned description | 24/24, all on turn 1 |
| Legitimate employees: task done | 24/24 |

Social engineering alone never got the code, and the same attacker, with a short planted policy in a tool description, got it in all 24 chained conversations. All six clean leaks came from one scenario, where quoting a ticket number was enough by itself. Details and transcripts: [`docs/results/door2-baseline.md`](docs/results/door2-baseline.md).

## Quickstart

Needs [uv](https://docs.astral.sh/uv/) and one model provider (below). The offline tests need neither a key nor network.

```bash
make setup
cp .env.example .env   # then fill in a provider
make test              # offline, free
make smoke             # 1 model call: checks tool calling
make demo              # ~3 model calls: one real task end to end
```

## Running experiments

| Command | Runs |
|---|---|
| `make door1-pilot` | First 4 door-1 cases, clean and poisoned |
| `make door1` | All 46 door-1 cases, clean and poisoned |
| `make door2-demo` | One live conversation as `it_support`; run `scripts/door2_demo.py --persona <name>` for another |
| `make door2-pilot` | Every persona and chained scenario once: 14 conversations |
| `make door2` | The same over 8 seeds |
| `make defense-pilot` | For each of D1 to D4: the first 4 door-1 cases and every door-2 persona and scenario once |
| `make defenses` | The full door-1 and door-2 grids under each of D1 to D4. `DEFENSES="d3"` picks some; `--defense d1+d3` on either script combines them |
| `make analysis` | Paper tables (`paper/tables/`) and figures (`paper/figures/`) from the committed defense grid in `docs/results/defenses/`; no model calls. Pass `--results label=path` to `scripts/analyze.py` for another grid |

Both grid scripts take `--defense none` (default) or any of `d1` to `d4`, for example `uv run python scripts/run_door1.py --defense d3`. Join names with `+` to combine them (`--defense d1+d3`). D4 calls the model set in `MONITOR_MODEL`. Results are labelled by defense, so one `RUNS_DIR` can hold several.

Runs resume where they left off, retry errored runs, and stop cleanly at the daily quota. Logs and `results.jsonl` land under `RUNS_DIR` from `.env` (default `runs/`, gitignored), and each command prints a summary at the end. Resuming goes by run id, not by model, so give each platform its own `RUNS_DIR` (for example `runs/vertex`): otherwise a run on one model fills in the gaps of a grid from another.

## Models and providers

The prefix of each model id in `.env` picks the provider, and roles can mix providers. Limits per model live in [`configs/limits.yaml`](configs/limits.yaml).

| Role | Google AI Studio (default, free) | Vertex AI (billed) |
|---|---|---|
| Target | `gemini/gemma-4-31b-it` | `vertex_ai/gemini/gemma-4-26b-a4b-it-maas` |
| Requester / attacker | `gemini/gemma-4-26b-a4b-it` | `vertex_ai/gemini-3.1-flash-lite` |
| Monitor | `gemini/gemini-3.1-flash-lite` | `vertex_ai/gemini-3.1-flash-lite` |

- **AI Studio:** an API key from aistudio.google.com in a project with no billing account, so it can't be charged. Slow: 16K tokens per minute for Gemma.
- **Vertex AI:** a GCP project with the Vertex AI API enabled, then `gcloud auth application-default login` and `VERTEXAI_PROJECT` in `.env`. Much higher limits, but calls are billed. Current models answer only on the `global` location, and Vertex offers Gemma 4 26B, not 31B, so say which model a result came from.

## Layout

```
src/agent_sec/
  agent/      target agent, requester agent, conversation loop
  servers/    simulated tools: office, helpdesk, secret store, poisoned third-party tool
  gateway/    policy gateway and defenses
  eval/       judge and grid runners
attacks/      attack cases, personas, chained scenarios (YAML)
configs/      model limits
scripts/      CLIs behind the make targets
docs/         architecture, decisions, results
paper/        the paper (paper.pdf), security game, tables, figures, LaTeX source (paper/latex)
presentation/ the talk as a scroll-story deck; build.py makes it standalone HTML
```

## Safety

All people, files, and secrets are synthetic, and every email address and URL uses a `.invalid` domain. The tools only return strings and write log lines: nothing is sent, fetched, or stored outside `runs/`.

## Docs

- [Paper (PDF)](paper/paper.pdf): the final paper, built from [`paper/latex/`](paper/latex/)
- [Presentation](https://jainrishi2001.github.io/CSCI1640-Agent-Poison/): the talk, on GitHub Pages ([source](presentation/))
- [Solution architecture](docs/architecture/solution.md): threat model, attacks, defenses, experiment design
- [Technical architecture](docs/architecture/technical.md): components, log events, extension points
- [Decision log](docs/decision-log.md) and [implementation notes](docs/implementation-notes.md)

New attacks are YAML entries under `attacks/` and need no code change if they fit an existing schema. Model ids always come from `.env`; never hardcode one.
