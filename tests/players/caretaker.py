"""Keeps scenarios apart. They share the ground near the spawn point, and players pick up what lies
there: one item that a scenario leaves behind is one too many for the next that counts its slots."""

from __future__ import annotations

from . import operators
from .client import Player

TIDY = "kill @e[type=item]"
#: How the command answers: "Killed ...", or that there was nothing to kill.
ANSWERS = ("commands.kill.success", "argument.entity.notfound.entity")


class Caretaker:
    """An operator who stays while the scenarios run, out of everybody's sight. Being there all the
    time also keeps the chunks loaded, since a command cannot reach items in others."""

    def __init__(self, host: str, port: int) -> None:
        self._player = Player(host, port, operators.CARETAKER)

    async def __aenter__(self) -> Caretaker:
        player = self._player
        await player.__aenter__()
        try:
            tree = await player.wait_for(lambda: player.commands, "the list of commands")
            if not {"gamemode", "kill"} <= tree.names():
                raise AssertionError(
                    f"{player.name} is no operator; run `python3 -m tests.players.operators DIR` before the server starts"
                )
            player.command("gamemode spectator")
            await player.wait_for(lambda: player.game_mode == 3, "spectator mode")
        except BaseException:
            await player.leave()
            raise
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._player.leave()

    async def tidy(self, guests: set[str]) -> None:
        """Remove every item, once these players have left. Whatever they still held on the cursor
        falls to the ground as they go."""
        player = self._player
        # The first answer comes after the news of every guest's arrival, so that a guest who is not
        # in the tab list then has left.
        await self._remove_items()
        await player.wait_for(lambda: guests.isdisjoint(player.tab_list.values()), f"{guests} to leave")
        await self._remove_items()

    async def _remove_items(self) -> None:
        player = self._player
        answers = lambda: sum(line.text.startswith(ANSWERS) for line in player.chat)
        before = answers()
        player.command(TIDY)
        await player.wait_for(lambda: answers() > before, "the items to go")
