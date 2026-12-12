import time
import threading


class SystemClock:
    def now(self) -> float:
        return time.monotonic()

class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self._now = start
        self._lock = threading.Lock()

    def now(self) -> float:
        with self._lock:
            return self._now