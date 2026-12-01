import pytest

from src.cache import OfferCache
from src.models import Address, Offer
from src.offer_service import OfferService, Source
from src.providers.fetch_byteme import ByteMeFetcher
from src.providers.replay import Behavior, ReplayFetcher, build_replay_providers, parse_simulation

ADDRESS = Address("Hauptstrasse", "5A", "10115", "Berlin")
OFFER = Offer(provider="ByteMe", name="Plan", speed_mbps=100, cost_eur=40.0, duration_months=24,
              connection_type="dsl")


@pytest.fixture
def recordings(tmp_path):
    cache = OfferCache(tmp_path / "recordings", ttl_seconds=0)
    cache.put("ByteMe", ADDRESS, [OFFER])
    return cache


@pytest.fixture
def runtime_cache(tmp_path):
    return OfferCache(tmp_path / "runtime", ttl_seconds=600)


def replay(recordings, behavior=Behavior.NORMAL, max_attempts=2):
    real = ByteMeFetcher()
    real.max_attempts = max_attempts
    fetcher = ReplayFetcher(real, recordings, behavior, latency_seconds=0)
    fetcher.retry_delay_seconds = 0
    return fetcher


def run(service, providers, **kwargs):
    [result] = list(service.search(ADDRESS, providers, **kwargs))
    return result


def test_replays_recorded_offers_as_a_live_fetch(recordings, runtime_cache):
    result = run(OfferService([], runtime_cache), [replay(recordings)])
    assert result.source == Source.LIVE and result.offers == [OFFER] and result.attempts == 1


def test_second_search_is_served_from_runtime_cache(recordings, runtime_cache):
    service = OfferService([], runtime_cache)
    run(service, [replay(recordings)])
    assert run(service, [replay(recordings)]).source == Source.CACHE


def test_flaky_provider_succeeds_on_retry(recordings, runtime_cache):
    result = run(OfferService([], runtime_cache), [replay(recordings, Behavior.FLAKY)])
    assert result.source == Source.LIVE and result.attempts == 2


def test_flaky_provider_without_retries_fails(recordings, runtime_cache):
    result = run(OfferService([], runtime_cache), [replay(recordings, Behavior.FLAKY, max_attempts=1)])
    assert result.source == Source.NONE


def test_down_provider_falls_back_to_stale_cache_on_refresh(recordings, runtime_cache):
    service = OfferService([], runtime_cache)
    run(service, [replay(recordings)])
    result = run(service, [replay(recordings, Behavior.DOWN)], force_refresh=True)
    assert result.source == Source.STALE_CACHE
    assert result.offers == [OFFER] and "simulated outage" in result.error


def test_address_without_recording_fails_without_retrying(recordings, runtime_cache):
    fetcher = replay(recordings)
    [result] = list(OfferService([], runtime_cache).search(Address("Other", "1", "10115", "Berlin"), [fetcher]))
    assert result.source == Source.NONE and result.attempts == 1
    assert "no recorded response" in result.error


def test_parse_simulation_ignores_unknown_entries():
    names = ["ByteMe", "WebWunder"]
    assert parse_simulation("ByteMe:down, WebWunder:FLAKY,Nope:down,ByteMe:explode", names) == {
        "ByteMe": Behavior.DOWN, "WebWunder": Behavior.FLAKY}
    assert parse_simulation("", names) == {}


def test_replay_providers_mirror_real_retry_policy(recordings):
    from src.providers.registry import PROVIDERS
    replayed = build_replay_providers(PROVIDERS, recordings, {"ByteMe": Behavior.DOWN})
    assert [p.name for p in replayed] == [p.name for p in PROVIDERS]
    assert [p.max_attempts for p in replayed] == [p.max_attempts for p in PROVIDERS]
    assert replayed[0].behavior == Behavior.DOWN


def test_replay_shows_the_real_request_as_not_sent(recordings):
    events = []
    replay(recordings).fetch(ADDRESS, on_event=events.append)
    sent, succeeded = events
    assert sent["sent"] is False
    assert sent["requests"] == [r.to_public() for r in ByteMeFetcher().describe_requests(ADDRESS)]
    assert succeeded["response"] == "recorded response: 1 offers"
