"""VerbynDich: paginated API where the offer details are only available as German free text."""
import re

import requests

from src import config
from src.models import Address, Offer, promo_price
from .base import ProviderFetcher

BASE_URL = "https://verbyndich.gendev7.check24.fun/check24/data"
MAX_PAGES = 100  # safety net in case the API never reports the last page


def _match(pattern: str, text: str, convert=str):
    m = re.search(pattern, text)
    return convert(m.group(1)) if m else None


def parse_description(desc: str) -> dict:
    """Extract the offer fields from the description text with regular expressions."""
    cost = _match(r"Für nur (\d+)€ im Monat", desc, float)
    percent = _match(r"einen Rabatt von (\d+)%", desc, int)
    max_discount = _match(r"Rabatt beträgt (\d+)€", desc, float)
    promo_months = _match(r"monatliche Rechnung bis zum (\d+)\. Monat", desc, int)
    connection_type = _match(r"(\w+)-Verbindung", desc)

    promo = None
    if percent is not None and cost is not None:
        promo = promo_price(cost, percent=percent, fixed_eur=max_discount, months=promo_months or 24)

    return {
        "cost_eur": cost,
        "connection_type": connection_type.lower() if connection_type else None,
        "speed_mbps": _match(r"einer Geschwindigkeit von (\d+) Mbit/s", desc, int),
        "tv": _match(r"folgende Fernsehsender enthalten (\w+)\.", desc),
        "duration_months": _match(r"Mindestvertragslaufzeit (\d+) Monate", desc, int),
        "max_age": _match(r"nur für Personen unter (\d+) Jahren", desc, int),
        "limit_from_gb": _match(r"Ab (\d+)GB pro Monat wird die Geschwindigkeit gedrosselt", desc, int),
        "voucher_fixed_eur": max_discount,
        "voucher_percent": percent,
        "promo_price_eur": promo,
        "after_two_years_eur": _match(r"Monat beträgt der monatliche Preis (\d+)€", desc, float),
    }


class VerbynDichFetcher(ProviderFetcher):
    name = "VerbynDich"

    def fetch_raw(self, address: Address) -> list[dict]:
        body = ";".join([address.street, address.house_number, address.city, address.plz])
        pages = []
        with requests.Session() as session:
            for page in range(MAX_PAGES):
                response = session.post(
                    BASE_URL,
                    params={"apiKey": config.VERBYNDICH_API_KEY, "page": page},
                    data=body,
                    allow_redirects=False,
                    timeout=10,
                )
                response.raise_for_status()
                data = response.json()
                pages.append(data)
                if data.get("last", True):
                    break
        return pages

    def parse(self, raw: list[dict]) -> list[Offer]:
        offers = []
        for page in raw:
            if not page.get("valid", False):
                continue
            fields = parse_description(page["description"])
            offers.append(Offer(provider=self.name, name=page["product"], **fields))
        return offers
