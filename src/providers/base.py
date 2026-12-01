"""Base class for all provider integrations."""
from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar

from src.models import Address, Offer

logger = logging.getLogger(__name__)


class ProviderError(Exception):
    """Raised when a provider could not deliver offers (network error, bad response, ...)."""

    def __init__(self, provider: str, message: str, attempts: int = 1):
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.message = message
        self.attempts = attempts


class PermanentProviderError(Exception):
    """A failure that retrying cannot fix (e.g. the provider has no data for this address)."""


@dataclass
class FetchResult:
    offers: list[Offer]
    attempts: int


class ProviderFetcher(ABC):
    """
    Every provider follows the same flow: fetch_raw() talks to the API, parse() turns the
    response into Offers. fetch() wraps both with retries and consistent error handling,
    so individual providers only implement what is specific to them.
    """

    name: ClassVar[str]
    max_attempts: ClassVar[int] = 2
    retry_delay_seconds: ClassVar[float] = 1.0

    @abstractmethod
    def fetch_raw(self, address: Address) -> Any:
        """Call the provider API and return its raw response. Raise on any failure."""

    @abstractmethod
    def parse(self, raw: Any) -> list[Offer]:
        """Turn the raw response into normalized offers."""

    def fetch(self, address: Address) -> FetchResult:
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                offers = self.parse(self.fetch_raw(address))
                return FetchResult(offers=offers, attempts=attempt)
            except PermanentProviderError as exc:
                logger.warning("[%s] attempt %d failed permanently: %s", self.name, attempt, exc)
                raise ProviderError(self.name, str(exc), attempts=attempt) from exc
            except Exception as exc:  # noqa: BLE001 - any other failure is retried and then reported
                last_error = exc
                logger.warning("[%s] attempt %d/%d failed: %s", self.name, attempt, self.max_attempts, exc)
                if attempt < self.max_attempts:
                    time.sleep(self.retry_delay_seconds * attempt)
        raise ProviderError(self.name, str(last_error), attempts=self.max_attempts) from last_error
