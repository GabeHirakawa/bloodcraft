"""Reads recipes as the recipe book shows them."""

from __future__ import annotations

from dataclasses import dataclass

from .wire import Reader, WireError


@dataclass(frozen=True)
class BookEntry:
    number: int
    #: The item, or None if it depends on what goes in.
    makes: int | None
    announced: bool
    highlighted: bool


def read_entry(r: Reader) -> BookEntry:
    number = r.varint()
    makes = read_display(r)
    r.varint()  # The group, from 1.
    r.varint()  # The part of the book.
    if r.boolean():
        r.many(lambda: _items(r))
    flags = r.u8()
    return BookEntry(number, makes, bool(flags & 1), bool(flags & 2))


def read_display(r: Reader) -> int | None:
    """Reads a recipe and answers which item it makes."""
    kind = r.varint()
    if kind == 0:  # In any arrangement.
        r.many(lambda: _shown(r))
    elif kind == 1:  # By rows.
        r.varint(), r.varint()
        r.many(lambda: _shown(r))
    elif kind == 2:  # Cooking: what goes in, and the fuel.
        _shown(r), _shown(r)
    elif kind == 3:  # Stonecutting.
        _shown(r)
    elif kind == 4:  # Smithing.
        _shown(r), _shown(r), _shown(r)
    else:
        raise WireError(f"unknown kind of recipe {kind}")
    makes = _shown(r)
    _shown(r)  # The block that makes it.
    if kind == 2:
        r.varint()
        r.f32()
    return makes


def _shown(r: Reader) -> int | None:
    """What a cell shows, if that is a single item."""
    kind = r.varint()
    if kind in (0, 1):  # Nothing, or any fuel.
        return None
    if kind == 2:  # With any potion.
        return _shown(r)
    if kind == 3:  # Those that have a component.
        _shown(r)
        r.varint()
        return None
    if kind == 4:
        return r.varint()
    if kind == 5:
        item, _count, added, removed = r.varint(), r.varint(), r.varint(), r.varint()
        for _ in range(added):
            # Only suspicious stew has any: its effects, each with a time.
            r.varint()
            r.many(lambda: (r.varint(), r.varint()))
        for _ in range(removed):
            r.varint()
        return item
    if kind == 6:
        _items(r)
        return None
    if kind in (7, 9):  # Dyed, or with something left over.
        _shown(r), _shown(r)
        return None
    if kind == 8:  # With an armor trim.
        _shown(r), _shown(r)
        r.varint()
        return None
    if kind == 10:
        r.many(lambda: _shown(r))
        return None
    raise WireError(f"unknown thing in a recipe {kind}")


def _items(r: Reader) -> None:
    """A set of items: the name of a tag, or each item."""
    size = r.varint()
    if size == 0:
        r.string()
    for _ in range(size - 1):
        r.varint()
