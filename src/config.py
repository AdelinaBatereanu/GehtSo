"""Central place for configuration read from the environment."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent

APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "dev-only-secret")

# --- Cache ---
CACHE_DIR = Path(os.getenv("CACHE_DIR", PROJECT_ROOT / "cache"))
# Entries older than this are refreshed from the provider; if that fails the stale entry is served.
CACHE_TTL_SECONDS = int(float(os.getenv("CACHE_TIME", "3600")))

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
