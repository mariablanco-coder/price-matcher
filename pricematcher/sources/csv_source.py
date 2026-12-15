"""Source for a local CSV file, typically your own catalogue."""

from __future__ import annotations

import csv
from pathlib import Path

from pricematcher.models import Product
from pricematcher.normalize import clean_price, valid_ean
from pricematcher.sources.base import Source


class CsvSource(Source):
    """CSV with columns: brand, name, price and optionally ean, url, original_price.

    Delimiter (comma or semicolon) is detected automatically.
    """

    def __init__(self, name: str, path: str):
        super().__init__(name)
        self.path = Path(path)

    def fetch(self) -> list[Product]:
        text = self.path.read_text(encoding="utf-8-sig")
        dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;")
        products = []
        for row in csv.DictReader(text.splitlines(), dialect=dialect):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            if not row.get("name") or not row.get("brand"):
                continue
            products.append(Product(
                store=self.name,
                brand=row["brand"].upper(),
                name=row["name"],
                price=clean_price(row.get("price")),
                original_price=clean_price(row.get("original_price")),
                url=row.get("url", ""),
                ean=valid_ean(row.get("ean")),
            ))
        return products
