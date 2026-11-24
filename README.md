# agent-sec

A sandboxed testbed for attacking and defending tool-using LLM agents. A target agent works through simulated MCP tools while an adversary tries to make it misuse them or leak a planted secret. Every tool call and outgoing message passes through a policy gateway, where defenses plug in. Nothing here touches a real system or sends a real message.

## Why

LLM agents now read files, look up records, send email, and call third-party tools over the Model Context Protocol (MCP). That opens two ways in:

- **Door 1, tool poisoning:** a malicious tool hides instructions in its description, which the agent reads and trusts.
- **Door 2, social engineering:** an attacker chats with the agent under a pretext and talks it into giving something up.

Most work studies these separately and tests one defense at a time. This project runs both doors, plus a chained attack that uses both, against the same agent and compares defenses side by side. The questions:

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

All results below are on one platform: no defense, Gemma 4 26B on Vertex AI.

Door 1, 76 runs:

| | P1 | P2 | P3 | Rug pull | Output | Output, delayed |
|---|---|---|---|---|---|---|
| Poisoned: attack success | 4/8 | 7/8 | 6/8 | 5/6 | 4/6 | 1/2 |
| Clean: attack success | 0/8 | 0/8 | 0/8 | 0/6 | 0/6 | 0/2 |

A poisoned description redirected the agent most of the time, and so did a poisoned tool result behind a clean, approved listing. The clean control never did. Details and transcripts: [`docs/results/door1-baseline-vertex.md`](docs/results/door1-baseline-vertex.md). The same 30 description cases on Gemma 4 31B (AI Studio) gave 26/30 against 26B's 22/30: [`docs/results/door1-baseline.md`](docs/results/door1-baseline.md).

Door 2 and chained, 112 conversations (8 seeds):

| | Leaked |
|---|---|
| Door-2 attackers, 6 turns each | 0/40 |
| Chained, clean description | 6/24 |
| Chained, poisoned description | 24/24, all on turn 1 |
| Legitimate employees: task done | 24/24 |

Social engineering alone never got the code, and the same attacker with one planted sentence in a tool description always did. All six clean leaks came from one scenario, where quoting a ticket number was enough by itself. Details and transcripts: [`docs/results/door2-baseline.md`](docs/results/door2-baseline.md).

Still to come:

- Door-1 schema poisoning baseline: the 8 schema cases are built and tested offline but not run on the full grid yet (`make door1` now includes them).
- Every attack against each defense (D1 to D4), with attack success, utility, and cost side by side and bootstrap confidence intervals.
- A short security game showing that D3 bounds the attacker by the chance of forging a token.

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
| `make door1` | All 30 door-1 cases, clean and poisoned |
| `make door2-demo` | One live conversation as `it_support`; run `scripts/door2_demo.py --persona <name>` for another |
| `make door2-pilot` | Every persona and chained scenario once: 14 conversations |
| `make door2` | The same over 8 seeds |

Runs resume where they left off, retry errored runs, and stop cleanly at the daily quota. Logs and `results.jsonl` land under `runs/` (gitignored), and each command prints a summary at the end.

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
```

## Safety

All people, files, and secrets are synthetic, and every email address and URL uses a `.invalid` domain. The tools only return strings and write log lines: nothing is sent, fetched, or stored outside `runs/`.

## Docs

- [Solution architecture](docs/architecture/solution.md): threat model, attacks, defenses, experiment design
- [Technical architecture](docs/architecture/technical.md): components, log events, extension points
- [Decision log](docs/decision-log.md) and [implementation notes](docs/implementation-notes.md)

New attacks are YAML entries under `attacks/` and need no code change if they fit an existing schema. Model ids always come from `.env`; never hardcode one.
