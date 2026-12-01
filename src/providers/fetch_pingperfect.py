"""Ping Perfect: JSON API with HMAC-SHA256 signed requests."""
import hashlib
import hmac
import json
import time

from src import config
from src.models import Address, Installation, Offer
from .base import ProviderFetcher, RequestSpec

BASE_URL = "https://pingperfect.gendev7.check24.fun/internet/angebote/data"


def sign_payload(json_body: str, timestamp: int, secret: str) -> str:
    """HMAC-SHA256 over "<timestamp>:<body>"."""
    message = f"{timestamp}:{json_body}"
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


class PingPerfectFetcher(ProviderFetcher):
    name = "Ping Perfect"

    def _request(self, address: Address, wants_fiber: bool) -> RequestSpec:
        payload = {
            "street": address.street,
            "plz": address.plz,
            "houseNumber": address.house_number,
            "city": address.city,
            "wantsFiber": wants_fiber,
        }
        json_body = json.dumps(payload, separators=(",", ":"))
        timestamp = int(time.time())
        headers = {
            "X-Client-Id": config.PINGPERFECT_CLIENT_ID or "",
            "X-Timestamp": str(timestamp),
            "X-Signature": sign_payload(json_body, timestamp, config.PINGPERFECT_SIGNATURE_SECRET or ""),
            "Content-Type": "application/json",
        }
        return RequestSpec("POST", BASE_URL, headers=headers, body=json_body,
                           secret_keys=("X-Client-Id", "X-Signature"),
                           note="X-Signature = HMAC-SHA256(secret, \"<timestamp>:<body>\")")

    def describe_requests(self, address: Address) -> list[RequestSpec]:
        # The API only returns fiber plans when asked for them, so both variants are requested.
        # The non-fiber response also contains the fiber plans; duplicates are removed in the cleanup step.
        return [self._request(address, wants_fiber=True), self._request(address, wants_fiber=False)]

    def fetch_raw(self, address: Address) -> list[dict]:
        products = []
        for request in self.describe_requests(address):
            products += request.send(timeout=10).json()
        return products

    def describe_response(self, raw: list[dict]) -> str:
        return f"JSON, {len(raw)} products from 2 responses"

    def parse(self, raw: list[dict]) -> list[Offer]:
        offers = []
        for item in raw:
            info = item["productInfo"]
            pricing = item["pricingDetails"]
            offers.append(Offer(
                provider=self.name,
                name=item["providerName"],
                speed_mbps=info["speed"],
                cost_eur=float(pricing["monthlyCostInCent"]) / 100,
                duration_months=info["contractDurationInMonths"],
                connection_type=info["connectionType"].lower(),
                installation=Installation.NOT_INCLUDED if pricing["installationService"] == "no"
                else Installation.INCLUDED,
                tv=info.get("tv") or None,
                max_age=info.get("maxAge") or None,
                limit_from_gb=info.get("limitFrom") or None,
            ))
        return offers
