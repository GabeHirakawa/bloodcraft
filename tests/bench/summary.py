"""A table of results that a person can read.

    python3 -m tests.bench.summary results.json
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any

COLUMNS = (("cores", 8, 2), ("tick_rate", 11, 1), ("chunks_per_s", 14, 0), ("loaded_s", 10, 1), ("memory_mb", 11, 0), ("entities", 10, 0))


def _value(step: dict[str, Any], key: str) -> float | None:
    value = step.get(key)
    return value["p50"] if isinstance(value, dict) else value


def table(report: dict[str, Any]) -> str:
    """The median of all rounds for each scenario, number of players and server."""
    steps: dict[tuple[str, int, str], list[dict[str, Any]]] = {}
    for run in report["runs"]:
        for step in run["steps"]:
            steps.setdefault((run["scenario"], step["players"], run["server"]), []).append(step)
    lines = []
    last = None
    for (scenario, players, server), rounds in sorted(steps.items(), key=lambda item: item[0][:2]):
        if scenario != last:
            lines += ["", f"{scenario:<14}{'players':>8}" + "".join(f"{key:>{width}}" for key, width, _ in COLUMNS)]
            last = scenario
        cells = ""
        for key, width, digits in COLUMNS:
            values = [v for step in rounds if (v := _value(step, key)) is not None]
            cells += f"{statistics.median(values):>{width}.{digits}f}" if values else f"{'-':>{width}}"
        lines.append(f"{server:<14}{players:>8}{cells}")
    failed = [f"{run['scenario']}, {run['server']}" for run in report["runs"] if "failed" in run]
    if failed:
        lines += ["", "Failed: " + "; ".join(failed)]
    disturbed = max((step["other_cores"] for rounds in steps.values() for step in rounds), default=0.0)
    lines += ["", f"Everything else on the machine used up to {disturbed:.1f} cores meanwhile."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(table(json.loads(Path(sys.argv[1]).read_text())), end="")
