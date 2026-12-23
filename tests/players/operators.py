"""Names the scenarios' operators before a server starts, since nobody can type on its console:

    python3 -m tests.players.operators DIR

writes `ops.json` into the directory that the server runs in."""

from __future__ import annotations

import hashlib
import json
import sys
import uuid
from pathlib import Path

NAME = "test_operator"
#: Tidies up between scenarios; see `caretaker.py`.
CARETAKER = "test_caretaker"


def offline_id(name: str) -> uuid.UUID:
    """The id that a server in offline mode gives a name."""
    digest = hashlib.md5(f"OfflinePlayer:{name}".encode(), usedforsecurity=False).digest()
    return uuid.UUID(bytes=digest, version=3)


def write(directory: Path) -> None:
    rows = [
        {"uuid": str(offline_id(name)), "name": name, "level": 4, "bypassesPlayerLimit": False}
        for name in (NAME, CARETAKER)
    ]
    (directory / "ops.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    write(Path(sys.argv[1]))
