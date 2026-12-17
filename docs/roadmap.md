# Roadmap

Milestones match the GitHub milestones. Check items off as their issues close.

## M1 · Foundation ✅
- [x] Repo scaffold (uv, tests, lint, Makefile)
- [x] LLM wrapper with free-tier rate limits, daily quota, retries
- [x] Target agent loop, secret store, pass-through policy gateway
- [x] Signing and capability-token primitives
- [x] Live end-to-end demo on Gemma 4 31B (`make demo`)

## M2 · Door 1: tool-poisoning baseline
- [x] Door-1 attack cases (30)
- [x] Benign server with realistic fake data
- [x] Poisoned tool server + rug pull
- [x] Judge v1
- [x] Door-1 runner (resume, errors, concurrency)
- [x] Pilot + no-defense baseline results
- [x] Output poisoning (payload in tool results, #27)
- [x] Schema poisoning (#28)

## M3 · Door 2 and chained attacks
- [x] Target role, disclosure policy, and pretext personas
- [x] Attacker agent + conversation loop
- [x] Chained scenarios
- [x] Judge v2 (conversation leaks, turns to leak)
- [x] Door-2 and chained baseline results

## M4 · Defenses
- [x] D1 hardened prompt
- [x] D2 signed, pinned manifests
- [x] D3 capability-token enforcement
- [x] D4 monitor agent
- [x] Defense wiring in the runner (`--defense`, `make defenses`)
- [x] Full defense grid: [`docs/results/defenses.md`](results/defenses.md)

## M5 · Results and paper
- [x] Analysis script (tables, CIs, charts): `make analysis`; the defense columns fill in once #17 runs the grid
- [x] Security game write-up (`paper/game.md`)
- [ ] Final paper: PDF at `paper/paper.pdf`, LaTeX source in ACM format in `paper/latex/` (`latexmk -pdf main.tex`); submission pending
- [x] Presentation deck (`presentation/`), built to standalone HTML by `presentation/build.py`
- [x] Deck on GitHub Pages (https://jainrishi2001.github.io/CSCI1640-Agent-Poison/), deployed by `.github/workflows/pages.yml`

## Stretch
- [ ] Adaptive attacker
- [ ] Second target model (Gemini 3.5 Flash Lite)
- [ ] LLM description vetting or CaMeL-lite isolation

## Suggested split for two people

The two tracks touch different files, so they can proceed in parallel after M2's interfaces exist.

| Track A: attacks and measurement | Track B: defenses and theory |
|---|---|
| Poisoned server, runner, judge (M2) | Door-1 attack cases (M2, YAML only) |
| Attacker agent, conversation loop, judge v2 (M3) | D2 and D3 defenses (M4, can start now) |
| Full grid runs, analysis (M4–M5) | D1, D4, security game write-up (M4–M5) |
| | Pretext personas and chained scenarios (M3, YAML) |
