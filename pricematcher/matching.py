"""Product matching across stores.

Two strategies, in order:

1. **EAN**: if both products have a barcode and it's the same, it's a match.
2. **Name**: fuzzy matching on normalised names, with two hard rules that
   prevent the most common false positives in product catalogues:
   - model numbers must be the same ("Vortex 3" is not "Vortex 4");
   - years must be the same, accepting both "2026" and "26".

The name score mixes two signals:
- token sort ratio (order-independent string similarity);
- the best of Jaccard similarity and the overlap coefficient. The overlap
  coefficient tolerates extra words on one side only (for example a store
  adding a sponsor or player name to the product title).
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from pricematcher.models import Product
from pricematcher.normalize import strip_accents

try:
    from rapidfuzz.fuzz import token_sort_ratio
except ImportError:  # pragma: no cover - fallback keeps the tool usable without rapidfuzz
    from difflib import SequenceMatcher

    def token_sort_ratio(a: str, b: str) -> float:
        a_sorted = " ".join(sorted(a.split()))
        b_sorted = " ".join(sorted(b.split()))
        return SequenceMatcher(None, a_sorted, b_sorted).ratio() * 100


DEFAULT_THRESHOLD = 82
DEFAULT_STOPWORDS = {"the", "and", "with", "edition", "de", "la", "el", "los", "las", "y", "con"}

YEARS_4 = {str(y) for y in range(2015, 2036)}
YEARS_2 = {y[2:] for y in YEARS_4}
_RE_YEAR_2 = re.compile(r"\b(" + "|".join(sorted(YEARS_2)) + r")\b")


def normalize_name(name: str, brand: str = "", stopwords: set[str] = DEFAULT_STOPWORDS) -> str:
    """Lowercase, remove accents, brand, years, punctuation and stopwords."""
    text = strip_accents(name.lower())
    if brand:
        text = re.sub(re.escape(strip_accents(brand.lower())), "", text)
    text = re.sub(r"\b20\d{2}\b", "", text)
    text = _RE_YEAR_2.sub("", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    tokens = [t for t in text.split() if t not in stopwords and len(t) > 1]
    return " ".join(tokens)


def model_numbers(name: str) -> set[str]:
    """Numbers in the name that are not years: '3', '2.0', '11'..."""
    return set(re.findall(r"\d+(?:[.,]\d+)*", name.lower())) - YEARS_4 - YEARS_2


def years(name: str) -> set[str]:
    """Years in the name, normalised to two digits ('2026' and '26' -> '26')."""
    text = name.lower()
    found = {y[2:] for y in re.findall(r"\b(20\d{2})\b", text)}
    found |= set(_RE_YEAR_2.findall(text))
    return found


def jaccard(a: str, b: str) -> float:
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def overlap_coefficient(a: str, b: str) -> float:
    """Share of the shorter name contained in the longer one."""
    ta, tb = set(a.split()), set(b.split())
    smaller = min(len(ta), len(tb))
    if smaller < 2:
        return 0.0
    return len(ta & tb) / smaller


def name_score(a: str, b: str, brand: str = "", stopwords: set[str] = DEFAULT_STOPWORDS) -> int:
    """Similarity between two product names, 0-100."""
    na = normalize_name(a, brand, stopwords)
    nb = normalize_name(b, brand, stopwords)
    sort_ratio = token_sort_ratio(na, nb)
    token_sim = max(jaccard(na, nb), overlap_coefficient(na, nb))
    return round(sort_ratio * 0.4 + token_sim * 100 * 0.6)


def best_name_match(
    reference: str,
    candidates: list[Product],
    brand: str = "",
    threshold: int = DEFAULT_THRESHOLD,
    stopwords: set[str] = DEFAULT_STOPWORDS,
) -> tuple[Product | None, int]:
    """Best candidate by name, or (None, 0) if nothing reaches the threshold."""
    ref_numbers, ref_years = model_numbers(reference), years(reference)
    best, best_score = None, 0
    for cand in candidates:
        cand_numbers, cand_years = model_numbers(cand.name), years(cand.name)
        if ref_numbers and cand_numbers and ref_numbers != cand_numbers:
            continue
        if ref_years and cand_years and ref_years != cand_years:
            continue
        score = name_score(reference, cand.name, brand, stopwords)
        if score > best_score:
            best, best_score = cand, score
    return (best, best_score) if best_score >= threshold else (None, 0)


@dataclass
class Match:
    product: Product
    method: str  # "EAN" or "name"
    score: int  # 100 for EAN matches


class StoreIndex:
    """Pre-indexed products of one store, ready to be matched against."""

    def __init__(self, products: list[Product]):
        self.by_brand: dict[str, list[Product]] = defaultdict(list)
        self.by_ean: dict[str, Product] = {}
        for p in products:
            self.by_brand[p.brand.upper()].append(p)
            if p.ean:
                self.by_ean[p.ean] = p

    def find(
        self,
        product: Product,
        threshold: int = DEFAULT_THRESHOLD,
        stopwords: set[str] = DEFAULT_STOPWORDS,
    ) -> Match | None:
        if product.ean and product.ean in self.by_ean:
            return Match(self.by_ean[product.ean], "EAN", 100)
        cand, score = best_name_match(
            product.name, self.by_brand.get(product.brand.upper(), []),
            brand=product.brand, threshold=threshold, stopwords=stopwords,
        )
        return Match(cand, "name", score) if cand else None


@dataclass
class ComparisonRow:
    own: Product
    matches: dict[str, Match | None] = field(default_factory=dict)

    @property
    def competitor_prices(self) -> dict[str, float]:
        return {s: m.product.price for s, m in self.matches.items()
                if m and isinstance(m.product.price, float)}

    @property
    def cheapest_competitor(self) -> tuple[str, float] | None:
        prices = self.competitor_prices
        if not prices:
            return None
        store = min(prices, key=prices.get)
        return store, prices[store]

    @property
    def difference_vs_cheapest(self) -> float | None:
        """Own price minus the cheapest competitor price (positive = we are more expensive)."""
        cheapest = self.cheapest_competitor
        if cheapest is None or not isinstance(self.own.price, float):
            return None
        return round(self.own.price - cheapest[1], 2)


def compare(
    own: list[Product],
    competitors: dict[str, list[Product]],
    threshold: int = DEFAULT_THRESHOLD,
    stopwords: set[str] = DEFAULT_STOPWORDS,
) -> list[ComparisonRow]:
    """Match every own product against every competitor store."""
    indexes = {name: StoreIndex(products) for name, products in competitors.items()}
    rows = []
    for p in own:
        row = ComparisonRow(own=p)
        for store, index in indexes.items():
            row.matches[store] = index.find(p, threshold, stopwords)
        rows.append(row)
    return rows


def coverage_by_brand(rows: list[ComparisonRow]) -> dict[str, dict[str, int]]:
    """Per brand: how many own products have at least one competitor match."""
    result: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "matched": 0})
    for row in rows:
        brand = row.own.brand.upper()
        result[brand]["total"] += 1
        if any(row.matches.values()):
            result[brand]["matched"] += 1
    return dict(result)
