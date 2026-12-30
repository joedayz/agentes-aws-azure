"""Resilience for model calls (chapter 30): retries with jitter, a circuit breaker, fallback, and fault injection.

The model provider is a dependency that throttles and has brownouts. Two failure modes matter:
- the agent fails for the user (availability SLO);
- the agent keeps hammering a failing provider, multiplying the load exactly when it can least take it
  (cascading failure, OWASP ASI08). Unbounded or synchronized retries are the usual cause.
"""
from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

TRANSIENT = {"ThrottlingException", "ServiceUnavailableException", "ModelNotReadyException",
             "InternalServerException", "TooManyRequestsException", "InjectedThrottling", "CircuitOpen"}


class InjectedThrottling(Exception):
    """What the fault injector raises; named like the provider's error class for the retry logic."""


class CircuitOpen(Exception):
    pass


def error_name(exc: Exception) -> str:
    code = getattr(exc, "response", {}).get("Error", {}).get("Code") if hasattr(exc, "response") else None
    return code or type(exc).__name__


class FaultInjector:
    """Fails calls while `failing()` says so, with probability `rate`, before reaching the provider (no cost)."""

    def __init__(self, model, rate: float, failing: Callable[[], bool], seed: int = 7, latency_s: float = 0.05):
        self.model, self.rate, self.failing, self.latency_s = model, rate, failing, latency_s
        self.model_id = model.model_id
        self.rng = random.Random(seed)
        self.attempts = self.injected = 0
        self._lock = threading.Lock()

    def complete(self, *args, **kwargs):
        with self._lock:
            self.attempts += 1
            fail = self.failing() and self.rng.random() < self.rate
            self.injected += fail
        if fail:
            time.sleep(self.latency_s)                    # a throttled call still takes a round trip
            raise InjectedThrottling("Too many requests, please wait before trying again.")
        return self.model.complete(*args, **kwargs)


@dataclass
class Backoff:
    attempts: int = 4
    base_s: float = 0.2
    cap_s: float = 2.0
    jitter: bool = True                                    # "full jitter": spreads retries of many clients

    def delay(self, attempt: int, rng: random.Random) -> float:
        ceiling = min(self.cap_s, self.base_s * 2 ** (attempt - 1))
        return rng.uniform(0, ceiling) if self.jitter else ceiling


class RetryingModel:
    def __init__(self, model, backoff: Backoff, sleep: Callable[[float], None] = time.sleep, seed: int = 11):
        self.model, self.backoff, self.sleep = model, backoff, sleep
        self.model_id = model.model_id
        self.rng = random.Random(seed)
        self.retries = 0

    def complete(self, *args, **kwargs):
        for attempt in range(1, self.backoff.attempts + 1):
            try:
                return self.model.complete(*args, **kwargs)
            except Exception as exc:
                if error_name(exc) not in TRANSIENT or attempt == self.backoff.attempts:
                    raise
                self.retries += 1
                self.sleep(self.backoff.delay(attempt, self.rng))


@dataclass
class CircuitBreaker:
    """closed -> open after `threshold` failures in a row; open -> half_open after `cooldown_s`;
    half_open lets one probe through: success closes, failure opens again."""
    threshold: int = 3
    cooldown_s: float = 5.0
    clock: Callable[[], float] = time.monotonic
    state: str = "closed"
    failures: int = 0
    opened_at: float = 0.0
    transitions: list = field(default_factory=list)

    def allow(self) -> bool:
        if self.state == "open" and self.clock() - self.opened_at >= self.cooldown_s:
            self._move("half_open")
        return self.state != "open"

    def success(self) -> None:
        self.failures = 0
        if self.state != "closed":
            self._move("closed")

    def failure(self) -> None:
        self.failures += 1
        if self.state == "half_open" or self.failures >= self.threshold:
            self.opened_at = self.clock()
            if self.state != "open":
                self._move("open")

    def _move(self, state: str) -> None:
        self.transitions.append((round(self.clock(), 3), self.state, state))
        self.state = state


class BreakerModel:
    """Primary behind a circuit breaker; when the circuit is open, the fallback answers (or CircuitOpen)."""

    def __init__(self, primary, breaker: CircuitBreaker, fallback=None):
        self.primary, self.breaker, self.fallback = primary, breaker, fallback
        self.model_id = primary.model_id
        self.fallback_calls = self.short_circuited = 0

    def complete(self, *args, **kwargs):
        if self.breaker.allow():
            try:
                r = self.primary.complete(*args, **kwargs)
            except Exception as exc:
                if error_name(exc) not in TRANSIENT:
                    raise
                self.breaker.failure()
            else:
                self.breaker.success()
                return r
        else:
            self.short_circuited += 1
        if self.fallback is None:
            raise CircuitOpen("primary model unavailable and no fallback configured")
        self.fallback_calls += 1
        return self.fallback.complete(*args, **kwargs)
