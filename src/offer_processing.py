"""Cleanup applied to every provider's offers, whether they come from the API or the cache."""
from dataclasses import replace

from src.models import Installation, Offer


def remove_duplicates(offers: list[Offer]) -> list[Offer]:
    """Drop offers that are identical in every field, keeping the first occurrence and the order."""
    return list(dict.fromkeys(offers))


def merge_installation_variants(offers: list[Offer]) -> list[Offer]:
    """
    Some providers list the same plan twice: once with and once without installation, everything
    else identical. Those pairs are merged into a single offer with installation "optional".
    """
    variants: dict[Offer, set[Installation]] = {}
    for offer in offers:
        key = replace(offer, installation=Installation.NOT_INCLUDED)
        variants.setdefault(key, set()).add(offer.installation)

    merged = []
    for key, installations in variants.items():
        if installations == {Installation.INCLUDED, Installation.NOT_INCLUDED} or Installation.OPTIONAL in installations:
            merged.append(replace(key, installation=Installation.OPTIONAL))
        else:
            merged.append(replace(key, installation=installations.pop()))
    return merged


def clean_offers(offers: list[Offer]) -> list[Offer]:
    return merge_installation_variants(remove_duplicates(offers))
