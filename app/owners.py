"""Per-visitor isolation.

Every browser gets a random, unguessable cookie id and, behind it, its OWN
ledger database and voice-session state.  A statement one visitor uploads can
therefore never appear on another visitor's screen, and one visitor cannot mark
another visitor's bills as paid.  Idle visitors are deleted after a time limit,
which is what makes the "we do not keep your statement" claim true on disk too.
"""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from app.db import LedgerRepository
from app.state_machine import VoiceStateMachine

OWNER_ID_RE = re.compile(r"^[0-9a-f]{32}$")
DEFAULT_TTL_MINUTES = 120
DEFAULT_MAX_OWNERS = 300


@dataclass
class Owner:
    owner_id: str
    repo: LedgerRepository
    fsm: VoiceStateMachine
    last_seen: float


class OwnerRegistry:
    def __init__(
        self,
        data_dir: str | os.PathLike[str] | None = None,
        idle_seconds: float | None = None,
        max_owners: int = DEFAULT_MAX_OWNERS,
    ) -> None:
        base = Path(data_dir or os.getenv("SPEAKOUT_DATA_DIR", "/tmp/speakout-data"))
        self.dir = base / "owners"
        self.dir.mkdir(parents=True, exist_ok=True)
        if idle_seconds is None:
            idle_seconds = float(os.getenv("SPEAKOUT_SESSION_TTL_MIN", DEFAULT_TTL_MINUTES)) * 60
        self.idle_seconds = idle_seconds
        self.max_owners = max_owners
        self._owners: dict[str, Owner] = {}
        self._lock = threading.Lock()
        self._last_purge = 0.0
        self.purge_stale_files()

    # -- files ---------------------------------------------------------------
    def _db_path(self, owner_id: str) -> Path:
        return self.dir / f"{owner_id}.db"

    def _remove_files(self, owner_id: str) -> None:
        for path in self.dir.glob(f"{owner_id}.db*"):
            try:
                path.unlink()
            except OSError:
                pass

    def purge_stale_files(self) -> None:
        """Delete database files nobody has touched within the idle limit
        (also cleans up after a restart, when the in-memory map is empty)."""

        cutoff = time.time() - self.idle_seconds
        for path in self.dir.glob("*.db*"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
            except OSError:
                pass

    # -- owners --------------------------------------------------------------
    def get(self, owner_id: str) -> Owner:
        if not OWNER_ID_RE.fullmatch(owner_id):
            raise ValueError("invalid owner id")
        now = time.time()
        with self._lock:
            self._purge_idle_locked(now)
            owner = self._owners.get(owner_id)
            if owner is None:
                if len(self._owners) >= self.max_owners:
                    oldest = min(self._owners.values(), key=lambda o: o.last_seen)
                    self._drop_locked(oldest.owner_id)
                repo = LedgerRepository(db_path=str(self._db_path(owner_id)))
                owner = Owner(owner_id, repo, VoiceStateMachine(repo), now)
                self._owners[owner_id] = owner
            owner.last_seen = now
            return owner

    def delete(self, owner_id: str) -> None:
        with self._lock:
            self._drop_locked(owner_id)
            self._remove_files(owner_id)

    def count(self) -> int:
        with self._lock:
            return len(self._owners)

    def _drop_locked(self, owner_id: str) -> None:
        self._owners.pop(owner_id, None)
        self._remove_files(owner_id)

    def _purge_idle_locked(self, now: float) -> None:
        if now - self._last_purge < 60:
            return
        self._last_purge = now
        for owner_id in [o.owner_id for o in self._owners.values() if now - o.last_seen > self.idle_seconds]:
            self._drop_locked(owner_id)
