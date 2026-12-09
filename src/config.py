"""Central place for configuration read from the environment."""
import json
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent

APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "dev-only-secret")

# --- Provider mode ---
# "live":   call the real provider APIs (offline since July 2025).
# "replay": simulated providers play back the recorded responses in RECORDINGS_DIR with realistic
#           delays, so searches behave like live ones (streaming, retries, caching, failures).
PROVIDER_MODE = os.getenv("PROVIDER_MODE", "replay").strip().lower()
if PROVIDER_MODE not in ("live", "replay"):
    raise ValueError(f"PROVIDER_MODE must be 'live' or 'replay', got {PROVIDER_MODE!r}")

# Offers recorded while the real APIs were still online (committed to the repo).
RECORDINGS_DIR = PROJECT_ROOT / "cache"

# --- Cache ---
# In live mode the cache is the committed folder itself. In replay mode a separate runtime cache is
# used, so the first search for an address goes through the (simulated) providers.
_default_cache_dir = RECORDINGS_DIR if PROVIDER_MODE == "live" else Path(tempfile.gettempdir()) / "gehtso-cache"
CACHE_DIR = Path(os.getenv("CACHE_DIR", _default_cache_dir))
# Entries older than this are refreshed from the provider; if that fails the stale entry is served.
if PROVIDER_MODE == "live":
    CACHE_TTL_SECONDS = int(float(os.getenv("CACHE_TIME", "3600")))
else:
    CACHE_TTL_SECONDS = int(float(os.getenv("REPLAY_CACHE_TIME", "600")))

# --- Autocomplete ---
# German postcodes and towns (GeoNames, CC BY 4.0), rebuilt with scripts/build_plz_data.py.
PLZ_DATA_FILE = PROJECT_ROOT / "src" / "data" / "plz_de.tsv"
# Street suggestions come from Photon (Komoot), which is meant for search-as-you-type.
PHOTON_URL = os.getenv("PHOTON_URL", "https://photon.komoot.io/api/")
PHOTON_HEADERS = {"User-Agent": "GehtSo-demo"}
PHOTON_TIMEOUT_SECONDS = 3

# --- Nominatim (address validation) ---
NOMINATIM_URL = os.getenv("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
NOMINATIM_HEADERS = json.loads(os.getenv("HEADERS") or '{"User-Agent": "GehtSo-demo"}')
NOMINATIM_TIMEOUT_SECONDS = 5

# --- Provider credentials ---
BYTEME_API_KEY = os.getenv("BYTEME_API_KEY")
WEBWUNDER_API_KEY = os.getenv("WEBWUNDER_API_KEY")
VERBYNDICH_API_KEY = os.getenv("VERBYNDICH_API_KEY")
SERVUSSPEED_USERNAME = os.getenv("SERVUSSPEED_USERNAME")
SERVUSSPEED_PASSWORD = os.getenv("SERVUSSPEED_PASSWORD")
PINGPERFECT_CLIENT_ID = os.getenv("PINGPERFECT_CLIENT_ID")
PINGPERFECT_SIGNATURE_SECRET = os.getenv("PINGPERFECT_SIGNATURE_SECRET")

# Addresses with recorded offers (Römerberg has no WebWunder recording).
DEMO_ADDRESSES = [
    {"street": "Unter den Linden", "house_number": "77", "plz": "10117", "city": "Berlin"},
    {"street": "Marienplatz", "house_number": "1", "plz": "80331", "city": "München"},
    {"street": "Königsallee", "house_number": "14", "plz": "40212", "city": "Düsseldorf"},
    {"street": "Mönckebergstraße", "house_number": "1", "plz": "20095", "city": "Hamburg"},
    {"street": "Römerberg", "house_number": "23", "plz": "60311", "city": "Frankfurt am Main"},
]
