from pathlib import Path

from src import config
from src.cache import OfferCache
from src.models import Address, Offer

ADDRESS = Address("Hauptstrasse", "5A", "10115", "Berlin")
OFFER = Offer(provider="Fake", name="Plan", speed_mbps=100, cost_eur=40.0, duration_months=24, connection_type="dsl")


def test_put_then_get_returns_the_offers(tmp_path):
    cache = OfferCache(tmp_path, ttl_seconds=60)
    cache.put("Fake", ADDRESS, [OFFER])
    entry = cache.get("Fake", ADDRESS)
    assert entry.offers == [OFFER]
    assert cache.is_fresh(entry)


def test_missing_and_unreadable_entries_return_none(tmp_path):
    cache = OfferCache(tmp_path, ttl_seconds=60)
    assert cache.get("Fake", ADDRESS) is None
    (tmp_path / f"Fake_{ADDRESS.cache_key()}.json").write_text("not json")
    assert cache.get("Fake", ADDRESS) is None


def test_empty_results_are_not_written(tmp_path):
    cache = OfferCache(tmp_path, ttl_seconds=60)
    cache.put("Fake", ADDRESS, [])
    assert list(tmp_path.iterdir()) == []


def test_demo_addresses_hit_the_committed_cache():
    """Changing how cache keys are computed would silently break the demo."""
    cache = OfferCache(config.RECORDINGS_DIR, ttl_seconds=0)
    key = Address("Unter den Linden", "77", "10117", "Berlin").sanitized().cache_key()
    assert (Path(config.RECORDINGS_DIR) / f"ByteMe_{key}.json").exists()
    assert cache.get("ByteMe", Address("Unter den Linden", "77", "10117", "Berlin").sanitized()).offers


def test_clear_removes_all_entries(tmp_path):
    cache = OfferCache(tmp_path, ttl_seconds=60)
    cache.put("Fake", ADDRESS, [OFFER])
    cache.put("Other", ADDRESS, [OFFER])
    assert cache.clear() == 2
    assert cache.get("Fake", ADDRESS) is None
