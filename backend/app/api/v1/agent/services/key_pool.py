"""
File:    app/api/v1/agent/services/key_pool.py
Feature: AI agent (6)
Purpose: Shares work between several API keys. A key that is busy or refused rests for a while.
         Limits are counted for each model, so a key can be busy for one model and free for another.
Moved:   from app/agent/llm/key_pool.py. Only the imports changed.
"""
import threading
import time
from collections import defaultdict


class KeyPool:
    def __init__(self, keys: list[str], clock=time.monotonic) -> None:
        self._keys = keys
        self._clock = clock
        self._rest_until: dict[tuple[int, str], float] = defaultdict(float)
        self._next = 0
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._keys)

    def take(self, model: str) -> tuple[int, str] | None:
        """The next key that is not resting, in turn. None when every key is resting."""
        with self._lock:
            for step in range(len(self._keys)):
                position = (self._next + step) % len(self._keys)
                if self._rest_until[position, model] <= self._clock():
                    self._next = position + 1
                    return position, self._keys[position]
            return None

    def rest(self, position: int, model: str, seconds: float) -> None:
        with self._lock:
            self._rest_until[position, model] = self._clock() + seconds

    def wait_time(self, model: str) -> float:
        """Seconds until the first key is ready again."""
        with self._lock:
            return max(0.0, min(self._rest_until[p, model] for p in range(len(self._keys))) - self._clock())
