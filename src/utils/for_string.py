import unicodedata
from urllib.parse import quote_plus


def make_api_safe(string: str) -> str:
    """Transliterate to ASCII (ß -> ss, ü -> u) and URL-encode, as expected by the provider APIs."""
    string = string.replace("ß", "ss")
    normalized = unicodedata.normalize("NFKD", string)
    no_accents = normalized.encode("ascii", "ignore").decode("ascii")
    return quote_plus(no_accents)
