"""
File:    app/api/v1/agent/services/groq_client.py
Feature: AI agent (6)
Purpose: Talks to the Groq language model, with key rotation. Keys are never written to the log.
Moved:   from app/agent/llm/groq.py. Only the imports changed.
"""
import logging
import time
from functools import lru_cache

import httpx

from app.api.v1.agent.services.key_pool import KeyPool
from app.core.config import get_settings

log = logging.getLogger(__name__)

BUSY, REFUSED = 429, (401, 403)
LONGEST_CALL = 25.0


class ModelUnavailable(Exception):
    """No key worked in the time we had. CLEM then uses its fixed template."""


class GroqClient:
    def __init__(self, pool: KeyPool, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self.pool = pool
        self._http = httpx.Client(base_url=base_url, transport=transport)

    def chat(self, model: str, messages: list[dict], seconds: float, **options) -> dict:
        """One answer from the model. Tries another key when one is busy, refused or fails."""
        ends = time.monotonic() + seconds
        problem = "no key is ready"
        for _ in range(len(self.pool) * 3):
            pause = self.pool.wait_time(model)
            left = ends - time.monotonic() - pause
            if left <= 2:
                break
            if pause:
                time.sleep(pause)
            taken = self.pool.take(model)
            if taken is None:
                continue
            position, key = taken
            try:
                answer = self._http.post(
                    "/chat/completions", timeout=min(left, LONGEST_CALL),
                    headers={"Authorization": f"Bearer {key}"},
                    json={"model": model, "messages": messages, "temperature": 0.1, **options})
            except httpx.HTTPError as error:
                problem = type(error).__name__
                self.pool.rest(position, model, 5)
                continue
            if answer.status_code == 200:
                return answer.json()["choices"][0]["message"]
            problem = f"status {answer.status_code}"
            log.warning("Groq key %d: %s", position + 1, problem)
            if answer.status_code == 400:  # the request or the answer was wrong, not the key
                break
            self.pool.rest(position, model, _rest_time(answer))
        raise ModelUnavailable(problem)


def _rest_time(answer: httpx.Response) -> float:
    if answer.status_code in REFUSED:
        return 3600
    if answer.status_code == BUSY:
        try:
            return min(float(answer.headers.get("retry-after", 20)) + 0.5, 600)
        except ValueError:
            return 20
    return 5


@lru_cache
def get_client() -> GroqClient | None:
    """None when no key is set, or when the agent is switched off."""
    settings = get_settings()
    if not settings.agent_enabled or not settings.groq_keys:
        return None
    return GroqClient(KeyPool(settings.groq_keys), settings.groq_base_url)
