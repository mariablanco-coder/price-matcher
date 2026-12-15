"""Product sources and a factory that builds them from the YAML config."""

from __future__ import annotations

from pricematcher.http import Fetcher
from pricematcher.sources.base import Source, brand_from_name
from pricematcher.sources.csv_source import CsvSource
from pricematcher.sources.html import HtmlSource
from pricematcher.sources.shopify import ShopifySource

__all__ = ["Source", "CsvSource", "HtmlSource", "ShopifySource", "brand_from_name", "build_sources"]


def build_sources(conf: dict, brands: list[str], fetcher: Fetcher) -> list[Source]:
    """Build the source(s) described by one entry of the config.

    An HTML entry with a `per_brand` list becomes one source per brand,
    all reported under the same store name.
    """
    kind = conf["type"]
    name = conf["name"]
    if kind == "csv":
        return [CsvSource(name, conf["path"])]
    if kind == "shopify":
        return [ShopifySource(
            name, fetcher,
            base_url=conf.get("base_url", ""),
            collection=conf.get("collection", "all"),
            url_template=conf.get("url_template"),
            brands=brands,
            brand_aliases=conf.get("brand_aliases"),
            max_pages=conf.get("max_pages", 20),
        )]
    if kind == "html":
        common = dict(
            fetcher=fetcher,
            url_template=conf["url_template"],
            selectors=conf["selectors"],
            brands=brands,
            require_brand_in_name=conf.get("require_brand_in_name", True),
            max_pages=conf.get("max_pages", 20),
        )
        per_brand = conf.get("per_brand")
        if per_brand:
            return [HtmlSource(name, brand=b, **common) for b in per_brand]
        return [HtmlSource(name, **common)]
    raise ValueError(f"Unknown source type: {kind!r} (expected csv, shopify or html)")
