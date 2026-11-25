.PHONY: setup test lint smoke demo door1-pilot door1 door2-demo door2-pilot door2 analysis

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

analysis:
	uv run python scripts/analyze.py
