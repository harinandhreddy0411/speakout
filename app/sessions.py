"""Per-visitor sessions.

Every browser gets its own private ledger (its own SQLite file) and its own conversation state.
Nothing is shared between visitors, so one person marking a bill paid or uploading a statement
can never change what another person sees or downloads.

A visitor is identified by a random cookie. Sessions expire after a period of inactivity, the
number of live sessions is capped, and every ledger file is deleted when its session ends.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Callable

from app.db import LedgerRepository
from app.state_machine import VoiceStateMachine

COOKIE_NAME = "speakout_sid"
SID_RE = re.compile(r"^[A-Za-z0-9_-]{32,64}$")


class RateLimited(Exception):
    """Too many new sessions were created from one address."""


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except ValueError:
        return default


@dataclass
class Visitor:
    sid: str
    repo: LedgerRepository
    fsm: VoiceStateMachine
    last_seen: float = field(default=0.0)


class SessionRegistry:
    def __init__(
        self,
        base_dir: str | None = None,
        ttl_seconds: int | None = None,
        max_visitors: int | None = None,
        new_per_ip_per_minute: int | None = None,
        clock: Callable[[], float] = time.monotonic,
        wipe: bool = True,
    ) -> None:
        root = base_dir or os.getenv("SPEAKOUT_DATA_DIR", "/tmp/speakout")
        self.dir = os.path.join(root, "sessions")
        if wipe:
            shutil.rmtree(self.dir, ignore_errors=True)  # a restart never resurrects old data
        os.makedirs(self.dir, exist_ok=True)
        self.ttl = ttl_seconds if ttl_seconds is not None else _env_int("SPEAKOUT_SESSION_TTL_SECONDS", 1800)
        self.max_visitors = max_visitors if max_visitors is not None else _env_int("SPEAKOUT_MAX_SESSIONS", 150)
        self.new_per_ip = (
            new_per_ip_per_minute if new_per_ip_per_minute is not None else _env_int("SPEAKOUT_NEW_SESSIONS_PER_IP_PER_MIN", 30)
        )
        self._clock = clock
        self._visitors: OrderedDict[str, Visitor] = OrderedDict()
        self._new_by_ip: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = clock()

    # ---------------------------------------------------------------- helpers
    def _path_for(self, sid: str) -> str:
        return os.path.join(self.dir, hashlib.sha256(sid.encode()).hexdigest()[:40] + ".db")

    def _drop(self, sid: str) -> None:
        visitor = self._visitors.pop(sid, None)
        if visitor:
            visitor.repo.destroy()

    def _sweep_locked(self, now: float) -> None:
        for sid in [s for s, v in self._visitors.items() if now - v.last_seen > self.ttl]:
            self._drop(sid)
        self._last_sweep = now

    def _check_new_session_rate(self, ip: str, now: float) -> None:
        events = self._new_by_ip.setdefault(ip, deque())
        while events and now - events[0] > 60:
            events.popleft()
        if len(events) >= self.new_per_ip:
            raise RateLimited()
        events.append(now)
        if len(self._new_by_ip) > 2000:
            for stale in [k for k, v in self._new_by_ip.items() if not v or now - v[-1] > 60]:
                del self._new_by_ip[stale]

    # -------------------------------------------------------------------- api
    def get_or_create(self, sid: str, ip: str = "unknown") -> Visitor:
        if not SID_RE.match(sid or ""):
            raise ValueError("invalid session id")
        with self._lock:
            now = self._clock()
            if now - self._last_sweep > 30:
                self._sweep_locked(now)
            visitor = self._visitors.get(sid)
            if visitor is not None and now - visitor.last_seen > self.ttl:
                self._drop(sid)
                visitor = None
            if visitor is None:
                self._check_new_session_rate(ip, now)
                repo = LedgerRepository(self._path_for(sid))
                visitor = Visitor(sid=sid, repo=repo, fsm=VoiceStateMachine(repo))
                self._visitors[sid] = visitor
                while len(self._visitors) > self.max_visitors:
                    oldest = next(iter(self._visitors))
                    self._drop(oldest)
            visitor.last_seen = now
            self._visitors.move_to_end(sid)
            return visitor

    def reset(self, sid: str, ip: str = "unknown") -> Visitor:
        """Throw away this visitor's data and start again from the sample ledger."""
        with self._lock:
            self._drop(sid)
        return self.get_or_create(sid, ip)

    def count(self) -> int:
        with self._lock:
            return len(self._visitors)

    def sweep(self) -> None:
        with self._lock:
            self._sweep_locked(self._clock())
