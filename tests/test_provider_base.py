import pytest

from src.models import Address
from src.providers.base import PermanentProviderError, ProviderError, ProviderFetcher, RequestSpec

ADDRESS = Address("Hauptstrasse", "5A", "10115", "Berlin")


class Scripted(ProviderFetcher):
    """Fails with the given exceptions in order, then succeeds."""
    name = "Scripted"
    retry_delay_seconds = 0

    def __init__(self, *failures):
        self.failures = list(failures)

    def describe_requests(self, address):
        return [RequestSpec("GET", "https://api.test/offers", params={"plz": address.plz, "key": "secret"},
                            headers={"X-Api-Key": "secret"}, secret_keys=("key", "X-Api-Key"))]

    def fetch_raw(self, address):
        if self.failures:
            raise self.failures.pop(0)
        return ["offer"]

    def parse(self, raw):
        return []

    def describe_response(self, raw):
        return f"{len(raw)} rows"


def collect(fetcher):
    events = []
    try:
        fetcher.fetch(ADDRESS, on_event=events.append)
    except ProviderError:
        pass
    return events


def test_successful_fetch_reports_request_and_response():
    events = collect(Scripted())
    assert [e["type"] for e in events] == ["request_sent", "attempt_succeeded"]
    assert events[0]["sent"] is True
    assert events[1]["response"] == "1 rows"


def test_retry_is_reported_with_delay():
    events = collect(Scripted(ConnectionError("timeout")))
    assert [e["type"] for e in events] == ["request_sent", "attempt_failed", "request_sent", "attempt_succeeded"]
    assert events[1]["error"] == "timeout" and events[1]["retry_in_ms"] == 0
    assert events[2]["attempt"] == 2


def test_last_failed_attempt_has_no_retry():
    events = collect(Scripted(ConnectionError("a"), ConnectionError("b")))
    assert events[-1]["type"] == "attempt_failed" and events[-1]["retry_in_ms"] is None


def test_permanent_error_is_reported_without_retry():
    events = collect(Scripted(PermanentProviderError("no data")))
    assert [e["type"] for e in events] == ["request_sent", "attempt_failed"]
    assert events[1]["retry_in_ms"] is None


def test_secrets_are_masked_in_described_requests():
    [request] = collect(Scripted())[0]["requests"]
    assert request["url"] == "https://api.test/offers?plz=10115&key=•••"
    assert request["headers"] == {"X-Api-Key": "•••"}
    assert "secret" not in str(request)
