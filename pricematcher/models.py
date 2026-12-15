"""Data model shared by every source, the matcher and the report."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Product:
    """One product as listed by one store."""

    store: str
    brand: str
    name: str
    price: float | None = None
    original_price: float | None = None  # price before discount, if the store shows it
    available: bool | None = None
    url: str = ""
    ean: str | None = None
    image: str = ""

    @property
    def key(self) -> tuple[str, str]:
        """Identity used to remove duplicates inside one store."""
        return (self.brand.upper(), self.name.upper())


def deduplicate(products: list[Product]) -> list[Product]:
    """Keep the first product for each (brand, name) pair."""
    seen: set[tuple[str, str]] = set()
    result = []
    for p in products:
        if p.key not in seen:
            seen.add(p.key)
            result.append(p)
    return result
