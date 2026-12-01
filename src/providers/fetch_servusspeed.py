"""
Servus Speed: two-step REST API with basic auth. First a list of product IDs, then one
(slow, 10-15 s) details request per product, which are run concurrently.
"""
import asyncio
import base64
import json
import logging

import aiohttp

from src import config
from src.models import Address, Installation, Offer, promo_price
from .base import ProviderFetcher, RequestSpec

logger = logging.getLogger(__name__)

BASE_URL = "https://servus-speed.gendev7.check24.fun"
MAX_CONCURRENT_DETAIL_REQUESTS = 5


class ServusSpeedFetcher(ProviderFetcher):
    name = "Servus Speed"
    max_attempts = 1  # a full fetch takes minutes; retrying the whole thing is not worth it

    @staticmethod
    def _body(address: Address) -> str:
        api_address = {
            "strasse": address.street,
            "hausnummer": address.house_number,
            "postleitzahl": address.plz,
            "stadt": address.city,
            "land": "DE",
        }
        return json.dumps({"address": api_address})

    @staticmethod
    def _headers() -> dict:
        credentials = f"{config.SERVUSSPEED_USERNAME or ''}:{config.SERVUSSPEED_PASSWORD or ''}"
        return {"Authorization": "Basic " + base64.b64encode(credentials.encode()).decode(),
                "Content-Type": "application/json"}

    def _product_ids_request(self, address: Address) -> RequestSpec:
        return RequestSpec("POST", BASE_URL + "/api/external/available-products", headers=self._headers(),
                           body=self._body(address), secret_keys=("Authorization",))

    def _details_request(self, address: Address, product_id: str) -> RequestSpec:
        return RequestSpec("POST", f"{BASE_URL}/api/external/product-details/{product_id}", headers=self._headers(),
                           body=self._body(address), secret_keys=("Authorization",),
                           note=f"one request per product ID from the first response, "
                                f"{MAX_CONCURRENT_DETAIL_REQUESTS} at a time")

    def describe_requests(self, address: Address) -> list[RequestSpec]:
        return [self._product_ids_request(address), self._details_request(address, "{productId}")]

    def fetch_raw(self, address: Address) -> list[dict]:
        response = self._product_ids_request(address).send(timeout=30)
        product_ids = response.json().get("availableProducts")
        if not isinstance(product_ids, list):
            raise ValueError(f"expected a list of product IDs, got {product_ids!r}")
        if not product_ids:
            return []
        details = asyncio.run(self._fetch_all_details(address, product_ids))
        ok = [d for d in details if isinstance(d, dict)]
        failed = len(details) - len(ok)
        if failed:
            logger.warning("[%s] %d of %d product detail requests failed", self.name, failed, len(details))
        if not ok:
            raise RuntimeError("all product detail requests failed")
        return ok

    async def _fetch_all_details(self, address: Address, product_ids: list[str]) -> list:
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_DETAIL_REQUESTS)
        timeout = aiohttp.ClientTimeout(total=30)

        async with aiohttp.ClientSession(timeout=timeout) as session:
            async def fetch_one(product_id: str) -> dict:
                request = self._details_request(address, product_id)
                async with semaphore:
                    async with session.request(request.method, request.url, headers=request.headers,
                                               data=request.body) as resp:
                        resp.raise_for_status()
                        return await resp.json()

            # return_exceptions: one slow or broken product should not discard the others
            return await asyncio.gather(*(fetch_one(pid) for pid in product_ids), return_exceptions=True)

    def describe_response(self, raw: list[dict]) -> str:
        return f"{len(raw)} product details"

    def parse(self, raw: list[dict]) -> list[Offer]:
        offers = []
        for item in raw:
            product = item["servusSpeedProduct"]
            info = product["productInfo"]
            pricing = product["pricingDetails"]
            cost = float(pricing["monthlyCostInCent"]) / 100
            discount = product.get("discount")
            fixed = float(discount) / 100 if discount else None
            offers.append(Offer(
                provider=self.name,
                name=product["providerName"],
                speed_mbps=info["speed"],
                cost_eur=cost,
                duration_months=info["contractDurationInMonths"],
                connection_type=info["connectionType"].lower(),
                promo_price_eur=promo_price(cost, fixed_eur=fixed),
                installation=Installation.INCLUDED if pricing["installationService"] else Installation.NOT_INCLUDED,
                tv=info.get("tv") or None,
                max_age=int(info["maxAge"]) if info.get("maxAge") is not None else None,
                limit_from_gb=info.get("limitFrom"),
                voucher_fixed_eur=fixed,
            ))
        return offers
