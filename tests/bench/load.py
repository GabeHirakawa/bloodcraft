"""One process of bots. `python3 -m tests.bench.load` reads its orders as JSON
lines on standard input and answers each with a JSON line, so that the runner
can start several and measure them over the same seconds."""

from __future__ import annotations

import asyncio
import json
import resource
import sys
import time
from typing import Any

from .bot import TICK, Bot


ANSWER_GRACE = 5.0


class Load:
    def __init__(self, host: str, port: int, prefix: str) -> None:
        self.host, self.port, self.prefix = host, port, prefix
        self.bots: list[Bot] = []
        self.ended: list[str] = []
        self.roam = self.speed = 0.0
        self.height: float | None = None
        self.still: set[Bot] = set()
        self.late: list[float] = []
        self._ticker: asyncio.Task[None] | None = None

    def _on_end(self, bot: Bot, why: str) -> None:
        self.ended.append(f"{bot.name}: {why}")

    async def join(self, count: int, roam: float, speed: float, height: float | None) -> dict[str, Any]:
        """Connect `count` more bots at once and wait until chunks stop coming.

        New bots stand still until then: walking brings chunks without end."""
        self.roam, self.speed, self.height = roam, speed, height
        loop = asyncio.get_running_loop()
        first = len(self.bots)
        new = [Bot(f"{self.prefix}{first + index}", self.host, self.port, self._on_end) for index in range(count)]
        await asyncio.gather(*(loop.create_connection(lambda bot=bot: bot, self.host, self.port) for bot in new))
        self.bots += new
        self.still = set(new)
        if self._ticker is None:
            self._ticker = asyncio.create_task(self._tick())
        deadline = time.perf_counter() + 180
        while time.perf_counter() < deadline and not self.ended:
            await asyncio.sleep(0.1)
            now = time.perf_counter()
            if all(bot.chunks and now - bot.started - bot.last_chunk_after > 3 for bot in new):
                break
        else:
            if not self.ended:
                self.ended.append("chunks were still arriving after 180 s")
        self.still = set()
        return {
            "joined": [bot.joined_after for bot in new],
            "loaded": [bot.last_chunk_after for bot in new],
            "chunks": [bot.chunks for bot in new],
            "ended": self.ended,
        }

    async def _tick(self) -> None:
        """Spread the bots over the tick, as real players' clocks are."""
        slices = 10
        due = time.perf_counter()
        step = 0
        while True:
            due += TICK / slices
            await asyncio.sleep(max(0.0, due - time.perf_counter()))
            self.late.append(time.perf_counter() - due)
            for bot in self.bots[step % slices :: slices]:
                bot.tick(self.roam if bot not in self.still else 0.0, self.speed, self.height)
            step += 1

    async def measure(self, seconds: float) -> dict[str, Any]:
        for bot in self.bots:
            bot.packets = bot.bytes = bot.chunks = bot.corrections = 0
            bot.times.clear()
            bot.responses.clear()
        self.late.clear()
        cpu, start = _cpu(), time.perf_counter()
        await asyncio.sleep(seconds)
        elapsed = time.perf_counter() - start
        rates = [
            (last[1] - first[1]) / (last[0] - first[0])
            for first, last in ((bot.times[0], bot.times[-1]) for bot in self.bots if len(bot.times) > 1)
        ]
        result = {
            "seconds": elapsed,
            "players": sum(not bot.ended for bot in self.bots),
            "packets": sum(bot.packets for bot in self.bots),
            "bytes": sum(bot.bytes for bot in self.bots),
            "chunks": sum(bot.chunks for bot in self.bots),
            "corrections": sum(bot.corrections for bot in self.bots),
            "tick_rates": rates,
            "own_cpu": (_cpu() - cpu) / elapsed,
            "late": self.late[:],
            "ended": self.ended,
        }
        # The slowest answers are still on their way. Leaving them out would flatter
        # a slow server, so wait, and count those that never come for the time so far.
        end = start + elapsed
        while any(bot.waits(start, end)[1] for bot in self.bots if not bot.ended) and time.perf_counter() < end + ANSWER_GRACE:
            await asyncio.sleep(0.05)
        waits = [bot.waits(start, end) for bot in self.bots]
        result["responses"] = [wait for over, pending in waits for wait in over + pending]
        result["unanswered"] = sum(len(pending) for _, pending in waits)
        return result


def _cpu() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_utime + usage.ru_stime


async def main() -> None:
    host, port, prefix = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    load = Load(host, port, prefix)
    loop = asyncio.get_running_loop()
    while line := await loop.run_in_executor(None, sys.stdin.readline):
        order = json.loads(line)
        answer = await getattr(load, order.pop("do"))(**order)
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
