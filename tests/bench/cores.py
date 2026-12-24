"""Picks processors for a benchmark on a machine that also does other things.

    python3 -m tests.bench.cores [--anyway]

Prints the processors for the server, those for the bots, and a free port. If other programs
keep the machine busy it names them and fails, unless told to go on anyway. It never stops one.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

SERVER_CORES = 4
LOAD_CORES = 2
TICKS = os.sysconf("SC_CLK_TCK")
# Shares of one processor and of the whole machine.
QUIET_CORE = 0.1
QUIET_MACHINE = 0.05
FIRST_PORT = 25571


def _busy(fields: list[str]) -> float:
    user, nice, system, _idle, _wait, irq, softirq, steal = map(int, fields[1:9])
    return (user + nice + system + irq + softirq + steal) / TICKS


def busy_seconds() -> float:
    """How long all processors together have been at work since the start of the machine."""
    return _busy(Path("/proc/stat").read_text().splitlines()[0].split())


def _busy_by_processor() -> dict[int, float]:
    lines = (line.split() for line in Path("/proc/stat").read_text().splitlines())
    return {int(fields[0][3:]): _busy(fields) for fields in lines if fields[0][:3] == "cpu" and fields[0] != "cpu"}


def _siblings(processor: int) -> tuple[int, ...]:
    """The threads of the physical core that a processor belongs to."""
    path = Path(f"/sys/devices/system/cpu/cpu{processor}/topology/thread_siblings_list")
    if not path.exists():
        return (processor,)
    found: list[int] = []
    for part in path.read_text().strip().split(","):
        first, _, last = part.partition("-")
        found += range(int(first), int(last or first) + 1)
    return tuple(found)


def choose(cores: list[tuple[int, ...]], busy: dict[int, float]) -> tuple[list[int], list[int]]:
    """One thread of each core that the server gets, and the same for the bots. The quietest cores come
    first. The other threads of these cores stay free, since they share the core's speed."""
    if len(cores) < 3:
        raise SystemExit(f"this needs at least 3 free cores, and there are {len(cores)}")
    for_load = LOAD_CORES if len(cores) >= SERVER_CORES + LOAD_CORES else 1
    for_server = min(SERVER_CORES, len(cores) - for_load)
    # In steps, so that noise does not decide.
    quietest = sorted(cores, key=lambda core: (round(sum(busy.get(p, 0.0) for p in core), 1), core))
    chosen = [core[0] for core in quietest]
    return sorted(chosen[:for_server]), sorted(chosen[for_server : for_server + for_load])


def _busy_by_program() -> dict[tuple[int, str], float]:
    """The processor time of each process, with its name."""
    found = {}
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            start, _, rest = path.read_text().rpartition(")")
        except OSError:
            continue  # It has ended.
        fields = rest.split()
        found[int(path.parent.name), start.partition("(")[2]] = (int(fields[11]) + int(fields[12])) / TICKS
    return found


def _container_names() -> dict[str, str]:
    """By their ids. Empty without Docker, or without the right to ask it."""
    try:
        listed = subprocess.run(["docker", "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    return dict(line.split(maxsplit=1) for line in listed.stdout.splitlines() if " " in line)


def container_in(cgroup: str) -> str | None:
    """The id of the container that a process with this /proc/PID/cgroup is in."""
    found = re.search(r"(?:docker|containerd|libpod)\S*?([0-9a-f]{64})", cgroup)
    return found[1] if found else None


def _tell_who(before: dict[tuple[int, str], float], seconds: float) -> None:
    """Names the programs that keep the machine busy, containers as one."""
    names = _container_names()
    used: dict[str, float] = {}
    for (pid, name), now in _busy_by_program().items():
        if pid == os.getpid() or (pid, name) not in before:
            continue
        try:
            container = container_in(Path(f"/proc/{pid}/cgroup").read_text())
        except OSError:
            container = None
        who = f"container {names.get(container, container[:12])}" if container else f"program {name}"
        used[who] = used.get(who, 0.0) + (now - before[pid, name]) / seconds
    for who, cores in sorted(used.items(), key=lambda item: -item[1])[:10]:
        if cores >= QUIET_CORE:
            print(f"  {who}: {cores:.2f} processors", file=sys.stderr)
    if any(who.startswith("container") and cores >= QUIET_CORE for who, cores in used.items()):
        print("If these containers are game servers, stop them in their panel first (Pelican or Pterodactyl name", file=sys.stderr)
        print("each container after the server's UUID). This script does not touch them.", file=sys.stderr)
        if not names:
            print("Their names: sudo docker ps --format '{{.ID}} {{.Names}}'", file=sys.stderr)


def free_port() -> int:
    for port in range(FIRST_PORT, FIRST_PORT + 200):
        # On every address, since others may use it on one of them.
        with socket.socket() as probe:
            try:
                probe.bind(("", port))
            except OSError:
                continue
            return port
    raise SystemExit("no port is free")


def main() -> None:
    seconds = 5.0
    programs = _busy_by_program()
    before = _busy_by_processor()
    time.sleep(seconds)
    busy = {p: (now - before.get(p, now)) / seconds for p, now in _busy_by_processor().items()}
    allowed = os.sched_getaffinity(0)
    cores = sorted({tuple(p for p in _siblings(q) if p in allowed) for q in allowed})
    # With the threads of a core that this process may not use, since they slow it down all the same.
    by_core = {core[0]: sum(busy.get(p, 0.0) for p in _siblings(core[0])) for core in cores}
    server, load = choose(cores, by_core)
    total = sum(busy.values())
    if total > QUIET_MACHINE * len(busy) or any(by_core[p] > QUIET_CORE for p in server + load):
        print(f"Other programs keep {total:.1f} of {len(busy)} processors busy:", file=sys.stderr)
        _tell_who(programs, seconds)
        if "--anyway" not in sys.argv[1:]:
            raise SystemExit("Results would not mean much. Stop them and start again, or add --anyway.")
    print(",".join(map(str, server)), ",".join(map(str, load)), free_port())


if __name__ == "__main__":
    main()
