import pytest
from src.utils import for_string, autocomplete, validation

# --- Utility Functions ---
# Make sure special characters are URL-safe for API requests
def test_to_ascii():
    assert for_string.to_ascii("Mönckebergstraße 1") == "Monckebergstrasse 1"
    assert for_string.to_ascii("Café & Bar") == "Cafe & Bar"


def test_make_api_safe():
    assert for_string.make_api_safe("München") == "Munchen"
    assert for_string.make_api_safe("Straße 1") == "Strasse+1"
    assert for_string.make_api_safe("Café & Bar") == "Cafe+%26+Bar"

# --- Address Suggestions ---
# Postcode suggestions come from the bundled dataset, no network needed
def test_suggest_postcodes_by_prefix():
    results = autocomplete.suggest_postcodes("1011")
    assert {"display": "10117 Berlin", "postcode": "10117", "city": "Berlin"} in results
    assert all(r["postcode"].startswith("1011") for r in results)


def test_suggest_postcodes_lists_every_town_of_a_postcode():
    towns = {r["city"] for r in autocomplete.suggest_postcodes("01945")}
    assert {"Ruhland", "Tettau", "Guteborn"} <= towns


def test_suggest_postcodes_caps_the_number_of_results():
    assert len(autocomplete.suggest_postcodes("8")) == autocomplete.MAX_SUGGESTIONS


@pytest.mark.parametrize("query", ["", "abc", "123456", "99999"])
def test_suggest_postcodes_without_matches(query):
    assert autocomplete.suggest_postcodes(query) == []


def test_postcode_index_prefix_search():
    index = autocomplete.PostcodeIndex([
        autocomplete.Place("80331", "München", 48.1, 11.6),
        autocomplete.Place("10117", "Berlin", 52.5, 13.4),
        autocomplete.Place("10115", "Berlin", 52.5, 13.4),
    ])
    assert [p.plz for p in index.starting_with("101")] == ["10115", "10117"]
    assert index.starting_with("2") == []

# Test fetching street suggestions
def test_fetch_street_suggestions(monkeypatch):
    class MockResponse:
        def raise_for_status(self): pass
        def json(self):
            return [
                {"address": {"road": "Hauptstrasse"}},
                {"address": {"road": "Nebenstrasse"}}
            ]
    monkeypatch.setattr("requests.get", lambda *a, **kw: MockResponse())
    results = autocomplete.fetch_street_suggestions("Haupt", "Berlin")
    assert {"display": "Hauptstrasse"} in results
    assert {"display": "Nebenstrasse"} in results
    
# Test address validation
def test_validate_address(monkeypatch):
    class MockResponse:
        def raise_for_status(self): pass
        def json(self): return [{}]
    monkeypatch.setattr("requests.get", lambda *a, **kw: MockResponse())
    assert validation.validate_address("Hauptstrasse", "5A", "10115", "Berlin") is True

    class MockResponseEmpty:
        def raise_for_status(self): pass
        def json(self): return []
    monkeypatch.setattr("requests.get", lambda *a, **kw: MockResponseEmpty())
    assert validation.validate_address("Fake", "1", "00000", "Nowhere") is False