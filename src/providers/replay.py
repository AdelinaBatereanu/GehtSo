"""
Replay mode: simulated providers that play back recorded offers.

The real provider APIs went offline in July 2025. Replay fetchers go through the same
ProviderFetcher flow as the real ones (attempts, retries, errors), but instead of calling an
API they wait for a realistic response time and return the offers recorded for the address.
Failures can be simulated per provider to show retries and the stale-cache fallback.
"""
from __future__ import annotations

import random
import time
from enum import Enum

from src.cache import OfferCache
from src.models import Address, Offer
from .base import PermanentProviderError, ProviderFetcher

# Typical response times of the real APIs, scaled down (Servus Speed really took about two minutes).
LATENCY_SECONDS = {
    "ByteMe": 0.8,
    "Ping Perfect": 1.2,
    "WebWunder": 1.5,
    "VerbynDich": 2.5,
    "Servus Speed": 4.0,
}
JITTER = 0.2  # +/- 20 %


class Behavior(str, Enum):
    NORMAL = "normal"
    FLAKY = "flaky"  # the first attempt fails, the retry succeeds
    DOWN = "down"    # every attempt fails


class ReplayFetcher(ProviderFetcher):
    retry_delay_seconds = 0.5

    def __init__(self, name: str, max_attempts: int, recordings: OfferCache,
                 behavior: Behavior = Behavior.NORMAL, latency_seconds: float | None = None):
        self.name = name
        self.max_attempts = max_attempts  # same retry policy as the real provider
        self.recordings = recordings
        self.behavior = behavior
        self.latency_seconds = LATENCY_SECONDS.get(name, 1.0) if latency_seconds is None else latency_seconds
        self._attempt = 0

    def fetch_raw(self, address: Address) -> list[Offer]:
        self._attempt += 1
        time.sleep(self.latency_seconds * random.uniform(1 - JITTER, 1 + JITTER))

        if self.behavior == Behavior.DOWN:
            raise ConnectionError("simulated outage")
        if self.behavior == Behavior.FLAKY and self._attempt == 1:
            raise ConnectionError("simulated temporary failure")

        recording = self.recordings.get(self.name, address)
        if recording is None:
            raise PermanentProviderError("no recorded response for this address (the real API is offline)")
        return recording.offers

    def parse(self, raw: list[Offer]) -> list[Offer]:
        return raw


def parse_simulation(value: str, provider_names: list[str]) -> dict[str, Behavior]:
    """Parse "ByteMe:down,WebWunder:flaky" into behaviors. Unknown providers or behaviors are ignored."""
    behaviors = {}
    for part in (value or "").split(","):
        name, _, behavior = part.partition(":")
        name, behavior = name.strip(), behavior.strip().lower()
        if name in provider_names and behavior in Behavior._value2member_map_:
            behaviors[name] = Behavior(behavior)
    return behaviors


def build_replay_providers(real_providers: list[ProviderFetcher], recordings: OfferCache,
                           behaviors: dict[str, Behavior] | None = None) -> list[ReplayFetcher]:
    """One replay fetcher per real provider, created per search so attempt counters aren't shared."""
    behaviors = behaviors or {}
    return [
        ReplayFetcher(p.name, p.max_attempts, recordings, behaviors.get(p.name, Behavior.NORMAL))
        for p in real_providers
    ]
