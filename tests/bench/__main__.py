"""The same players on each server. See README.md.

    python3 -m tests.bench DIR --accept-eula --server vanilla --server paper
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .servers import PORT, SERVERS, Server, Settings

TICK_QUERY_EVERY = 5.0


class Workers:
    """Load processes, each with an equal share of the bots."""

    def __init__(self, count: int, cpus: str) -> None:
        prefix = ["taskset", "-c", cpus] if cpus else []
        self._processes = [
            subprocess.Popen(
                [*prefix, sys.executable, "-m", "tests.bench.load", "127.0.0.1", str(PORT), f"bot{index}_"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            )
            for index in range(count)
        ]

    def tell(self, orders: list[dict[str, Any]]) -> None:
        for process, order in zip(self._processes, orders):
            assert process.stdin is not None
            process.stdin.write(json.dumps(order) + "\n")
            process.stdin.flush()

    def hear(self) -> list[dict[str, Any]]:
        answers = []
        for process in self._processes:
            assert process.stdout is not None
            line = process.stdout.readline()
            if not line:
                raise SystemExit("a load process died")
            answers.append(json.loads(line))
        return answers

    def share(self, total: int) -> list[int]:
        count = len(self._processes)
        return [total // count + (index < total % count) for index in range(count)]

    def close(self) -> None:
        for process in self._processes:
            process.kill()
            process.wait()


def percentile(values: list[float], share: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def _merge(answers: list[dict[str, Any]], key: str) -> list[Any]:
    return [value for answer in answers for value in answer[key]]


def watch(server: Server, seconds: float) -> dict[str, Any]:
    """The server's own cost over the next `seconds`."""
    before, begun = server.usage(), time.perf_counter()
    ticks: list[dict[str, float]] = []
    peak = before.memory_bytes
    while (left := begun + seconds - time.perf_counter()) > 0:
        time.sleep(min(left, TICK_QUERY_EVERY))
        left = begun + seconds - time.perf_counter()
        # An overloaded server is slow to say, and must not stretch the window.
        if left > 0 and (tick := server.tick_times(left)) is not None:
            ticks.append(tick)
        peak = max(peak, server.usage().memory_bytes)
    after, ended = server.usage(), time.perf_counter()
    return {
        "cores": (after.cpu_seconds - before.cpu_seconds) / (ended - begun),
        "memory_mb": peak / 1e6,
        # Medians of what the server said about its last 100 ticks.
        "tick_ms": {k: statistics.median(t[k] for t in ticks) for k in ticks[0]} if ticks else None,
    }


def bench(kind: str, options: argparse.Namespace, settings: Settings) -> dict[str, Any]:
    server = SERVERS[kind](options.directory / kind, settings)
    server.start()
    result: dict[str, Any] = {"server": server.name, "version": server.version, "startup_s": server.startup, "steps": []}
    workers = Workers(options.workers, options.load_cpus)
    try:
        print(f"{server.name}: started in {server.startup:.1f} s", file=sys.stderr)
        time.sleep(options.warmup)
        result["idle"] = watch(server, options.seconds)
        online = 0
        for target in options.players:
            workers.tell([{"do": "join", "count": n, "roam": options.roam, "speed": options.speed, "height": options.fly} for n in workers.share(target - online)])
            joins = workers.hear()
            step: dict[str, Any] = {
                "players": target,
                "new": target - online,
                "joined_s": {"p50": percentile(_merge(joins, "joined"), 0.5), "max": max(_merge(joins, "joined"), default=None)} if not _merge(joins, "ended") else None,
                "loaded_s": {"p50": percentile(_merge(joins, "loaded"), 0.5), "max": max(_merge(joins, "loaded"))},
                "chunks_each": statistics.median(_merge(joins, "chunks")),
            }
            online = target
            time.sleep(options.warmup)
            workers.tell([{"do": "measure", "seconds": options.seconds}] * options.workers)
            step.update(watch(server, options.seconds - 1))
            loads = workers.hear()
            span = loads[0]["seconds"]
            responses = _merge(loads, "responses")
            step.update(
                online=sum(l["players"] for l in loads),
                tick_rate=statistics.median(rates) if (rates := _merge(loads, "tick_rates")) else None,
                response_ms={k: None if (v := percentile(responses, s)) is None else v * 1000 for k, s in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99))},
                unanswered=sum(l["unanswered"] for l in loads),
                packets_per_s=sum(l["packets"] for l in loads) / span,
                mbit_per_s=sum(l["bytes"] for l in loads) * 8e-6 / span,
                chunks_per_s=sum(l["chunks"] for l in loads) / span,
                corrections=sum(l["corrections"] for l in loads),
                # Above about 0.8 the bots, not the server, may be the limit.
                load_cores=[round(l["own_cpu"], 2) for l in loads],
                load_late_ms=(percentile(_merge(loads, "late"), 0.99) or 0) * 1000,
                ended=_merge(loads, "ended"),
            )
            result["steps"].append(step)
            print(json.dumps(step), file=sys.stderr)
            if step["ended"]:
                break
        return result
    finally:
        workers.close()
        server.stop()


def machine() -> dict[str, Any]:
    model = next((l.split(":")[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")), "unknown")
    return {"cpu": model, "cores": os.cpu_count(), "memory_gb": round(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1e9)}


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m tests.bench")
    parser.add_argument("directory", type=Path, help="where servers and worlds go; keep it outside the repository")
    parser.add_argument("--server", action="append", choices=list(SERVERS), required=True)
    parser.add_argument("--accept-eula", action="store_true", help="you accept https://aka.ms/MinecraftEULA")
    parser.add_argument("--players", type=lambda text: [int(n) for n in text.split(",")], default=[10, 25, 50, 100])
    parser.add_argument("--roam", type=float, default=32, help="how far bots go from where they spawn, in blocks")
    parser.add_argument("--speed", type=float, default=0.2, help="blocks per tick; 0.2 is a little under walking speed")
    parser.add_argument("--fly", type=float, metavar="Y", help="fly at this height, for terrain that bots would walk into")
    parser.add_argument("--seconds", type=float, default=60, help="how long each step is measured")
    parser.add_argument("--warmup", type=float, default=30, help="seconds before each measurement, for Java to compile")
    parser.add_argument("--world", choices=("flat", "normal"), default="flat")
    parser.add_argument("--stock", action="store_true", help="keep each server's own game rules: mobs, random ticks, weather")
    parser.add_argument("--view", type=int, default=10)
    parser.add_argument("--compression", type=int, default=256, help="threshold in bytes, or -1 for none")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--server-cpus", default="", help="as for taskset, such as 0-2")
    parser.add_argument("--load-cpus", default="")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    if not options.accept_eula:
        parser.error("the servers need --accept-eula")
    if options.players != sorted(set(options.players)):
        parser.error("--players must rise")
    if options.speed <= 0:
        parser.error("--speed must be above 0; use --roam 0 to stand still")
    options.directory = options.directory.resolve()
    settings = Settings(options.world, options.view, options.compression, not options.stock, cpus=options.server_cpus)
    report = {
        "when": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "machine": machine(),
        "options": {k: v for k, v in vars(options).items() if k not in ("directory", "out", "accept_eula")},
        "runs": [],
    }
    # Rounds alternate servers, so that a slow spell of the machine hits them all.
    for _ in range(options.rounds):
        for kind in options.server:
            report["runs"].append(bench(kind, options, settings))
            options.out.write_text(json.dumps(report, indent=1) + "\n")


if __name__ == "__main__":
    main()
