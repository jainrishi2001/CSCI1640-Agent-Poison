"""Regenerate the paper's tables and figures from results files (#18).

Usage: ``uv run python scripts/analyze.py`` (or ``make analysis``). By default it
reads the committed no-defense baselines; pass ``--results label=path`` (more
than once) to read other grids, for example the full defense grid from #17::

    uv run python scripts/analyze.py --results vertex=runs/vertex/door1 \\
        --results vertex=runs/vertex/door2

Each path is a ``results.jsonl`` or the folder holding it. Per-run logs next to
it (or in its ``logs/`` folder) feed the cost table when present. Writes
``paper/tables/*.md|csv`` and ``paper/figures/*.png|pdf``. No model calls.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agent_sec.eval.analysis import load_rows, write_outputs

DEFAULT_RESULTS = ("vertex=docs/results/defenses/door1", "vertex=docs/results/defenses/door2")


def _source(text: str) -> tuple[str, Path]:
    label, sep, path = text.partition("=")
    if not sep or not label or not path:
        raise argparse.ArgumentTypeError(f"expected label=path, got {text!r}")
    return label, Path(path)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Regenerate the paper's tables and figures.")
    parser.add_argument("--results", type=_source, action="append", default=None)
    parser.add_argument("--figures", type=Path, default=Path("paper/figures"))
    parser.add_argument("--tables", type=Path, default=Path("paper/tables"))
    parser.add_argument("--seed", type=int, default=0, help="Bootstrap seed.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sources = args.results or [_source(text) for text in DEFAULT_RESULTS]
    missing = [str(path) for _, path in sources if not path.exists()]
    if missing:
        print(f"no results at {missing}", file=sys.stderr)
        return 1
    rows = load_rows(sources)
    labels = {label for label, _ in sources}
    if len(labels) > 1:
        # Different platforms must not pool: keep each label's defenses apart.
        for row in rows:
            row["defense"] = f"{row['source']}:{row['defense']}"
    written = write_outputs(
        rows,
        figures=args.figures,
        tables=args.tables,
        log_dirs=[path if path.is_dir() else path.parent for _, path in sources],
        seed=args.seed,
    )
    print(f"{len(rows)} runs from {len(sources)} source(s); wrote {len(written)} files:")
    for path in written:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
