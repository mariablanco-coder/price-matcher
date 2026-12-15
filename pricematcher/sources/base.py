"""Base class for product sources."""

from __future__ import annotations

from abc import ABC, abstractmethod

from pricematcher.models import Product
from pricematcher.normalize import strip_accents


class Source(ABC):
    """Anything that can return a list of products: a store, a file..."""

    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def fetch(self) -> list[Product]:
        """Download / read the products."""


def brand_from_name(name: str, brands: list[str]) -> str | None:
    """Detect the brand from the start of a product name.

    Useful for stores that list every brand together. The brand can be at the
    start ('Aerox Vortex 3') or after a generic word ('Racket Aerox Vortex 3').
    Longer brand names are tried first so that 'Royal Club' is not hidden by a
    shorter 'Royal'.
    """
    upper = strip_accents(name).upper()
    for brand in sorted(brands, key=len, reverse=True):
        b = strip_accents(brand).upper()
        if upper.startswith(b) or f" {b} " in f" {upper} ":
            return brand.upper()
    return None
