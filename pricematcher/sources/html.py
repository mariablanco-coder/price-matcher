"""Generic source for HTML product listings, configured with CSS selectors.

Two lessons from running this against real stores are built in:

- **Filler products.** Some e-commerce platforms keep returning "full" pages
  after a brand's catalogue ends, filled with other brands' products
  ("you may also like"). With `require_brand_in_name`, products that don't
  mention the expected brand are skipped, and pagination stops as soon as a
  whole page contains none of them.
- **Silent redirects.** Some stores answer an unknown category with a 200
  and a generic listing instead of a 404. The same brand filter protects
  against that too.
"""

from __future__ import annotations

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from pricematcher.http import Fetcher
from pricematcher.models import Product
from pricematcher.normalize import clean_price, strip_accents
from pricematcher.sources.base import Source, brand_from_name


class HtmlSource(Source):
    def __init__(
        self,
        name: str,
        fetcher: Fetcher,
        url_template: str,
        selectors: dict[str, str],
        brands: list[str],
        brand: str | None = None,
        require_brand_in_name: bool = True,
        max_pages: int = 20,
    ):
        """
        url_template: listing URL with a {page} placeholder (and {brand} if `brand` is set).
        selectors: CSS selectors. Required: item, name, price.
                   Optional: old_price, url, image, out_of_stock.
        brand: set it when the listing belongs to one brand; otherwise the brand
               is detected from each product name.
        """
        super().__init__(name)
        self.fetcher = fetcher
        self.url_template = url_template
        self.selectors = selectors
        self.brands = brands
        self.brand = brand.upper() if brand else None
        self.require_brand_in_name = require_brand_in_name
        self.max_pages = max_pages

    def _text(self, node, key: str) -> str | None:
        sel = self.selectors.get(key)
        if not sel:
            return None
        found = node.select_one(sel)
        return found.get_text(" ", strip=True) if found else None

    def _attr(self, node, key: str, attrs: tuple[str, ...]) -> str:
        sel = self.selectors.get(key)
        found = node.select_one(sel) if sel else None
        if not found:
            return ""
        for a in attrs:
            if found.get(a):
                return found[a]
        return ""

    def _parse_page(self, html: str, page_url: str) -> tuple[list[Product], int]:
        """Return (products, number of products that really belong to the brand)."""
        soup = BeautifulSoup(html, "html.parser")
        products, belonging = [], 0
        for item in soup.select(self.selectors["item"]):
            name = self._text(item, "name")
            if not name:
                continue
            if self.brand:
                if self.require_brand_in_name and strip_accents(self.brand) not in strip_accents(name).upper():
                    continue  # filler from another brand
                brand = self.brand
            else:
                brand = brand_from_name(name, self.brands)
                if not brand:
                    continue  # not one of the brands we track
            belonging += 1
            out_sel = self.selectors.get("out_of_stock")
            href = self._attr(item, "url", ("href",))
            image = self._attr(item, "image", ("data-src", "data-full-size-image-url", "src"))
            products.append(Product(
                store=self.name,
                brand=brand,
                name=name,
                price=clean_price(self._text(item, "price")),
                original_price=clean_price(self._text(item, "old_price")),
                available=None if not out_sel else item.select_one(out_sel) is None,
                url=urljoin(page_url, href) if href and not page_url.startswith("file:") else href,
                image=image,
            ))
        return products, belonging

    def fetch(self) -> list[Product]:
        products = []
        for page in range(1, self.max_pages + 1):
            url = self.url_template.format(page=page, brand=(self.brand or "").lower())
            html = self.fetcher.get_text(url)
            if not html:
                break
            page_products, belonging = self._parse_page(html, url)
            if belonging == 0:
                break  # empty page, or only filler from other brands
            products.extend(page_products)
        return products
