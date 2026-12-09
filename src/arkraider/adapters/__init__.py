"""Shop adapters: everything that talks to a shop (ADR-0001, ADR-0003).

Importing this package registers the built-in adapters.
"""

from arkraider.adapters import alternate as alternate
from arkraider.adapters.base import (
    AdapterError,
    BotProtectionError,
    FetchError,
    ListingItem,
    ParserError,
    RobotsDisallowedError,
    ShopAdapter,
    adapter_class,
    registered_shops,
)

__all__ = [
    "AdapterError",
    "BotProtectionError",
    "FetchError",
    "ListingItem",
    "ParserError",
    "RobotsDisallowedError",
    "ShopAdapter",
    "adapter_class",
    "registered_shops",
]
