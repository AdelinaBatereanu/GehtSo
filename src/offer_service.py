"""Coordinates cache, providers and cleanup for one search."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterator

from src.cache import OfferCache
from src.models import Address, Offer
from src.offer_processing import clean_offers
from src.providers.base import ProviderError, ProviderFetcher

logger = logging.getLogger(__name__)


class Source(str, Enum):
    CACHE = "cache"            # fresh cache hit, provider not contacted
    LIVE = "live"              # fetched from the provider API
    STALE_CACHE = "stale_cache"  # provider failed, an expired cache entry was served instead
    NONE = "none"              # provider failed and nothing was cached


@dataclass
class ProviderResult:
    """What happened for one provider during a search. Also the basis for the developer view."""
    provider: str
    source: Source
    offers: list[Offer] = field(default_factory=list)
    raw_count: int = 0        # offers before cleanup
    duration_ms: int = 0
    attempts: int = 0
    cache_age_seconds: float | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "source": self.source.value,
            "raw_count": self.raw_count,
            "count": len(self.offers),
            "duration_ms": self.duration_ms,
            "attempts": self.attempts,
            "cache_age_seconds": round(self.cache_age_seconds) if self.cache_age_seconds is not None else None,
            "error": self.error,
        }


class OfferService:
    def __init__(self, providers: list[ProviderFetcher], cache: OfferCache, mode: str = "live"):
        self.providers = providers
        self.cache = cache
        self.mode = mode

    def search_events(self, address: Address, providers: list[ProviderFetcher] | None = None,
                      force_refresh: bool = False) -> Iterator[dict]:
        """
        The search as a stream of events, sent to the browser as NDJSON:
        search_started, then per provider a provider_result followed by its offers, then search_done.
        """
        providers = providers or self.providers
        start = time.perf_counter()
        yield {"type": "search_started", "mode": self.mode, "providers": [p.name for p in providers]}

        total, failed = 0, []
        for result in self.search(address, providers, force_refresh):
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            yield {"type": "provider_result", "elapsed_ms": elapsed_ms, **result.to_dict()}
            for offer in result.offers:
                yield {"type": "offer", "offer": offer.to_dict()}
            total += len(result.offers)
            if result.error:
                failed.append(result.provider)

        yield {"type": "search_done", "elapsed_ms": int((time.perf_counter() - start) * 1000),
               "total_offers": total, "failed_providers": failed}

    def search(self, address: Address, providers: list[ProviderFetcher] | None = None,
               force_refresh: bool = False) -> Iterator[ProviderResult]:
        """
        Query all providers in parallel and yield each result as soon as it is ready.
        force_refresh skips fresh cache entries (they are still used as fallback if a provider fails).
        """
        providers = providers or self.providers
        pool = ThreadPoolExecutor(max_workers=len(providers))
        try:
            futures = [pool.submit(self._get_offers, provider, address, force_refresh) for provider in providers]
            for future in as_completed(futures):
                yield future.result()
        finally:
            # If the client disconnects mid-stream, don't wait for slow providers.
            pool.shutdown(wait=False, cancel_futures=True)

    def _get_offers(self, provider: ProviderFetcher, address: Address, force_refresh: bool) -> ProviderResult:
        start = time.perf_counter()
        result = self._resolve(provider, address, force_refresh)
        result.duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info("[%s] %s: %d offers (%d before cleanup) in %d ms",
                    result.provider, result.source.value, len(result.offers), result.raw_count, result.duration_ms)
        return result

    def _resolve(self, provider: ProviderFetcher, address: Address, force_refresh: bool) -> ProviderResult:
        cached = self.cache.get(provider.name, address)
        if cached and self.cache.is_fresh(cached) and not force_refresh:
            return ProviderResult(provider.name, Source.CACHE, offers=clean_offers(cached.offers),
                                  raw_count=len(cached.offers), cache_age_seconds=cached.age_seconds)
        try:
            fetched = provider.fetch(address)
        except ProviderError as exc:
            if cached:
                return ProviderResult(provider.name, Source.STALE_CACHE, offers=clean_offers(cached.offers),
                                      raw_count=len(cached.offers), attempts=exc.attempts,
                                      cache_age_seconds=cached.age_seconds, error=exc.message)
            return ProviderResult(provider.name, Source.NONE, attempts=exc.attempts, error=exc.message)

        offers = clean_offers(fetched.offers)
        self.cache.put(provider.name, address, offers)
        return ProviderResult(provider.name, Source.LIVE, offers=offers,
                              raw_count=len(fetched.offers), attempts=fetched.attempts)
