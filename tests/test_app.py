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
    with patch("src.app.autocomplete.fetch_plz_suggestions") as mock_fetch:
        mock_fetch.return_value = [{"display": "10115 Berlin", "postcode": "10115", "city": "Berlin"}]
        response = client.get("/autocomplete?q=1011&field=plz")
        assert response.status_code == 200
        assert b"10115 Berlin" in response.data

# Test if /autocomplete endpint returns and error an invalid (empty) query
def test_autocomplete_invalid(client):
    response = client.get("/autocomplete?q=&field=plz")
    assert response.status_code == 400

# Test that /offers streams the search events as NDJSON, one JSON object per line
def test_offers_streams_ndjson_events(client, monkeypatch):
    import json

    from src.models import Offer
    from src.offer_service import ProviderResult, Source

    offer = Offer(provider="Fake", name="Plan", speed_mbps=100, cost_eur=40.0, duration_months=24,
                  connection_type="dsl")
    monkeypatch.setattr("src.app.validation.validate_address", lambda *a: True)
    monkeypatch.setattr("src.app.offer_service.search",
                        lambda address, providers=None, force_refresh=False: iter([ProviderResult("Fake", Source.LIVE, offers=[offer])]))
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
