.PHONY: setup test lint smoke demo door1-pilot door1 door2-demo door2-pilot door2 defense-pilot defenses analysis

setup:
	uv sync

test:
	uv run pytest -q

lint:
	uv run ruff check . && uv run ruff format --check .

smoke:
	uv run python scripts/smoke_llm.py

demo:
	uv run python scripts/demo_task.py

door1-pilot:
	uv run python scripts/run_door1.py --limit 4 --variants clean,poisoned --concurrency 1

door1:
	uv run python scripts/run_door1.py --concurrency 2

door2-demo:
	uv run python scripts/door2_demo.py

door2-pilot:
	uv run python scripts/run_door2.py --seeds 0 --concurrency 1

door2:
	uv run python scripts/run_door2.py --seeds 0,1,2,3,4,5,6,7 --concurrency 2

# D1 to D4, one at a time. Results go next to the no-defense runs in RUNS_DIR,
# and a rerun resumes. The pilot is part of the grid, so it is not run twice.
DEFENSES ?= d1 d2 d3 d4

defense-pilot:
	set -e; for d in $(DEFENSES); do \
		uv run python scripts/run_door1.py --defense $$d --limit 4 --concurrency 4; \
		uv run python scripts/run_door2.py --defense $$d --seeds 0 --concurrency 4; \
	done

defenses:
	set -e; for d in $(DEFENSES); do \
		uv run python scripts/run_door1.py --defense $$d --concurrency 4; \
		uv run python scripts/run_door2.py --defense $$d --seeds 0,1,2,3,4,5,6,7 --concurrency 4; \
	done

analysis:
	uv run python scripts/analyze.py
