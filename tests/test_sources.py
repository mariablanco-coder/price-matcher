from pathlib import Path

import pytest

from pricematcher.http import Fetcher
from pricematcher.normalize import clean_price, valid_ean
from pricematcher.sources import CsvSource, HtmlSource, ShopifySource, brand_from_name

DEMO = Path(__file__).resolve().parent.parent / "examples" / "demo"
BRANDS = ["AEROX", "BRAVA", "CORVUS", "KAIRO"]
SELECTORS = {
    "item": "article.product-card",
    "name": "h3.product-title a",
    "price": ".price",
    "old_price": ".old-price",
    "url": "h3.product-title a",
    "out_of_stock": ".out-of-stock",
}


@pytest.fixture
def fetcher():
    return Fetcher(delay=0, respect_robots=False)


@pytest.mark.parametrize("raw, expected", [
    ("129,95 €", 129.95),
    ("€129.95", 129.95),
    ("1.299,95 €", 1299.95),
    ("1,299.95", 1299.95),
    (99, 99.0),
    ("", None),
    ("free", None),
])
def test_clean_price(raw, expected):
    assert clean_price(raw) == expected


def test_valid_ean():
    assert valid_ean("8400000000017") == "8400000000017"
    assert valid_ean("SKU-1") is None


def test_brand_from_name():
    assert brand_from_name("Racket Aerox Vortex 3 26", BRANDS) == "AEROX"
    assert brand_from_name("Unknown Thunder 2026", BRANDS) is None


def test_csv_source():
    products = CsvSource("Mine", DEMO / "my_catalogue.csv").fetch()
    assert len(products) == 12
    assert products[0].ean == "8400000000017"
    assert products[0].price == 189.95


def test_shopify_source_paginates_and_filters_brands(fetcher):
    src = ShopifySource("A", fetcher, url_template=f"file:{DEMO}/store_a/page{{page}}.json", brands=BRANDS)
    products = src.fetch()
    assert len(products) == 7  # 8 items, one brand not tracked
    elite = next(p for p in products if p.name == "Corvus Shadow Elite 2026")
    assert elite.brand == "CORVUS"  # vendor was the shop name: brand taken from the title
    vortex = next(p for p in products if p.name.startswith("Aerox Vortex 3"))
    assert vortex.ean == "8400000000017" and vortex.original_price == 199.95


def test_html_source_mixed_listing(fetcher):
    src = HtmlSource("B", fetcher, f"file:{DEMO}/store_b/page{{page}}.html", SELECTORS, BRANDS)
    products = src.fetch()
    assert len(products) == 6  # "Unknown Brand" skipped
    pro = next(p for p in products if p.name == "Brava Nova Pro 2026")
    assert pro.available is False and pro.price == 259.0


def test_html_source_skips_filler_from_other_brands(fetcher):
    src = HtmlSource("C", fetcher, f"file:{DEMO}/store_c/{{brand}}-{{page}}.html", SELECTORS, BRANDS,
                     brand="CORVUS")
    names = [p.name for p in src.fetch()]
    assert names == ["Corvus Shadow Elite 2026", "Corvus Atlas 11 2024"]
