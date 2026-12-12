"""The two rate limiting policies."""


from __future__ import annotations

import math
import threading
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass

@dataclass
class Decision:
    allowed: bool
    remaining: float
    retry_after: float

class Policy(ABC):
    def __init__(self) -> None:
        self.lock = threading.Lock()

    @abstractmethod
    def check(self, now:float, cost:float) -> Decision:
        ...
    @abstractmethod
    def consume(self, now:float, cost:float) -> None:
        ...

    def try_acquire(self, now:float, cost:float = 1) -> Decision:
        with self.lock:
            decision = self.check(now, cost)
            if decision.allowed:
                self.consume(now, cost)
            return decision
class TokenBucket(Policy):
    """A bucket holds up to `capacity` tokens and refills at `refill_rate`/sec.

    Good for: allowing short bursts, smooth average rate.
    Memory: O(1) per key.
    """
    def __init__(self, capacity: float, refill_rate: float) -> None:
        super().__init__()
        if capacity <= 0 or refill_rate <= 0:
            raise ValueError("capacity and refill_rate must be positive")
        self.capacity = capacity
        self.refill_rate = refill_rate
        self._tokens = float(capacity)
        self._last: float | None = None

    def _refill(self, now: float) -> None:
        if self._last is None:
            self._last = now
            return
        elapsed = max(0.0, now - self._last)
        self._tokens = min(self.capacity, self._tokens + elapsed * self.refill_rate)
        self._last = now

    def check(self, now: float, cost: float) -> Decision:
        self._refill(now)
        if cost > self.capacity:
            return Decision(allowed=False, remaining=self._tokens, retry_after=float('inf'))
        if self._tokens >= cost:
            return Decision(allowed=True, remaining=self._tokens - cost, retry_after=0.0)
        allowed = False
        remaining = max(0.0, self._tokens - cost) if allowed else self._tokens
        retry_after = (cost - self._tokens) / self.refill_rate if not allowed else 0.0
        return Decision(False, remaining=remaining, retry_after=retry_after)

    def consume(self, now: float, cost: float) -> None:
        self._refill(now)
        self._tokens = max(0.0, self._tokens - cost)


class SlidingWindow(Policy):
    """A sliding window rate limiter."""

    def __init__(self, limit: float, window: float) -> None:
        super().__init__()
        if limit <= 0 or window <= 0:
            raise ValueError("limit and window must be positive")
        self.limit = limit
        self.window = window
        self._log: deque[tuple[float, float]] = deque()
        self._used = 0.0

    def _evict(self, now: float) -> None:
        cutoff = now - self.window
        while self._log and self._log[0][0] <= cutoff:
            _, cost = self._log.popleft()
            self._used -= cost

    def check(self, now: float, cost: float) -> Decision:
        self._evict(now)
        if cost > self.limit:
            return Decision(allowed=False, remaining=self.limit - self._used, retry_after=float('inf'))
        if self._used + cost <= self.limit:
            return Decision(allowed=True, remaining=self.limit - (self._used + cost), retry_after=0.0)
        allowed = False
        remaining = max(0.0, self.limit - (self._used + cost)) if allowed else self.limit - self._used
        retry_after = (self._log[0][0] + self.window - now) if not allowed else 0.0
        return Decision(False, remaining=remaining, retry_after=retry_after)

    def consume(self, now: float, cost: float) -> None:
        self._evict(now)
        self._log.append((now, cost))
        self._used += cost
