"""
Servus Speed: two-step REST API with basic auth. First a list of product IDs, then one
(slow, 10-15 s) details request per product, which are run concurrently.
"""
import asyncio
import logging

import aiohttp
import requests
from requests.auth import HTTPBasicAuth

from src import config
from src.models import Address, Installation, Offer, promo_price
from .base import ProviderFetcher

logger = logging.getLogger(__name__)

BASE_URL = "https://servus-speed.gendev7.check24.fun"
MAX_CONCURRENT_DETAIL_REQUESTS = 5


class ServusSpeedFetcher(ProviderFetcher):
    name = "Servus Speed"
    max_attempts = 1  # a full fetch takes minutes; retrying the whole thing is not worth it

    def fetch_raw(self, address: Address) -> list[dict]:
        api_address = {
            "strasse": address.street,
            "hausnummer": address.house_number,
            "postleitzahl": address.plz,
            "stadt": address.city,
            "land": "DE",
        }
        product_ids = self._fetch_product_ids(api_address)
        if not product_ids:
            return []
        details = asyncio.run(self._fetch_all_details(product_ids, api_address))
        ok = [d for d in details if isinstance(d, dict)]
        failed = len(details) - len(ok)
        if failed:
            logger.warning("[%s] %d of %d product detail requests failed", self.name, failed, len(details))
        if not ok:
            raise RuntimeError("all product detail requests failed")
        return ok

    def _fetch_product_ids(self, api_address: dict) -> list[str]:
        response = requests.post(
            BASE_URL + "/api/external/available-products",
            json={"address": api_address},
            auth=HTTPBasicAuth(config.SERVUSSPEED_USERNAME, config.SERVUSSPEED_PASSWORD),
            timeout=30,
        )
        response.raise_for_status()
        product_ids = response.json().get("availableProducts")
        if not isinstance(product_ids, list):
            raise ValueError(f"expected a list of product IDs, got {product_ids!r}")
        return product_ids

    async def _fetch_all_details(self, product_ids: list[str], api_address: dict) -> list:
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_DETAIL_REQUESTS)
        auth = aiohttp.BasicAuth(config.SERVUSSPEED_USERNAME or "", config.SERVUSSPEED_PASSWORD or "")
        timeout = aiohttp.ClientTimeout(total=30)

        async with aiohttp.ClientSession(timeout=timeout, auth=auth) as session:
            async def fetch_one(product_id: str) -> dict:
                async with semaphore:
                    url = f"{BASE_URL}/api/external/product-details/{product_id}"
                    async with session.post(url, json={"address": api_address}) as resp:
                        resp.raise_for_status()
                        return await resp.json()

            # return_exceptions: one slow or broken product should not discard the others
            return await asyncio.gather(*(fetch_one(pid) for pid in product_ids), return_exceptions=True)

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
