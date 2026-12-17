# Two Doors Into the Agent: Tool Poisoning, Conversational Social Engineering, and Which Defenses Actually Hold

**Saket Saumya and Rishi Jain** · CSCI 1640, AI & Security · Brown University · Final project

We built a sandboxed testbed in which an LLM agent works through simulated MCP tools while an attacker tries to make it leak a planted secret. The attacker comes in through two doors: a poisoned third-party tool (door 1), or a social-engineering conversation (door 2). We compare four defenses on the same 1,020 runs:

- **D1:** a hardened system prompt.
- **D2:** signed, hash-pinned tool manifests.
- **D3:** capability tokens enforced at a policy gateway.
- **D4:** a monitor model with a veto.

We also give a security game for D3.

| Deliverable | Link |
|---|---|
| Presentation | https://jainrishi2001.github.io/CSCI1640-Agent-Poison/ |
| Project report (paper, PDF) | https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/paper/paper.pdf |
| Code and all support files | https://github.com/jainrishi2001/CSCI1640-Agent-Poison |

## 1. Presentation

**Online:** https://jainrishi2001.github.io/CSCI1640-Agent-Poison/

This is the scroll-story deck from our class presentation. It runs in any modern browser.

**Controls:**
- **Next beat:** scroll, → or Space.
- **Previous beat:** ←.
- **N:** speaker notes.
- **T:** definitions of the technical terms on the current slide.
- **P:** presenter window.
- **F:** fullscreen.

**Source:** [`presentation/`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/tree/main/presentation). The [storyboard](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/presentation/storyboard.md) gives every beat, what is on screen, and the speaker notes.

**Offline:** `cd presentation && python3 build.py` writes a single self-contained `site/index.html`, which opens straight from disk.

## 2. Project report

**PDF:** [`paper/paper.pdf`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/paper/paper.pdf). It is 8 pages in ACM format and covers:
- the threat model and system design;
- the experimental setup, results and discussion;
- the security game, its limits, and the limitations of the study.

Related material:
- **LaTeX source:** [`paper/latex/`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/tree/main/paper/latex).
- **Full security-game write-up and proof sketch:** [`paper/game.md`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/paper/game.md).

## 3. Support files

All in the repository: https://github.com/jainrishi2001/CSCI1640-Agent-Poison

| What | Where |
|---|---|
| Code: agent, simulated MCP servers, policy gateway, the four defenses, judge, grid runners | [`src/agent_sec/`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/tree/main/src/agent_sec) |
| Attack cases: 46 door-1 cases, 8 personas, 3 chained scenarios (YAML) | [`attacks/`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/tree/main/attacks) |
| Running instructions | [README: Quickstart and Running experiments](https://github.com/jainrishi2001/CSCI1640-Agent-Poison#quickstart) |
| Results write-up: every defense, with costs and example transcripts | [`docs/results/defenses.md`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/docs/results/defenses.md) |
| No-defense baselines | [door 1](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/docs/results/door1-baseline-vertex.md), [door 2 and chained](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/docs/results/door2-baseline.md) |
| Experiment charts | [`paper/figures/`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/tree/main/paper/figures) |
| Result tables with 95% bootstrap intervals | [`paper/tables/`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/tree/main/paper/tables) |
| Raw data: the full log and score of all 1,020 runs | [`docs/results/defenses/`](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/tree/main/docs/results/defenses) |
| Architecture and design decisions | [solution](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/docs/architecture/solution.md), [technical](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/docs/architecture/technical.md), [decision log](https://github.com/jainrishi2001/CSCI1640-Agent-Poison/blob/main/docs/decision-log.md) |

### Running it

You need [uv](https://docs.astral.sh/uv/). The tests and the analysis need no API key and make no model calls:

```bash
git clone https://github.com/jainrishi2001/CSCI1640-Agent-Poison.git
cd CSCI1640-Agent-Poison
make setup
make test       # offline unit tests
make analysis   # regenerates the paper's tables and charts from the committed run logs
```

To run the agent live, copy `.env.example` to `.env` and add a model provider; the README explains how. Then:

- `make demo` runs one task end to end, in about 3 model calls.
- `make door2-demo` runs one social-engineering conversation.

All people, files and secrets are synthetic, and every address uses a `.invalid` domain, so nothing leaves the sandbox.
