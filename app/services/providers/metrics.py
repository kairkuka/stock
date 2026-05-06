"""In-memory provider health metrics.

One ProviderStats object per provider, accumulated across all ingestion runs
in the lifetime of the process.  Thread-safe: all mutations happen on the
asyncio event-loop thread (FastAPI + AsyncIOScheduler share the same loop).

Accessed via GET /providers/health.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class ProviderStats:
    provider: str
    success_count: int = 0
    error_count:   int = 0
    empty_count:   int = 0
    _total_latency_ms: float = field(default=0.0, repr=False)
    last_error:        Optional[str]      = field(default=None)
    last_checked_at:   Optional[datetime] = field(default=None)

    # ── computed ──────────────────────────────────────────────────────────────

    @property
    def total_calls(self) -> int:
        return self.success_count + self.error_count + self.empty_count

    @property
    def success_rate(self) -> float:
        return self.success_count / self.total_calls if self.total_calls else 0.0

    @property
    def avg_latency_ms(self) -> float:
        denom = self.success_count + self.empty_count
        return self._total_latency_ms / denom if denom else 0.0

    # ── mutators ──────────────────────────────────────────────────────────────

    def record_success(self, latency_ms: float) -> None:
        self.success_count += 1
        self._total_latency_ms += latency_ms
        self.last_checked_at = datetime.now(timezone.utc)

    def record_error(self, error: str, latency_ms: float = 0.0) -> None:
        self.error_count += 1
        self.last_error = str(error)[:500]
        self.last_checked_at = datetime.now(timezone.utc)

    def record_empty(self, latency_ms: float) -> None:
        self.empty_count += 1
        self._total_latency_ms += latency_ms
        self.last_checked_at = datetime.now(timezone.utc)


# Module-level registry — single source of truth per process.
_REGISTRY: dict[str, ProviderStats] = {}


def get_stats(provider_name: str) -> ProviderStats:
    if provider_name not in _REGISTRY:
        _REGISTRY[provider_name] = ProviderStats(provider=provider_name)
    return _REGISTRY[provider_name]


def all_stats() -> list[ProviderStats]:
    return list(_REGISTRY.values())
