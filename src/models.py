"""Domain models shared by providers, cache, service and routes."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, fields
from enum import Enum
from typing import Any

from src.utils.for_string import make_api_safe, to_ascii

# Vouchers given as a one-off amount are spread over the first two years of the contract.
PROMO_MONTHS = 24


@dataclass(frozen=True)
class Address:
    street: str
    house_number: str
    plz: str
    city: str

    def sanitized(self) -> Address:
        """ASCII-only version of the address, as sent to the providers (the HTTP clients do the encoding)."""
        return Address(*(to_ascii(value) for value in asdict(self).values()))

    def cache_key(self) -> str:
        # Hashes the URL-encoded form, exactly like the original implementation, so the recorded
        # cache files still match. make_api_safe is idempotent on ASCII input, so the key is the
        # same whether or not the address was sanitized first.
        encoded = {key: make_api_safe(value) for key, value in asdict(self).items()}
        return hashlib.md5(json.dumps(encoded, sort_keys=True).encode()).hexdigest()

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


class Installation(str, Enum):
    INCLUDED = "included"
    OPTIONAL = "optional"  # the same plan is offered both with and without installation
    NOT_INCLUDED = "not_included"


@dataclass(frozen=True)
class Offer:
    """One internet plan in the normalized format, regardless of which provider it came from."""
    provider: str
    name: str
    speed_mbps: int
    cost_eur: float
    duration_months: int
    connection_type: str
    promo_price_eur: float | None = None
    after_two_years_eur: float | None = None
    installation: Installation = Installation.NOT_INCLUDED
    tv: str | None = None
    max_age: int | None = None
    limit_from_gb: int | None = None
    voucher_fixed_eur: float | None = None
    voucher_percent: float | None = None

    def __post_init__(self):
        # Providers that don't state a price from month 25 on keep the regular price.
        if self.after_two_years_eur is None:
            object.__setattr__(self, "after_two_years_eur", self.cost_eur)

    @property
    def first_years_cost_eur(self) -> float:
        """Monthly price during the first 24 months, voucher included."""
        return self.promo_price_eur if self.promo_price_eur is not None else self.cost_eur

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["installation"] = self.installation.value
        # Derived / legacy fields the frontend relies on
        data["cost_first_years_eur"] = self.first_years_cost_eur
        data["installation_included"] = self.installation != Installation.NOT_INCLUDED
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Offer:
        """Build an offer from a cached dict. Accepts the old cache format (NaN values, boolean installation flag)."""
        clean = {k: _none_if_nan(v) for k, v in data.items()}
        if "installation" in clean and clean["installation"] is not None:
            installation = Installation(clean["installation"])
        else:
            installation = Installation.INCLUDED if clean.get("installation_included") else Installation.NOT_INCLUDED
        known = {f.name for f in fields(cls)} - {"installation"}
        kwargs = {k: v for k, v in clean.items() if k in known}
        for key in ("speed_mbps", "duration_months", "max_age", "limit_from_gb"):
            if kwargs.get(key) is not None:
                kwargs[key] = int(kwargs[key])
        return cls(installation=installation, **kwargs)


def _none_if_nan(value: Any) -> Any:
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def promo_price(cost_eur: float, *, percent: float | None = None, fixed_eur: float | None = None,
                months: int = PROMO_MONTHS) -> float | None:
    """
    Monthly price after applying a voucher over `months` months.
    - percent only: the percentage is taken off every month
    - fixed only: the amount is spread evenly over `months`
    - both: percent off, but the total discount is capped at `fixed_eur`
    Returns None when there is no voucher.
    """
    if percent is not None:
        monthly_discount = cost_eur * percent / 100
        if fixed_eur is not None and monthly_discount * months >= fixed_eur:
            monthly_discount = fixed_eur / months
        return cost_eur - monthly_discount
    if fixed_eur is not None:
        return cost_eur - fixed_eur / months
    return None
