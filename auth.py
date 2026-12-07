"""Owner login: constant-time password check and a limit on failed attempts. The password is never logged, shown
or stored in session state."""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
from typing import Iterable

MAX_FAILURES = 5          # failed attempts allowed per key ...
WINDOW_SECONDS = 300      # ... within this window; then the key is locked until the window passes


def password_matches(given: str, expected: str) -> bool:
    """Constant-time comparison. Both sides are hashed first, so the time does not depend on either length."""
    if not isinstance(given, str) or not isinstance(expected, str) or not expected:
        return False
    a = hashlib.sha256(given.encode("utf-8")).digest()
    b = hashlib.sha256(expected.encode("utf-8")).digest()
    return hmac.compare_digest(a, b)


class AttemptLimiter:
    """Failed login attempts per key (the session and, when known, the client address), kept in memory for the
    running app. Thread-safe: Streamlit serves sessions from several threads."""

    def __init__(self, max_failures: int = MAX_FAILURES, window: float = WINDOW_SECONDS):
        self.max_failures, self.window = max_failures, window
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        times = [t for t in self._failures.get(key, []) if now - t < self.window]
        self._failures[key] = times
        return times

    def locked_for(self, keys: Iterable[str], now: float | None = None) -> float:
        """Seconds until the first of these keys may try again (0 if none is locked)."""
        now = now or time.time()
        with self._lock:
            waits = [self.window - (now - times[0]) for k in keys
                     if len(times := self._recent(k, now)) >= self.max_failures]
        return max(waits, default=0.0)

    def fail(self, keys: Iterable[str], now: float | None = None) -> None:
        """Record one failed attempt for each key."""
        now = now or time.time()
        with self._lock:
            for k in keys:
                self._recent(k, now).append(now)

    def succeed(self, keys: Iterable[str]) -> None:
        """Forget the failures of these keys (after a correct password)."""
        with self._lock:
            for k in keys:
                self._failures.pop(k, None)

    def remaining(self, keys: Iterable[str], now: float | None = None) -> int:
        """Attempts left before the keys are locked."""
        now = now or time.time()
        with self._lock:
            return max(0, self.max_failures - max((len(self._recent(k, now)) for k in keys), default=0))


LIMITER = AttemptLimiter()  # one per running app (module-level, shared by every session)
