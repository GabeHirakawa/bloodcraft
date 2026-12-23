"""The tree of commands that a server tells its clients about."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from . import protocol
from .wire import Reader

_ROOT, _LITERAL, _ARGUMENT = range(3)
_EXECUTABLE, _REDIRECT, _SUGGESTIONS, _RESTRICTED = 4, 8, 16, 32


@dataclass
class Node:
    kind: int
    name: str
    #: What kind of argument it is, such as "entity".
    argument: str | None
    executable: bool
    restricted: bool
    asks_server: bool
    children: list[int]
    redirect: int | None


class Commands:
    def __init__(self, r: Reader) -> None:
        self._nodes = r.many(lambda: _node(r))
        self._root = r.varint()
        count = len(self._nodes)
        for node in self._nodes:
            for index in [*node.children, *([] if node.redirect is None else [node.redirect])]:
                if index >= count:
                    raise ValueError(f"command node {node.name!r} points to node {index} of {count}")
        if self._nodes[self._root].kind != _ROOT:
            raise ValueError("the root of the commands is no root")

    def names(self) -> set[str]:
        return {self._nodes[index].name for index in self._nodes[self._root].children}

    def find(self, *path: str) -> Node:
        """The node that these words and argument names lead to."""
        node = self._nodes[self._root]
        for name in path:
            if node.redirect is not None:
                node = self._nodes[node.redirect]
            found = [self._nodes[index] for index in node.children if self._nodes[index].name == name]
            if not found:
                raise KeyError(f"no {name!r} in the command {' '.join(path)!r}")
            node = found[0]
        return node


def _node(r: Reader) -> Node:
    flags = r.u8()
    if flags >= 64 or flags & 3 == 3:
        raise ValueError(f"command node with flags {flags:#x}")
    children = r.many(r.varint)
    redirect = r.varint() if flags & _REDIRECT else None
    kind = flags & 3
    name = "" if kind == _ROOT else r.string()
    argument = None
    asks_server = False
    if kind == _ARGUMENT:
        number = r.varint()
        argument = protocol.ARGUMENT_TYPES.get(number)
        if argument is None:
            raise ValueError(f"argument {name!r} has the unknown type {number}")
        _skip_properties(argument, r)
        if flags & _SUGGESTIONS:
            number = r.varint()
            source = protocol.SUGGESTION_TYPES.get(number)
            if source is None:
                raise ValueError(f"argument {name!r} has completions of the unknown type {number}")
            asks_server = source == "ask_server"
            if source == "literal":
                r.many(r.string)
    return Node(kind, name, argument, bool(flags & _EXECUTABLE), bool(flags & _RESTRICTED), asks_server, children, redirect)


def _skip_properties(argument: str, r: Reader) -> None:
    numbers: dict[str, Callable[[], Any]] = {
        "integer": r.i32, "long": r.i64, "float": r.f32, "double": r.f64, "time": r.i32,
    }
    if argument in numbers:
        bounds = r.u8()
        for bit in (1, 2):
            if bounds & bit:
                numbers[argument]()
    elif argument in ("entity", "score_holder"):
        r.u8()
    elif argument in ("resource", "resource_or_tag", "resource_selector"):
        r.string()
    elif argument in ("vec2", "vec3"):
        r.boolean()
    elif argument.startswith("context_") or argument in ("loot_table", "loot_predicate", "loot_modifier", "slot_source"):
        r.varint()
