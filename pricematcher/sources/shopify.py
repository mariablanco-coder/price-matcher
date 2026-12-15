"""Source for stores built on Shopify.

Shopify stores expose a public, documented JSON endpoint for their collections:
`/collections/<collection>/products.json?limit=250&page=N`. Reading it is much
lighter for the store than downloading HTML pages, and the data is already
structured (variants, prices, barcodes).
"""

from __future__ import annotations

import json

from pricematcher.http import Fetcher
from pricematcher.models import Product
from pricematcher.normalize import clean_price, ean_from_text, valid_ean
from pricematcher.sources.base import Source, brand_from_name


class ShopifySource(Source):
    def __init__(
        self,
        name: str,
        fetcher: Fetcher,
        base_url: str = "",
        collection: str = "all",
        url_template: str | None = None,
        brands: list[str] | None = None,
        brand_aliases: dict[str, str] | None = None,
        max_pages: int = 20,
    ):
        super().__init__(name)
        self.fetcher = fetcher
        self.base_url = base_url.rstrip("/")
        self.url_template = url_template or (
            f"{self.base_url}/collections/{collection}/products.json?limit=250&page={{page}}"
        )
        self.brands = brands or []
        self.brand_aliases = {k.upper(): v.upper() for k, v in (brand_aliases or {}).items()}
        self.max_pages = max_pages

    def _brand(self, item: dict) -> str | None:
        vendor = (item.get("vendor") or "").strip().upper()
        vendor = self.brand_aliases.get(vendor, vendor)
        if self.brands:
            known = {b.upper() for b in self.brands}
            if vendor in known:
                return vendor
            # Some stores leave 'vendor' empty or set it to the shop name: fall back to the title
            return brand_from_name(item.get("title", ""), self.brands)
        return vendor or None

    def _convert(self, item: dict) -> Product | None:
        brand = self._brand(item)
        title = item.get("title", "")
        if not brand or not title:
            return None
        variants = item.get("variants") or [{}]
        first = variants[0]
        price = clean_price(first.get("price"))
        compare_at = clean_price(first.get("compare_at_price"))
        ean = valid_ean(first.get("barcode")) or valid_ean(first.get("sku")) or ean_from_text(item.get("body_html"))
        images = item.get("images") or []
        handle = item.get("handle", "")
        return Product(
            store=self.name,
            brand=brand,
            name=title,
            price=price or compare_at,
            original_price=compare_at,
            available=any(v.get("available") for v in variants),
            url=f"{self.base_url}/products/{handle}" if handle and self.base_url else "",
            ean=ean,
            image=images[0].get("src", "") if images else "",
        )

    def fetch(self) -> list[Product]:
        products = []
        for page in range(1, self.max_pages + 1):
            text = self.fetcher.get_text(self.url_template.format(page=page))
            if not text:
                break
            items = json.loads(text).get("products", [])
            if not items:
                break
            products.extend(p for p in (self._convert(i) for i in items) if p)
        return products
