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

# Test the creation and retrieval of a snapshot
def test_share_and_view_snapshot(client):
    # Create a snapshot
    offers = [{"provider": "Test", "name": "Test Offer"}]
    response = client.post("/share", json={"offers": offers, "filters": {}})
    assert response.status_code == 201
    data = response.get_json()
    assert "share_url" in data

    # Extract snapshot_id from URL
    snapshot_id = data["share_url"].split("/")[-1]
    # View the snapshot
    response = client.get(f"/share/{snapshot_id}")
    assert response.status_code == 200
    assert b"Test Offer" in response.data

# Test if /share endpoint returns an error if no offers are provided
def test_share_missing_offers(client):
    response = client.post("/share", json={"filters": {}})
    assert response.status_code == 400

# Test that /offers streams one JSON object per line, built from the offer service results
def test_offers_streams_ndjson(client, monkeypatch):
    from src.models import Offer
    from src.offer_service import ProviderResult, Source

    offer = Offer(provider="Fake", name="Plan", speed_mbps=100, cost_eur=40.0, duration_months=24,
                  connection_type="dsl")
    monkeypatch.setattr("src.app.validation.validate_address", lambda *a: True)
    monkeypatch.setattr("src.app.offer_service.search",
                        lambda address: iter([ProviderResult("Fake", Source.LIVE, offers=[offer, offer])]))
    response = client.get("/offers?street=Hauptstrasse&house_number=5A&plz=10115&city=Berlin")
    assert response.status_code == 200
    lines = [line for line in response.data.decode().split("\n") if line]
    assert len(lines) == 2
    assert '"cost_first_years_eur": 40.0' in lines[0]


# Test that /offers rejects incomplete addresses
def test_offers_requires_all_fields(client):
    response = client.get("/offers?street=Hauptstrasse&plz=10115&city=Berlin")
    assert response.status_code == 400
