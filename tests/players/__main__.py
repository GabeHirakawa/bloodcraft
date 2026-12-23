"""Run the scenarios against a server: python3 -m tests.players HOST:PORT"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time

from .scenarios import BACKGROUND, SCENARIOS, Target, run_one


async def run(names: list[str], target: Target) -> int:
    failures = 0

    async def report(name: str) -> None:
        nonlocal failures
        started = time.monotonic()
        error = await run_one(name, target)
        took = f"{time.monotonic() - started:.1f} s"
        if error is None:
            print(f"PASS {name} ({took})", flush=True)
        else:
            failures += 1
            print(f"FAIL {name} ({took}): {type(error).__name__}: {error}", flush=True)

    background = [asyncio.create_task(report(name)) for name in names if name in BACKGROUND]
    for name in names:
        if name not in BACKGROUND:
            await report(name)
    await asyncio.gather(*background)
    print(f"{len(names) - failures} of {len(names)} scenarios passed")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python3 -m tests.players", description=__doc__)
    parser.add_argument("server", nargs="?", default="127.0.0.1:25565", help="HOST:PORT (default: %(default)s)")
    parser.add_argument("--only", action="append", choices=sorted(SCENARIOS), help="run one scenario; repeat for more")
    parser.add_argument("--list", action="store_true", help="list the scenarios and exit")
    options = parser.parse_args()
    if options.list:
        for name, check in SCENARIOS.items():
            print(f"{name:24} {(check.__doc__ or '').splitlines()[0]}")
        return 0
    host, _, port = options.server.rpartition(":")
    return asyncio.run(run(options.only or list(SCENARIOS), Target(host or "127.0.0.1", int(port))))


if __name__ == "__main__":
    sys.exit(main())
