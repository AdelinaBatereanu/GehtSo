"""File-based cache of normalized offers, one JSON file per provider and address."""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from src.models import Address, Offer

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    offers: list[Offer]
    timestamp: float

    @property
    def age_seconds(self) -> float:
        return time.time() - self.timestamp


class OfferCache:
    def __init__(self, directory: Path, ttl_seconds: int):
        self.directory = Path(directory)
        self.ttl_seconds = ttl_seconds

    def _path(self, provider: str, address: Address) -> Path:
        return self.directory / f"{provider}_{address.cache_key()}.json"

    def get(self, provider: str, address: Address) -> CacheEntry | None:
        """Return the cached entry regardless of age (callers decide with is_fresh), or None."""
        path = self._path(provider, address)
        if not path.exists():
            return None
        try:
            entry = json.loads(path.read_text())
            offers = [Offer.from_dict(o) for o in entry.get("data", [])]
        except (ValueError, TypeError, KeyError) as exc:
            logger.warning("Ignoring unreadable cache file %s: %s", path.name, exc)
            return None
        return CacheEntry(offers=offers, timestamp=entry.get("timestamp", 0))

    def is_fresh(self, entry: CacheEntry) -> bool:
        return entry.age_seconds <= self.ttl_seconds

    def put(self, provider: str, address: Address, offers: list[Offer]) -> None:
        if not offers:
            return  # an empty result is more likely an outage than a real answer; don't cache it
        self.directory.mkdir(parents=True, exist_ok=True)
        entry = {"timestamp": time.time(), "data": [o.to_dict() for o in offers]}
        self._path(provider, address).write_text(json.dumps(entry, ensure_ascii=False, indent=1))

    def clear(self) -> int:
        """Delete all cache entries. Returns how many were removed."""
        removed = 0
        for path in self.directory.glob("*.json"):
            path.unlink()
            removed += 1
        return removed
