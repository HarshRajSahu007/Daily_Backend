from __future__ import annotations

import threading

from typing import Callable

from clock import SystemClock
from policies import Policy, Decision

class RateLimitExceeded(Exception):
    def __init__(self, key: str, retry_after: float):
        super().__init__(f"rate limit exceeded for {key!r}, retry after {retry_after:.2f}s")
        self.key = key
        self.retry_after = retry_after


class RateLimiter:
    def __init__(self, policy_factory: Callable[[], Policy], clock=None):
        self._factory = policy_factory
        self._clock = clock or SystemClock()
        self._policies: dict[str, Policy] = {}
        self._registry_lock = threading.Lock()

    def _policy_for(self, key: str) -> Policy:
        p = self._policies.get(key)          # fast path, no lock
        if p is not None:
            return p
        with self._registry_lock:            # slow path: create once
            p = self._policies.get(key)
            if p is None:
                p = self._factory()
                self._policies[key] = p
            return p

    def allow(self, key: str, cost: float = 1) -> Decision:
        if not isinstance(key, str) or not key.strip():
            raise ValueError("key must be a non-empty string")
        if cost <= 0:
            raise ValueError("cost must be > 0")
        return self._policy_for(key).try_acquire(self._clock.now(), cost)

    def key_count(self) -> int:
        with self._registry_lock:
            return len(self._policies)


class LLMGateway:
    """Tiny fake gateway: checks the limiter, then calls the model."""

    def __init__(self, limiter: RateLimiter, model: Callable[[str], str]):
        self._limiter = limiter
        self._model = model

    def complete(self, api_key: str, prompt: str) -> str:
        d = self._limiter.allow(api_key)
        if not d.allowed:
            raise RateLimitExceeded(api_key, d.retry_after)   # HTTP 429 in real life
        return self._model(prompt)
