
import pytest

from src.cache import OfferCache
from src.models import Address, Offer
from src.offer_service import OfferService, Source
from src.providers.base import PermanentProviderError, ProviderFetcher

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


def test_search_events_report_each_provider_and_a_summary(cache):
    service = OfferService([FakeProvider(offers=[OFFER, OFFER])], cache, mode="live")
    events = list(service.search_events(ADDRESS))
    assert [e["type"] for e in events] == ["search_started", "request_sent", "attempt_succeeded",
                                           "provider_result", "offer", "search_done"]
    assert events[0]["providers"] == ["Fake"] and events[0]["mode"] == "live"
    assert events[1]["provider"] == "Fake" and "elapsed_ms" in events[1]
    assert events[3]["raw_count"] == 2 and events[3]["count"] == 1 and events[3]["source"] == "live"
    assert events[5] == {**events[5], "total_offers": 1, "failed_providers": []}


def test_search_events_list_failed_providers(cache):
    events = list(OfferService([FakeProvider(fail=True)], cache).search_events(ADDRESS))
    assert events[-1]["failed_providers"] == ["Fake"]
    assert events[-1]["total_offers"] == 0


def test_permanent_errors_are_not_retried(cache):
    class NoData(FakeProvider):
        def fetch_raw(self, address):
            self.calls += 1
            raise PermanentProviderError("no data for this address")

    provider = NoData()
    result = run(provider, cache)
    assert provider.calls == 1 and result.attempts == 1
    assert "no data" in result.error


def test_attempt_events_arrive_before_the_provider_result(cache):
    class Flaky(FakeProvider):
        def fetch_raw(self, address):
            self.calls += 1
            if self.calls == 1:
                raise ConnectionError("first attempt fails")
            return [OFFER]

    events = list(OfferService([Flaky()], cache).search_events(ADDRESS))
    assert [e["type"] for e in events][1:5] == ["request_sent", "attempt_failed", "request_sent", "attempt_succeeded"]
    assert events[2]["error"] == "first attempt fails"


def test_cache_hit_sends_no_request(cache):
    cache.put("Fake", ADDRESS, [OFFER])
    events = list(OfferService([FakeProvider()], cache).search_events(ADDRESS))
    assert "request_sent" not in [e["type"] for e in events]
