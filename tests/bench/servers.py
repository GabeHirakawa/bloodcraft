"""Starts, watches and stops each server under test.

Mojang's and Paper's jars are downloaded into the working directory and must
not be committed."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import protocol

REPOSITORY = Path(__file__).resolve().parents[2]
PORT = 25571
JAR_URL = "https://piston-data.mojang.com/v1/objects/{sha1}/server.jar"
JAR_SHA1 = "20079a472e74225dc17f924ae69eb7710b372f58"  # 26.4.1
PAPER_BUILD = 83  # Alpha: PaperMC has no stable build for 26.4.1 yet.
PAPER_SHA256 = "ae8dee266402b69e05b4487ad6ffc184353ff190856be009f80e39af1892143e"
PAPER_URL = "https://fill-data.papermc.io/v1/objects/{sha}/paper-{version}-{build}.jar"

# What PaperMC recommends for 26.4.1 on https://fill.papermc.io/v3/projects/paper/versions/26.4.1,
# without AlwaysPreTouch, which would make memory use read as the heap limit.
PAPER_FLAGS = (
    "-XX:+UseCompactObjectHeaders -XX:+DisableExplicitGC -XX:+PerfDisableSharedMem -XX:+UnlockExperimentalVMOptions "
    "-XX:+UseG1GC -XX:G1HeapRegionSize=8M -XX:G1MaxNewSizePercent=40 -XX:G1MixedGCCountTarget=4 "
    "-XX:G1MixedGCLiveThresholdPercent=90 -XX:G1NewSizePercent=30 -XX:G1RSetUpdatingPauseTimePercent=5 "
    "-XX:G1ReservePercent=20 -XX:InitiatingHeapOccupancyPercent=15 -XX:MaxTenuringThreshold=1 -XX:SurvivorRatio=32"
).split()

PROPERTIES = {
    "online-mode": "false",
    "white-list": "false",
    "enforce-secure-profile": "false",
    "server-ip": "127.0.0.1",
    "max-players": "1000",
    "gamemode": "creative",
    "force-gamemode": "true",
    "spawn-protection": "0",
    "level-seed": "1",
    "pause-when-empty-seconds": "0",  # Never: an idle server must still tick.
    # Mojang's server shuts itself down once it is a minute behind, as it can be while it makes the saved land.
    "max-tick-time": "-1",
}

# What `matched` makes of the game rules whose work differs from run to run or between servers, and
# their usual values. Always set, since a saved world brings the rules along that it was made with.
RULES = {
    "spawn_mobs": ("false", "true"),
    "random_tick_speed": ("0", "3"),
    "advance_weather": ("false", "true"),
    "spawn_wandering_traders": ("false", "true"),
    "locator_bar": ("false", "true"),
}


@dataclass
class Settings:
    world: str = "flat"
    view: int = 10
    compression: int = 256
    matched: bool = True
    heap: str = "4G"
    cpus: str = ""
    port: int = PORT
    saved: Path | None = None  # A world to start from.
    # A Bloodcraft that is built already, and what to call that version.
    program: Path | None = None
    program_version: str = ""


def _download(url: str, path: Path, algorithm: str, digest: str) -> None:
    if path.exists() and hashlib.new(algorithm, path.read_bytes()).hexdigest() == digest:
        return
    # PaperMC refuses Python's own user agent.
    request = urllib.request.Request(url, headers={"User-Agent": "server-benchmark/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    if hashlib.new(algorithm, data).hexdigest() != digest:
        raise SystemExit(f"{url} has the wrong checksum")
    path.write_bytes(data)


def _java() -> str:
    home = os.environ.get("JAVA_HOME")
    return str(Path(home, "bin", "java")) if home else "java"


def _clean_environment() -> dict[str, str]:
    """Without options that the machine adds to every Java program."""
    return {k: v for k, v in os.environ.items() if k not in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS")}


@dataclass
class Usage:
    cpu_seconds: float
    memory_bytes: int


@dataclass
class Server:
    """One server in its own directory. Subclasses say how to start it."""

    directory: Path
    settings: Settings
    name: str = ""
    version: str = ""
    process: subprocess.Popen[bytes] = field(init=False)
    startup: float = 0.0

    def prepare(self) -> list[str]:
        raise NotImplementedError

    def start(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        command = self.prepare()
        if self.settings.cpus:
            command = ["taskset", "-c", self.settings.cpus, *command]
        self.log = self.directory / "bench.log"
        if protocol.answers("127.0.0.1", self.settings.port):
            raise SystemExit(f"another server uses port {self.settings.port}")
        begun = time.perf_counter()
        with self.log.open("wb") as output:
            self.process = subprocess.Popen(
                command, cwd=self.directory, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT, env=_clean_environment()
            )
        while True:
            if self.process.poll() is not None or time.perf_counter() - begun > 300:
                self.stop()
                raise SystemExit(f"{self.name} did not start:\n{self.log.read_text()[-3000:]}")
            if protocol.answers("127.0.0.1", self.settings.port):
                break
            time.sleep(0.02)
        self.startup = time.perf_counter() - begun
        for rule, (matched, usual) in RULES.items():
            self.say(f"gamerule {rule} {matched if self.settings.matched else usual}")
        # Mojang's server decides at the start whether monsters may appear. In a saved world without
        # mobs that spawn, only a change of this rule makes it look again.
        for value in ("false", "true"):
            self.say(f"gamerule spawn_monsters {value}")

    def say(self, command: str) -> None:
        assert self.process.stdin is not None
        self.process.stdin.write(command.encode() + b"\n")
        self.process.stdin.flush()

    def ask(self, command: str, answer: str, patience: float) -> re.Match[str]:
        """Give a command and wait until the log has an answer of that form."""
        before = self.log.stat().st_size
        self.say(command)
        deadline = time.monotonic() + patience
        while time.monotonic() < deadline:
            time.sleep(0.05)
            with self.log.open("rb") as log:
                log.seek(before)
                text = log.read().decode(errors="replace")
            if (found := re.search(answer, text, re.S)) is not None:
                return found
        raise TimeoutError(f"{self.name} did not answer {command!r}")

    def entities(self) -> int | None:
        """How many there are in the overworld besides players, unless the server is too busy to say."""
        # Bloodcraft words its answers itself.
        answer = r"[Tt]est pass\D*(\d+)|[Tt]est fail"
        try:
            return int(self.ask("execute if entity @e[type=!player,distance=0..]", answer, 30)[1] or 0)
        except TimeoutError:
            return None

    def write_properties(self) -> None:
        """Bloodcraft reads the original's settings file too."""
        settings = self.settings
        shutil.rmtree(self.directory / "world", ignore_errors=True)
        if settings.saved is not None:
            shutil.copytree(settings.saved, self.directory / "world")
        properties = {
            **PROPERTIES,
            "server-port": str(settings.port),
            "level-type": f"minecraft\\:{settings.world}",
            "view-distance": str(settings.view),
            "simulation-distance": str(settings.view),
            "network-compression-threshold": str(settings.compression),
        }
        (self.directory / "server.properties").write_text("".join(f"{k}={v}\n" for k, v in properties.items()))

    def stop(self) -> None:
        if not hasattr(self, "process"):
            return
        if self.process.poll() is None:
            self.process.send_signal(signal.SIGTERM)
        try:
            self.process.wait(60)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def usage(self) -> Usage:
        stat = Path(f"/proc/{self.process.pid}/stat").read_text().rpartition(")")[2].split()
        rollup = Path(f"/proc/{self.process.pid}/smaps_rollup").read_text()
        pss = re.search(r"^Pss:\s+(\d+) kB", rollup, re.M)
        assert pss is not None
        return Usage((int(stat[11]) + int(stat[12])) / os.sysconf("SC_CLK_TCK"), int(pss[1]) * 1024)

    def tick_times(self, patience: float) -> dict[str, float] | None:
        """Milliseconds of work per tick, by the server's own clock."""
        return None


class JavaServer(Server):
    flags: list[str] = []
    jar = ""

    def prepare(self) -> list[str]:
        settings = self.settings
        self.write_properties()
        (self.directory / "eula.txt").write_text("eula=true\n")
        return [_java(), f"-Xms{settings.heap}", f"-Xmx{settings.heap}", *self.flags, "-jar", self.jar, "nogui"]

    def tick_times(self, patience: float) -> dict[str, float] | None:
        form = r"Average time per tick: ([\d.]+)ms.*?P50: ([\d.]+)ms P95: ([\d.]+)ms P99: ([\d.]+)ms"
        try:
            found = self.ask("tick query", form, patience)
        except TimeoutError:
            return None
        return dict(zip(("average", "p50", "p95", "p99"), map(float, found.groups())))


class Vanilla(JavaServer):
    jar = "server.jar"

    def prepare(self) -> list[str]:
        self.name, self.version = "Vanilla", protocol.MINECRAFT_VERSION
        _download(JAR_URL.format(sha1=JAR_SHA1), self.directory / self.jar, "sha1", JAR_SHA1)
        return super().prepare()


class Paper(JavaServer):
    jar = "paper.jar"
    flags = PAPER_FLAGS

    def prepare(self) -> list[str]:
        self.name, self.version = "Paper", f"{protocol.MINECRAFT_VERSION} build {PAPER_BUILD} (alpha)"
        url = PAPER_URL.format(sha=PAPER_SHA256, version=protocol.MINECRAFT_VERSION, build=PAPER_BUILD)
        _download(url, self.directory / self.jar, "sha256", PAPER_SHA256)
        # Paper downloads and patches Mojang's jar. With the machine's own Java
        # options, which may name its proxy, and before anything is timed.
        subprocess.run(
            [_java(), "-Dpaperclip.patchonly=true", "-jar", self.jar], cwd=self.directory, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        # The only setting changed: by default an address may connect once every
        # 4 seconds, and every bot shares one.
        (self.directory / "bukkit.yml").write_text("settings:\n  connection-throttle: -1\n")
        return super().prepare()


class PaperTuned(Paper):
    """Paper with a chunk generation thread for every core. Left alone, it uses
    half of them, and only one on a machine with three or fewer."""

    def prepare(self) -> list[str]:
        start = super().prepare()
        self.name = "Paper, tuned"
        threads = len(os.sched_getaffinity(0))
        if self.settings.cpus:
            # Not nproc, which OpenMP's variables can override.
            count = "import os; print(len(os.sched_getaffinity(0)))"
            command = ["taskset", "-c", self.settings.cpus, sys.executable, "-c", count]
            threads = int(subprocess.run(command, check=True, capture_output=True, text=True).stdout)
        # Paper fills in the settings that a file leaves out.
        (self.directory / "config").mkdir(exist_ok=True)
        (self.directory / "config" / "paper-global.yml").write_text(f"chunk-system:\n  worker-threads: {threads}\n")
        return start


class Bloodcraft(Server):
    """Built from the working tree, unless the settings name a program."""

    def prepare(self) -> list[str]:
        self.name = "Bloodcraft"
        self.write_properties()
        binary = self.settings.program or self._build()
        self.version = self.settings.program_version or self.version
        command = [str(binary), f"127.0.0.1:{self.settings.port}", "--offline", "--max-players", PROPERTIES["max-players"]]
        if self.settings.world == "normal":
            jar = self.directory / "server.jar"
            _download(JAR_URL.format(sha1=JAR_SHA1), jar, "sha1", JAR_SHA1)
            command += ["--server-jar", str(jar), "--seed", PROPERTIES["level-seed"]]
        return command

    def _build(self) -> Path:
        self.version = subprocess.run(
            ["git", "describe", "--always", "--dirty"], cwd=REPOSITORY, check=True, capture_output=True, text=True
        ).stdout.strip()
        binary = self.directory / "bloodcraft"
        subprocess.run(
            ["blood", "build", "bloodcraft.main", "--release", "-o", str(binary)],
            cwd=REPOSITORY, check=True, stdout=subprocess.DEVNULL,
        )
        return binary


SERVERS: dict[str, type[Server]] = {"vanilla": Vanilla, "paper": Paper, "paper-tuned": PaperTuned, "bloodcraft": Bloodcraft}
