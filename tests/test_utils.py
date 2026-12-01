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

# --- Street suggestions (Photon) ---
def _street(name, postcode, city, countrycode="DE"):
    return {"properties": {"name": name, "postcode": postcode, "city": city, "countrycode": countrycode}}


@pytest.fixture
def photon(monkeypatch):
    """Fakes Photon: set .features to what it should answer, read .params for what it was asked."""
    import requests

    class FakePhoton:
        features = []
        params = None
        error = None

    def fake_get(url, params=None, **kwargs):
        if FakePhoton.error:
            raise FakePhoton.error
        FakePhoton.params = params

        class Response:
            def raise_for_status(self): pass
            def json(self): return {"features": FakePhoton.features}
        return Response()

    monkeypatch.setattr(requests, "get", fake_get)
    return FakePhoton


def test_street_suggestions_stay_in_the_chosen_postcode_or_town(photon):
    photon.features = [
        _street("Friedrichstraße", "10969", "Berlin"),
        _street("Friedrichstraße", "10117", "Berlin"),
        _street("Friedrichstraße", "15537", "Erkner"),
        _street("Friedrichsplatz", "10117", "Berlin"),
        _street("Friedrichstraße", "10117", "Berlin", countrycode="PL"),
    ]
    results = autocomplete.fetch_street_suggestions("Fried", plz="10117", city="Berlin")
    # Streets in the postcode come first, other streets of the town after, each name once
    assert results == [{"display": "Friedrichstraße"}, {"display": "Friedrichsplatz"}]


def test_street_suggestions_search_around_the_postcode(photon):
    autocomplete.fetch_street_suggestions("Unter", plz="10117", city="")
    assert photon.params["q"] == "Unter"
    assert photon.params["layer"] == "street"
    assert (photon.params["lat"], photon.params["lon"]) == (52.517, 13.387)
    min_lon, min_lat, max_lon, max_lat = map(float, photon.params["bbox"].split(","))
    assert min_lon < 13.387 < max_lon and min_lat < 52.517 < max_lat


def test_street_suggestions_for_a_town_without_postcode(photon):
    photon.features = [_street("Marienplatz", "80331", "München"), _street("Marienplatz", "83512", "Wasserburg")]
    results = autocomplete.fetch_street_suggestions("Marien", city="München")
    assert photon.params["q"] == "Marien München"
    assert results == [{"display": "Marienplatz"}]


def test_street_suggestions_are_empty_when_photon_fails(photon):
    import requests
    photon.error = requests.Timeout("too slow")
    assert autocomplete.fetch_street_suggestions("Haupt", plz="10117") == []


def test_street_suggestions_need_a_postcode_or_town(photon):
    assert autocomplete.fetch_street_suggestions("Haupt") == []
    assert photon.params is None


def test_postcode_index_find_prefers_the_given_town():
    index = autocomplete.postcode_index()
    assert index.find("01945", "ruhland").city == "Ruhland"
    assert index.find("01945").plz == "01945"
    assert index.find("0194") is None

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