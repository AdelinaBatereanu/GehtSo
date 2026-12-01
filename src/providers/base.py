"""Base class for all provider integrations."""
from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, ClassVar
from urllib.parse import quote

import requests

from src.models import Address, Offer

logger = logging.getLogger(__name__)

MASK = "•••"

# Receives progress events of a fetch (request_sent, attempt_failed, attempt_succeeded)
EventCallback = Callable[[dict], None]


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
class RequestSpec:
    """
    One HTTP request to a provider. Providers build their requests as RequestSpecs and send exactly
    these, so the developer view can show what is really sent (with secrets masked).
    """
    method: str
    url: str
    params: dict | None = None
    headers: dict = field(default_factory=dict)
    body: str | None = None
    secret_keys: tuple[str, ...] = ()  # header or query parameter names to mask when displayed
    note: str | None = None             # e.g. how the request repeats (pages, one per product)
    allow_redirects: bool = True

    def send(self, timeout: float) -> requests.Response:
        response = requests.request(self.method, self.url, params=self.params, headers=self.headers,
                                    data=self.body.encode("utf-8") if self.body is not None else None,
                                    timeout=timeout, allow_redirects=self.allow_redirects)
        response.raise_for_status()
        return response

    def to_public(self) -> dict:
        def mask(values: dict | None) -> dict:
            return {k: (MASK if k in self.secret_keys else v) for k, v in (values or {}).items()}

        # Let requests build the URL so the encoding is exactly what gets sent
        url = requests.Request(self.method, self.url, params=mask(self.params)).prepare().url
        url = url.replace(quote(MASK), MASK)
        return {"method": self.method, "url": url, "headers": mask(self.headers), "body": self.body,
                "note": self.note}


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
    replayed: ClassVar[bool] = False  # True for simulated providers whose requests are never sent

    @abstractmethod
    def fetch_raw(self, address: Address) -> Any:
        """Call the provider API and return its raw response. Raise on any failure."""

    @abstractmethod
    def parse(self, raw: Any) -> list[Offer]:
        """Turn the raw response into normalized offers."""

    def describe_requests(self, address: Address) -> list[RequestSpec]:
        """The requests fetch_raw() sends for this address (built by the same code)."""
        return []

    def describe_response(self, raw: Any) -> str:
        """A one-line summary of a raw response, for the developer view."""
        return "response received"

    def fetch(self, address: Address, on_event: EventCallback | None = None) -> FetchResult:
        emit = on_event or (lambda event: None)
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            emit({"type": "request_sent", "attempt": attempt, "sent": not self.replayed,
                  "requests": [r.to_public() for r in self.describe_requests(address)]})
            start = time.perf_counter()
            try:
                raw = self.fetch_raw(address)
                offers = self.parse(raw)
                emit({"type": "attempt_succeeded", "attempt": attempt, "duration_ms": _ms_since(start),
                      "response": self.describe_response(raw)})
                return FetchResult(offers=offers, attempts=attempt)
            except PermanentProviderError as exc:
                logger.warning("[%s] attempt %d failed permanently: %s", self.name, attempt, exc)
                emit({"type": "attempt_failed", "attempt": attempt, "duration_ms": _ms_since(start),
                      "error": str(exc), "retry_in_ms": None})
                raise ProviderError(self.name, str(exc), attempts=attempt) from exc
            except Exception as exc:  # noqa: BLE001 - any other failure is retried and then reported
                last_error = exc
                logger.warning("[%s] attempt %d/%d failed: %s", self.name, attempt, self.max_attempts, exc)
                retry_in = self.retry_delay_seconds * attempt if attempt < self.max_attempts else None
                emit({"type": "attempt_failed", "attempt": attempt, "duration_ms": _ms_since(start),
                      "error": str(exc), "retry_in_ms": int(retry_in * 1000) if retry_in is not None else None})
                if retry_in is not None:
                    time.sleep(retry_in)
        raise ProviderError(self.name, str(last_error), attempts=self.max_attempts) from last_error


def _ms_since(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)
