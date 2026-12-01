
import pytest

from src.cache import OfferCache
from src.models import Address, Offer
from src.offer_service import OfferService, Source
from src.providers.base import ProviderFetcher

ADDRESS = Address("Hauptstrasse", "5A", "10115", "Berlin")
OFFER = Offer(provider="Fake", name="Plan", speed_mbps=100, cost_eur=40.0, duration_months=24, connection_type="dsl")


class FakeProvider(ProviderFetcher):
    name = "Fake"
    retry_delay_seconds = 0

    def __init__(self, offers=None, fail=False):
        self.offers = offers or []
        self.fail = fail
        self.calls = 0

    def fetch_raw(self, address):
        self.calls += 1
        if self.fail:
            raise ConnectionError("provider down")
        return self.offers

    def parse(self, raw):
        return raw


@pytest.fixture
def cache(tmp_path):
    return OfferCache(tmp_path, ttl_seconds=60)


def run(provider, cache):
    [result] = list(OfferService([provider], cache).search(ADDRESS))
    return result


def test_live_fetch_is_cleaned_and_cached(cache):
    provider = FakeProvider(offers=[OFFER, OFFER])
    result = run(provider, cache)
    assert result.source == Source.LIVE
    assert result.raw_count == 2 and result.offers == [OFFER]
    assert cache.get("Fake", ADDRESS).offers == [OFFER]


def test_fresh_cache_skips_provider(cache):
    cache.put("Fake", ADDRESS, [OFFER])
    provider = FakeProvider(fail=True)
    result = run(provider, cache)
    assert result.source == Source.CACHE
    assert provider.calls == 0


def test_stale_cache_is_served_when_provider_fails(cache):
    cache.put("Fake", ADDRESS, [OFFER])
    cache.ttl_seconds = -1  # every entry counts as expired
    provider = FakeProvider(fail=True)
    result = run(provider, cache)
    assert result.source == Source.STALE_CACHE
    assert result.offers == [OFFER]
    assert "provider down" in result.error
    assert result.attempts == provider.max_attempts == provider.calls


def test_failure_without_cache_reports_error(cache):
    result = run(FakeProvider(fail=True), cache)
    assert result.source == Source.NONE
    assert result.offers == [] and result.error
