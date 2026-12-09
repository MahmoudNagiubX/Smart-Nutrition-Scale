"""Small bounded process-local failure throttle for password login."""

from __future__ import annotations

from collections import OrderedDict, deque
from collections.abc import Callable
from threading import Lock
import time


class LoginThrottle:
    def __init__(
        self,
        *,
        maximum_failures: int = 5,
        window_seconds: float = 900,
        maximum_keys: int = 4096,
        clock: Callable[[], float] | None = None,
    ) -> None:
        if maximum_failures < 1 or window_seconds <= 0 or maximum_keys < 1:
            raise ValueError("invalid login throttle limits")
        self.maximum_failures = maximum_failures
        self.window_seconds = window_seconds
        self.maximum_keys = maximum_keys
        self._clock = clock or time.monotonic
        self._failures: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    def retry_after(self, key: str) -> int | None:
        now = self._clock()
        with self._lock:
            attempts = self._failures.get(key)
            if attempts is None:
                return None
            self._expire(attempts, now)
            if not attempts:
                self._failures.pop(key, None)
                return None
            self._failures.move_to_end(key)
            if len(attempts) < self.maximum_failures:
                return None
            return max(1, int(self.window_seconds - (now - attempts[0]) + 0.999))

    def fail(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            attempts = self._failures.setdefault(key, deque())
            self._expire(attempts, now)
            attempts.append(now)
            while len(attempts) > self.maximum_failures:
                attempts.popleft()
            self._failures.move_to_end(key)
            while len(self._failures) > self.maximum_keys:
                self._failures.popitem(last=False)

    def succeed(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def _expire(self, attempts: deque[float], now: float) -> None:
        while attempts and now - attempts[0] >= self.window_seconds:
            attempts.popleft()
