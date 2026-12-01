import bisect
import csv
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import requests

from src import config

MAX_SUGGESTIONS = 10


@dataclass(frozen=True)
class Place:
    """A town with one of its postcodes and the centre point of that postcode area."""
    plz: str
    city: str
    lat: float
    lon: float


class PostcodeIndex:
    """German postcodes and their towns, searchable by postcode prefix. Works offline."""

    def __init__(self, places):
        self._places = sorted(places, key=lambda p: (p.plz, p.city))
        self._keys = [p.plz for p in self._places]

    @classmethod
    def from_file(cls, path: Path) -> "PostcodeIndex":
        with path.open(encoding="utf-8", newline="") as f:
            rows = csv.DictReader(f, delimiter="\t")
            return cls(Place(r["plz"], r["city"], float(r["lat"]), float(r["lon"])) for r in rows)

    def starting_with(self, prefix: str, limit: int = MAX_SUGGESTIONS) -> list[Place]:
        start = bisect.bisect_left(self._keys, prefix)
        matches = []
        for place in self._places[start:start + limit]:
            if not place.plz.startswith(prefix):
                break
            matches.append(place)
        return matches


@cache
def postcode_index() -> PostcodeIndex:
    """Loaded on first use and kept for the lifetime of the process."""
    return PostcodeIndex.from_file(config.PLZ_DATA_FILE)


def suggest_postcodes(query: str) -> list[dict]:
    """Postcode suggestions ("10117 Berlin") for a postcode prefix."""
    query = query.strip()
    if not query.isdigit() or len(query) > 5:
        return []
    return [
        {"display": f"{p.plz} {p.city}", "postcode": p.plz, "city": p.city}
        for p in postcode_index().starting_with(query)
    ]


def fetch_street_suggestions(query, city):
    """
    Returns street-name autocomplete suggestions in the given German city.
    Uses Nominatim's autocomplete mode for prefix searches.
    """
    params = {
        "street":         query,     # structured field for street name (no house number)
        "city":           city,      # structured city field
        "countrycodes":   "de",      # hard filter to Germany
        "format":         "json",    # JSON output
        "addressdetails": 1,         # include components
        "limit":          10         # max results
    }
    resp = requests.get(config.NOMINATIM_URL, params=params, headers=config.NOMINATIM_HEADERS,
                        timeout=config.NOMINATIM_TIMEOUT_SECONDS)
    resp.raise_for_status()
    results = resp.json()

    seen = set()
    suggestions = []
    for r in results:
        addr = r.get("address", {})
        street = addr.get("road")
        if street and street not in seen:
            seen.add(street)
            suggestions.append({"display": street})
    return suggestions
