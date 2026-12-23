"""Run the scenarios against a server: python3 -m tests.players HOST:PORT"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import sys
import time

from .caretaker import Caretaker
from .client import wait_until_ready
from .scenarios import BACKGROUND, MODES, Scenario, Target, run_one


def parse_address(text: str) -> Target:
    """HOST:PORT, with IPv6 hosts in brackets."""
    host, _, port = text.rpartition(":")
    return Target(host.removeprefix("[").removesuffix("]") or "127.0.0.1", int(port))


async def run(names: list[str], scenarios: dict[str, Scenario], target: Target, wait: float, tidies: bool) -> int:
    failures = 0
    if wait and not await wait_until_ready(target.host, target.port, wait):
        print(f"FAIL the server did not answer within {wait:g} s")
        return 1

    async def report(name: str) -> None:
        nonlocal failures
        started = time.monotonic()
        error = await run_one(name, scenarios[name], target, caretaker)
        took = f"{time.monotonic() - started:.1f} s"
        if error is None:
            print(f"PASS {name} ({took})", flush=True)
        else:
            failures += 1
            print(f"FAIL {name} ({took}): {type(error).__name__}: {error}", flush=True)

    async with Caretaker(target.host, target.port) if tidies else contextlib.nullcontext() as caretaker:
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
    parser.add_argument("--only", action="append", choices=sorted(name for scenarios in MODES.values() for name in scenarios), help="run one scenario; repeat for more")
    parser.add_argument(
        "--mode", choices=sorted(MODES), default="creative", help="the server's game mode, which decides what can be tested"
    )
    parser.add_argument("--list", action="store_true", help="list the scenarios and exit")
    parser.add_argument("--wait", type=float, default=0, metavar="SECONDS", help="give the server time to start")
    parser.add_argument(
        "--no-tidying", action="store_true",
        help="leave items where they lie, for a world that has to stay as it is; needs no operators",
    )
    parser.add_argument("--skip", default="", metavar="NAMES", help="scenarios to leave out, with spaces or line ends between them")
    options = parser.parse_args()
    scenarios = MODES[options.mode]
    if options.list:
        for name, check in scenarios.items():
            print(f"{name:24} {(check.__doc__ or '').splitlines()[0]}")
        return 0
    skipped = options.skip.split()
    names = [name for name in options.only or scenarios if name not in skipped]
    if not names:
        print("there is no scenario to run")
        return 0
    return asyncio.run(run(names, scenarios, parse_address(options.server), options.wait, not options.no_tidying))


if __name__ == "__main__":
    sys.exit(main())
