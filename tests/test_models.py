import math

import pytest

from src.models import Address, Installation, Offer, promo_price


def make_offer(**overrides) -> Offer:
    base = dict(provider="P", name="Plan", speed_mbps=100, cost_eur=40.0, duration_months=24, connection_type="dsl")
    return Offer(**{**base, **overrides})


# --- promo_price ---

def test_promo_price_percent_only():
    assert promo_price(40.0, percent=10) == pytest.approx(36.0)


def test_promo_price_fixed_is_spread_over_24_months():
    assert promo_price(40.0, fixed_eur=48.0) == pytest.approx(38.0)


def test_promo_price_percent_capped_by_fixed_amount():
    # 10% of 40€ for 24 months would be 96€, the cap is 48€
    assert promo_price(40.0, percent=10, fixed_eur=48.0) == pytest.approx(38.0)
    # below the cap the percentage applies
    assert promo_price(40.0, percent=10, fixed_eur=200.0) == pytest.approx(36.0)


def test_promo_price_without_voucher():
    assert promo_price(40.0) is None


# --- Offer ---

def test_offer_to_dict_has_fields_the_frontend_uses():
    data = make_offer(promo_price_eur=35.0, installation=Installation.OPTIONAL).to_dict()
    assert data["cost_first_years_eur"] == 35.0
    assert data["after_two_years_eur"] == 40.0  # falls back to the regular price
    assert data["installation"] == "optional"
    assert data["installation_included"] is True


def test_offer_from_legacy_cache_dict():
    legacy = {"provider": "P", "name": "Plan", "speed_mbps": 100, "cost_eur": 40.0, "duration_months": 24,
              "connection_type": "dsl", "max_age": math.nan, "limit_from_gb": 250.0,
              "installation_included": True, "product_id": "410", "min_order_value_eur": math.nan}
    offer = Offer.from_dict(legacy)
    assert offer.max_age is None
    assert offer.limit_from_gb == 250 and isinstance(offer.limit_from_gb, int)
    assert offer.installation == Installation.INCLUDED


def test_offer_round_trips_through_dict():
    offer = make_offer(installation=Installation.OPTIONAL, tv="TV", promo_price_eur=33.3)
    assert Offer.from_dict(offer.to_dict()) == offer


# --- Address ---

def test_sanitized_address_is_plain_ascii_not_url_encoded():
    address = Address("Unter den Linden", "77", "10117", "Frankfurt am Main").sanitized()
    assert (address.street, address.city) == ("Unter den Linden", "Frankfurt am Main")
    assert Address("Mönckebergstraße", "1", "20095", "Hamburg").sanitized().street == "Monckebergstrasse"


def test_cache_key_is_the_same_before_and_after_sanitizing():
    raw = Address("Mönckebergstraße", "1", "20095", "Hamburg")
    assert raw.cache_key() == raw.sanitized().cache_key()


def test_cache_key_is_stable():
    a = Address("Hauptstrasse", "5A", "10115", "Berlin")
    assert a.cache_key() == Address("Hauptstrasse", "5A", "10115", "Berlin").cache_key()
    assert a.cache_key() != Address("Hauptstrasse", "5B", "10115", "Berlin").cache_key()
