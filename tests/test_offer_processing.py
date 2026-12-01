from src.models import Installation, Offer
from src.offer_processing import clean_offers


def make_offer(**overrides) -> Offer:
    base = dict(provider="P", name="Plan", speed_mbps=100, cost_eur=40.0, duration_months=24, connection_type="dsl")
    return Offer(**{**base, **overrides})


def test_exact_duplicates_are_removed():
    a, b = make_offer(name="A"), make_offer(name="B")
    assert clean_offers([a, b, a]) == [a, b]


def test_installation_variants_are_merged_into_optional():
    with_install = make_offer(installation=Installation.INCLUDED)
    without = make_offer(installation=Installation.NOT_INCLUDED)
    [merged] = clean_offers([with_install, without])
    assert merged.installation == Installation.OPTIONAL


def test_offers_differing_in_more_than_installation_are_kept_apart():
    a = make_offer(installation=Installation.INCLUDED, cost_eur=45.0)
    b = make_offer(installation=Installation.NOT_INCLUDED)
    assert len(clean_offers([a, b])) == 2


def test_cleanup_is_idempotent():
    offers = [make_offer(installation=Installation.INCLUDED), make_offer(), make_offer(name="X")]
    once = clean_offers(offers)
    assert clean_offers(once) == once
