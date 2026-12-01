import pytest
from unittest.mock import patch

from src.app import app

@pytest.fixture
# Create a test client for the Flask application
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

# Tests for the Flask application
# Check if the index page loads correctly
def test_index(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"enter your address to start comparing" in response.data.lower()

# Test the /autocomplete endpoint for plz suggestions
def test_autocomplete_plz(client):
    with patch("src.app.autocomplete.suggest_postcodes") as mock_fetch:
        mock_fetch.return_value = [{"display": "10115 Berlin", "postcode": "10115", "city": "Berlin"}]
        response = client.get("/autocomplete?q=1011&field=plz")
        assert response.status_code == 200
        assert b"10115 Berlin" in response.data

# Test if /autocomplete endpint returns and error an invalid (empty) query
def test_autocomplete_invalid(client):
    response = client.get("/autocomplete?q=&field=plz")
    assert response.status_code == 400

# Street suggestions need a postcode or a town to search in
def test_autocomplete_street(client):
    with patch("src.app.autocomplete.fetch_street_suggestions") as mock_fetch:
        mock_fetch.return_value = [{"display": "Unter den Linden"}]
        response = client.get("/autocomplete?q=Unter&field=street&plz=10117")
        assert response.status_code == 200
        mock_fetch.assert_called_once_with("Unter", "10117", "")
    assert client.get("/autocomplete?q=Unter&field=street").status_code == 400

# Test that /offers streams the search events as NDJSON, one JSON object per line
def test_offers_streams_ndjson_events(client, monkeypatch):
    import json

    from src.models import Offer
    from src.offer_service import ProviderResult, Source

    offer = Offer(provider="Fake", name="Plan", speed_mbps=100, cost_eur=40.0, duration_months=24,
                  connection_type="dsl")
    monkeypatch.setattr("src.app.validation.validate_address", lambda *a: True)
    monkeypatch.setattr("src.app.offer_service._run",
                        lambda *args: iter([ProviderResult("Fake", Source.LIVE, offers=[offer])]))
    response = client.get("/offers?street=Hauptstrasse&house_number=5A&plz=10115&city=Berlin")
    assert response.status_code == 200
    events = [json.loads(line) for line in response.data.decode().split("\n") if line]
    assert [e["type"] for e in events] == ["search_started", "provider_result", "offer", "search_done"]
    assert events[2]["offer"]["cost_first_years_eur"] == 40.0
    assert events[3]["total_offers"] == 1


# Test that /offers rejects incomplete addresses
def test_offers_requires_all_fields(client):
    response = client.get("/offers?street=Hauptstrasse&plz=10115&city=Berlin")
    assert response.status_code == 400


# The index page lists the demo addresses for the "no offers" notice
def test_index_lists_demo_addresses(client):
    response = client.get("/")
    assert b"Unter den Linden 77, 10117 Berlin" in response.data
    assert b'id="offline-notice"' in response.data


# The developer view renders and lists every provider
def test_dev_page(client):
    response = client.get("/dev")
    assert response.status_code == 200
    for name in (b"ByteMe", b"Ping Perfect", b"Servus Speed", b"VerbynDich", b"WebWunder"):
        assert name in response.data


# Clearing the cache only touches the runtime cache, and only in replay mode
def test_dev_clear_cache(client, monkeypatch, tmp_path):
    from src.cache import OfferCache
    from src.models import Address, Offer

    cache = OfferCache(tmp_path, ttl_seconds=60)
    cache.put("Fake", Address("A", "1", "10115", "Berlin"),
              [Offer(provider="Fake", name="P", speed_mbps=1, cost_eur=1.0, duration_months=1, connection_type="dsl")])
    monkeypatch.setattr("src.app.offer_service.cache", cache)
    monkeypatch.setattr("src.app.config.PROVIDER_MODE", "replay")
    assert client.post("/dev/cache/clear").get_json() == {"removed": 1}

    monkeypatch.setattr("src.app.config.PROVIDER_MODE", "live")
    assert client.post("/dev/cache/clear").status_code == 403
