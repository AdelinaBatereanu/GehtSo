import unicodedata
from urllib.parse import quote_plus


def to_ascii(string: str) -> str:
    """Transliterate to plain ASCII (ß -> ss, ü -> u), as expected by the provider APIs."""
    string = string.replace("ß", "ss")
    normalized = unicodedata.normalize("NFKD", string)
    return normalized.encode("ascii", "ignore").decode("ascii")


def make_api_safe(string: str) -> str:
    """
    ASCII and URL-encoded. Only used for cache keys: the original code sent this form to the
    providers (so it was encoded twice), and the recorded cache files are keyed by it.
    """
    return quote_plus(to_ascii(string))
