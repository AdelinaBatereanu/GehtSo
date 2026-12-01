from .base import ProviderFetcher
from .fetch_byteme import ByteMeFetcher
from .fetch_pingperfect import PingPerfectFetcher
from .fetch_servusspeed import ServusSpeedFetcher
from .fetch_verbyndich import VerbynDichFetcher
from .fetch_webwunder import WebWunderFetcher

PROVIDERS: list[ProviderFetcher] = [
    ByteMeFetcher(),
    PingPerfectFetcher(),
    ServusSpeedFetcher(),
    VerbynDichFetcher(),
    WebWunderFetcher(),
]
