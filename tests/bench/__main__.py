"""The same players on each server. See README.md.

    python3 -m tests.bench DIR --accept-eula --out results.json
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

from .cores import busy_seconds
from .lands import prepare
from .scenarios import SCENARIOS, VIEW, Scenario
from .servers import PORT, SERVERS, Server, Settings
from .summary import table

TICK_QUERY_EVERY = 5.0


class Workers:
    """Load processes, each with an equal share of the bots."""

    def __init__(self, count: int, cpus: str, port: int) -> None:
        prefix = ["taskset", "-c", cpus] if cpus else []
        self._processes = [
            subprocess.Popen(
                [*prefix, sys.executable, "-m", "tests.bench.load", "127.0.0.1", str(port), f"bot{index}_"],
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
    before, begun, busy_before = server.usage(), time.perf_counter(), busy_seconds() - time.process_time()
    ticks: list[dict[str, float]] = []
    peak = before.memory_bytes
    while (left := begun + seconds - time.perf_counter()) > 0:
        time.sleep(min(left, TICK_QUERY_EVERY))
        left = begun + seconds - time.perf_counter()
        # An overloaded server is slow to say, and must not stretch the window.
        if left > 0 and (tick := server.tick_times(left)) is not None:
            ticks.append(tick)
        peak = max(peak, server.usage().memory_bytes)
    after, ended, busy_after = server.usage(), time.perf_counter(), busy_seconds() - time.process_time()
    return {
        "machine_cores": (busy_after - busy_before) / (ended - begun),
        "cores": (after.cpu_seconds - before.cpu_seconds) / (ended - begun),
        "memory_mb": peak / 1e6,
        # Medians of what the server said about its last 100 ticks.
        "tick_ms": {k: statistics.median(t[k] for t in ticks) for k in ticks[0]} if ticks else None,
    }


def bench(kind: str, scenario_name: str, options: argparse.Namespace) -> dict[str, Any]:
    scenario = SCENARIOS[scenario_name]
    saved = prepare(options.directory, scenario.land, options.server_cpus, options.port) if scenario.land else None
    settings = Settings(
        scenario.world, VIEW, options.compression, scenario.matched, cpus=options.server_cpus, port=options.port, saved=saved,
        program=options.program, program_version=options.program_version,
    )
    server = SERVERS[kind](options.directory / kind, settings)
    workers: Workers | None = None
    try:
        server.start()
        result: dict[str, Any] = {
            "scenario": scenario_name, "server": server.name, "version": server.version, "startup_s": server.startup, "steps": [],
        }
        workers = Workers(options.workers, options.load_cpus, options.port)
        print(f"{scenario_name}, {server.name}: started in {server.startup:.1f} s", file=sys.stderr)
        time.sleep(5)
        result["idle"] = watch(server, 10)
        online = 0
        for target in options.players or scenario.players:
            step = take_step(server, workers, scenario, options, online, target)
            online = target
            result["steps"].append(step)
            print(json.dumps(step), file=sys.stderr)
            if step["ended"]:
                break
        return result
    finally:
        if workers is not None:
            workers.close()
        server.stop()


def take_step(
    server: Server, workers: Workers, scenario: Scenario, options: argparse.Namespace, online: int, target: int
) -> dict[str, Any]:
    """Brings the number of players from `online` to `target`, and measures."""
    walk = {"roam": scenario.roam, "speed": scenario.speed, "height": scenario.height}
    workers.tell([{"do": "join", "count": n, **walk} for n in workers.share(target - online)])
    joins = workers.hear()
    joined, loaded = _merge(joins, "joined"), _merge(joins, "loaded")
    step: dict[str, Any] = {
        "players": target,
        "new": target - online,
        "joined_s": {"p50": percentile(joined, 0.5), "max": max(joined)} if not _merge(joins, "ended") else None,
        "loaded_s": {"p50": percentile(loaded, 0.5), "max": max(loaded)},
        "chunks_each": statistics.median(_merge(joins, "chunks")),
    }
    # Java compiles most of what it needs while it has its first players.
    time.sleep(options.warmup if online else 2 * options.warmup)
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
        # What the rest of the machine did meanwhile. It should be next to nothing.
        other_cores=max(0.0, step.pop("machine_cores") - step["cores"] - sum(l["own_cpu"] for l in loads)),
        load_late_ms=(percentile(_merge(loads, "late"), 0.99) or 0) * 1000,
        # Counted after the measurement, which it would disturb.
        entities=server.entities(),
        ended=_merge(loads, "ended"),
    )
    return step


def machine() -> dict[str, Any]:
    """What matters about it. Results get shared, so nothing here may say whose it is."""
    model = next((l.split(":")[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")), "unknown")
    cache = Path("/sys/devices/system/cpu/cpu0/cache/index3/size")
    governor = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    return {
        "cpu": model,
        "threads": os.cpu_count(),
        "l3": cache.read_text().strip() if cache.exists() else None,
        "governor": governor.read_text().strip() if governor.exists() else None,
        "memory_gb": round(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1e9),
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m tests.bench")
    parser.add_argument("directory", type=Path, help="where servers and worlds go; keep it outside the repository")
    parser.add_argument("--scenario", action="append", choices=list(SCENARIOS), help="all of them if you name none")
    parser.add_argument("--server", action="append", choices=list(SERVERS), help="those of the scenario if you name none")
    parser.add_argument("--accept-eula", action="store_true", help="you accept https://aka.ms/MinecraftEULA")
    parser.add_argument("--players", type=lambda text: [int(n) for n in text.split(",")], help="instead of the scenario's own")
    parser.add_argument("--seconds", type=float, default=15, help="how long each step is measured")
    parser.add_argument("--warmup", type=float, default=15, help="seconds before each measurement, and twice that before the first, for Java to compile")
    parser.add_argument("--compression", type=int, default=256, help="threshold in bytes, or -1 for none")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--server-cpus", default="", help="as for taskset, such as 0-2")
    parser.add_argument("--load-cpus", default="")
    parser.add_argument("--program", type=lambda text: Path(text).resolve(), help="a Bloodcraft that is built already, instead of building it")
    parser.add_argument("--program-version", default="", help="what to call it in the results")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    if not options.accept_eula:
        parser.error("the servers need --accept-eula")
    if options.players and options.players != sorted(set(options.players)):
        parser.error("--players must rise")
    options.directory = options.directory.resolve()
    report = {
        "when": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "machine": machine(),
        "options": {k: v for k, v in vars(options).items() if k not in ("directory", "out", "accept_eula", "program", "port")},
        "runs": [],
    }
    # Rounds alternate servers, so that a slow spell of the machine hits them all.
    plan = [
        (round_, scenario, kind)
        for round_ in range(1, options.rounds + 1)
        for scenario in options.scenario or SCENARIOS
        for kind in options.server or SCENARIOS[scenario].servers
    ]
    for done, (round_, scenario, kind) in enumerate(plan, 1):
        try:
            run = bench(kind, scenario, options)
        except (Exception, SystemExit) as error:
            # One failure must not cost the hours that the others took.
            print(f"{scenario}, {kind} failed: {error}", file=sys.stderr)
            run = {"scenario": scenario, "server": kind, "failed": type(error).__name__, "steps": []}
        report["runs"].append({"round": round_, **run})
        options.out.write_text(json.dumps(report, indent=1) + "\n")
        text = f"{done} of {len(plan)} runs done, in round {round_} of {options.rounds}.\n\n{table(report)}"
        options.out.with_suffix(".txt").write_text(text)


if __name__ == "__main__":
    main()
