"""A kill switch marker kept outside the database, so it survives a failed save and a restart."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .contracts import utc_now


def sync_folder(folder: Path) -> None:
    """Make a created, replaced or removed file name durable. Windows cannot fsync a folder."""
    if os.name == "nt":
        return
    handle = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


class KillLatch:
    """The file's existence means killed; its contents are only a note for the owner."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    @property
    def engaged(self) -> bool:
        try:
            os.lstat(self._path)
        except FileNotFoundError:
            return False
        except OSError:
            return True  # cannot tell, so stay killed
        return True

    def engage(self, actor: str, reason: str) -> None:
        note = json.dumps({"time": utc_now().isoformat(), "actor": actor, "reason": reason})
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(note + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        sync_folder(self._path.parent)

    def clear(self) -> None:
        self._path.unlink(missing_ok=True)
        sync_folder(self._path.parent)
