"""Small in-memory limiter for the sign-in and registration endpoints.

It protects a single-process deployment. Use a shared store such as Redis
before running more than one worker.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable


class SlidingWindowLimiter:
    def __init__(
        self,
        max_attempts: int = 10,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._clock = clock
        self._max_keys = max_keys
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """Record an attempt and report whether it is within the limit."""
        now = self._clock()
        cutoff = now - self.window_seconds
        with self._lock:
            if len(self._attempts) >= self._max_keys:
                for stale in [k for k, times in self._attempts.items() if not times or times[-1] <= cutoff]:
                    del self._attempts[stale]
            attempts = self._attempts[key]
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if len(attempts) >= self.max_attempts:
                return False
            attempts.append(now)
            return True
