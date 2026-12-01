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

# --- Nominatim (address validation / autocomplete) ---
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
