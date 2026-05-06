"""Async token-bucket rate limiter — one shared bucket per provider.

All coroutines in the same process share the same quota. acquire() suspends
the caller until a token is available; it never drops or skips a request.

Free-tier defaults (conservative):
  TwelveData    8  req/min  burst 2
  Alpha Vantage 5  req/min  burst 1   (strict — only 25 req/day total)
  FRED         20  req/min  burst 4
  Frankfurter  30  req/min  burst 5   (public, no hard limit; be polite)
  CoinGecko    10  req/min  burst 3
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

# (tokens_per_second, burst_capacity)
_RATES: dict[str, tuple[float, float]] = {
    "twelve_data":   (8  / 60, 2),
    "alpha_vantage": (5  / 60, 1),
    "fred":          (20 / 60, 4),
    "frankfurter":   (30 / 60, 5),
    "coingecko":     (10 / 60, 3),
}
_DEFAULT_RATE: tuple[float, float] = (10 / 60, 2)


@dataclass
class _TokenBucket:
    rate: float      # tokens per second
    capacity: float  # max tokens (burst size)
    _tokens: float = field(init=False)
    _last: float = field(init=False)
    _lock: asyncio.Lock = field(init=False, default_factory=asyncio.Lock)

    def __post_init__(self) -> None:
        self._tokens = self.capacity
        self._last = time.monotonic()

    async def acquire(self) -> None:
        """Block until one token is available, then consume it."""
        while True:
            async with self._lock:
                now = time.monotonic()
                self._tokens = min(
                    self.capacity,
                    self._tokens + (now - self._last) * self.rate,
                )
                self._last = now
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                wait = (1.0 - self._tokens) / self.rate
            # Release lock while sleeping so other coroutines can check/update
            await asyncio.sleep(wait)


# Module-level singleton buckets — shared across all coroutines in this process.
_BUCKETS: dict[str, _TokenBucket] = {}


def get_limiter(provider_name: str) -> _TokenBucket:
    """Return (creating if needed) the rate-limiter bucket for a provider."""
    if provider_name not in _BUCKETS:
        rate, cap = _RATES.get(provider_name, _DEFAULT_RATE)
        _BUCKETS[provider_name] = _TokenBucket(rate=rate, capacity=cap)
    return _BUCKETS[provider_name]
