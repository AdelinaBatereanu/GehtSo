import logging

import requests

from src import config

logger = logging.getLogger(__name__)


def validate_address(street, house_number, plz, city) -> bool:
    """
    Returns True if Nominatim knows the address. If Nominatim itself is unreachable the address
    is accepted, so an outage of the geocoder doesn't block searches.
    """
    params = {
        "street": f"{house_number} {street}",
        "city": city,
        "postalcode": plz,
        "countrycodes": "de",
        "format": "json",
        "limit": 1,
    }
    try:
        resp = requests.get(config.NOMINATIM_URL, params=params, headers=config.NOMINATIM_HEADERS,
                            timeout=config.NOMINATIM_TIMEOUT_SECONDS)
        resp.raise_for_status()
        return bool(resp.json())
    except requests.RequestException as exc:
        logger.warning("Address validation skipped, Nominatim unavailable: %s", exc)
        return True
