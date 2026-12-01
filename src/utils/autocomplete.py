import bisect
import csv
import logging
import math
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import requests

from src import config

logger = logging.getLogger(__name__)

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

    def find(self, plz: str, city: str = "") -> Place | None:
        """The place with this postcode, preferring the given town if the postcode has several."""
        places = self.starting_with(plz, limit=len(self._places)) if len(plz) == 5 else []
        for place in places:
            if place.city.casefold() == city.casefold():
                return place
        return places[0] if places else None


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


def fetch_street_suggestions(query: str, plz: str = "", city: str = "") -> list[dict]:
    """
    Street names that start like `query` in the chosen postcode area or town, from Photon
    (OpenStreetMap search built for search-as-you-type). Returns no suggestions if Photon is down.
    """
    query, plz, city = query.strip(), plz.strip(), city.strip()
    if not query or not (plz or city):
        return []

    params = {"q": query, "layer": "street", "lang": "de", "limit": 20}
    place = postcode_index().find(plz, city)
    if place:
        # Only search around the postcode area; Photon ranks nearby streets first.
        params.update(lat=place.lat, lon=place.lon, bbox=_bbox_around(place))
        city = city or place.city
    else:
        params["q"] = f"{query} {city}"

    try:
        resp = requests.get(config.PHOTON_URL, params=params, headers=config.PHOTON_HEADERS,
                            timeout=config.PHOTON_TIMEOUT_SECONDS)
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Street suggestions unavailable, Photon request failed: %s", exc)
        return []

    in_postcode, in_city = [], []
    for feature in features:
        props = feature.get("properties", {})
        name = props.get("name")
        if not name or props.get("countrycode") != "DE":
            continue
        if plz and props.get("postcode") == plz:
            in_postcode.append(name)
        elif city and (props.get("city") or "").casefold() == city.casefold():
            in_city.append(name)

    names = list(dict.fromkeys(in_postcode + in_city))  # streets in the postcode first, no repeats
    return [{"display": name} for name in names[:MAX_SUGGESTIONS]]


def _bbox_around(place: Place, km: float = 15) -> str:
    dlat = km / 111
    dlon = km / (111 * math.cos(math.radians(place.lat)))
    return f"{place.lon - dlon:.3f},{place.lat - dlat:.3f},{place.lon + dlon:.3f},{place.lat + dlat:.3f}"
