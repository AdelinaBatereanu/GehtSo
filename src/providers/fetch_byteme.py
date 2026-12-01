"""ByteMe: REST API returning CSV. The API is known to return duplicate rows."""
import csv
import io

import requests

from src import config
from src.models import Address, Installation, Offer, promo_price
from .base import ProviderFetcher

BASE_URL = "https://byteme.gendev7.check24.fun/app/api/products/data"


def _int_or_none(value):
    return int(float(value)) if value not in (None, "") else None


class ByteMeFetcher(ProviderFetcher):
    name = "ByteMe"

    def fetch_raw(self, address: Address) -> str:
        params = {
            "street": address.street,
            "houseNumber": address.house_number,
            "city": address.city,
            "plz": address.plz,
        }
        response = requests.get(BASE_URL, params=params, headers={"X-Api-Key": config.BYTEME_API_KEY}, timeout=10)
        response.raise_for_status()
        return response.text

    def parse(self, raw: str) -> list[Offer]:
        """
        CSV columns: productId, providerName, speed, monthlyCostInCent, afterTwoYearsMonthlyCost,
        durationInMonths, connectionType, installationService, tv, limitFrom, maxAge, voucherType, voucherValue
        """
        offers = []
        for row in csv.DictReader(io.StringIO(raw)):
            cost = float(row["monthlyCostInCent"]) / 100
            voucher_value = _int_or_none(row.get("voucherValue"))
            percent = fixed = None
            if voucher_value is not None:
                if row.get("voucherType") == "percentage":
                    percent = voucher_value
                else:
                    fixed = voucher_value / 100
            offers.append(Offer(
                provider=self.name,
                name=row["providerName"],
                speed_mbps=int(row["speed"]),
                cost_eur=cost,
                duration_months=int(row["durationInMonths"]),
                connection_type=row["connectionType"].lower(),
                promo_price_eur=promo_price(cost, percent=percent, fixed_eur=fixed),
                after_two_years_eur=float(row["afterTwoYearsMonthlyCost"]) / 100,
                installation=Installation.INCLUDED if str(row.get("installationService")).lower() == "true"
                else Installation.NOT_INCLUDED,
                tv=row.get("tv") or None,
                max_age=_int_or_none(row.get("maxAge")),
                limit_from_gb=_int_or_none(row.get("limitFrom")),
                voucher_fixed_eur=fixed,
                voucher_percent=percent,
            ))
        return offers
