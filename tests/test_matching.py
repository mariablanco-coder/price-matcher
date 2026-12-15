from pricematcher.matching import (
    StoreIndex,
    best_name_match,
    compare,
    coverage_by_brand,
    model_numbers,
    normalize_name,
    years,
)
from pricematcher.models import Product


def p(name, brand="AEROX", price=100.0, ean=None, store="S"):
    return Product(store=store, brand=brand, name=name, price=price, ean=ean)


def test_normalize_removes_brand_years_and_punctuation():
    assert normalize_name("Aerox Vortex-3 Racket 2026", "Aerox", {"racket"}) == "vortex"


def test_years_accept_four_and_two_digits():
    assert years("Model X 2026") == years("Model X 26") == {"26"}


def test_model_numbers_ignore_years():
    assert model_numbers("Strike 2.0 2025") == {"2.0"}


def test_different_model_number_is_never_a_match():
    match, _ = best_name_match("Brava Strike 2.0 2025", [p("Brava Strike 3.0 2025", "BRAVA")], brand="Brava")
    assert match is None


def test_different_year_is_never_a_match():
    match, _ = best_name_match("Corvus Atlas 11 2024", [p("Corvus Atlas 11 2025", "CORVUS")], brand="Corvus")
    assert match is None


def test_short_and_long_year_match():
    match, score = best_name_match("Corvus Shadow Team 2026", [p("Corvus Shadow Team 26", "CORVUS")], brand="Corvus")
    assert match is not None and score == 100


def test_extra_words_on_one_side_are_tolerated():
    cand = p("Brava Nova Light 2026 - Ana Ruiz", "BRAVA")  # player name only on one side
    match, _ = best_name_match("Brava Nova Light 2026", [cand], brand="Brava")
    assert match is cand


def test_best_candidate_wins():
    cands = [p("Aerox Vortex Light 2026"), p("Aerox Vortex 2026")]
    match, _ = best_name_match("Aerox Vortex 2026", cands, brand="Aerox")
    assert match.name == "Aerox Vortex 2026"


def test_ean_has_priority_over_name():
    own = p("Completely different title", ean="8400000000017")
    store = StoreIndex([p("Aerox Vortex 3 2026", ean="8400000000017")])
    m = store.find(own)
    assert m.method == "EAN" and m.score == 100


def test_matching_only_within_same_brand():
    store = StoreIndex([p("Vortex 3 2026", brand="BRAVA")])
    assert store.find(p("Vortex 3 2026", brand="AEROX")) is None


def test_compare_cheapest_and_difference():
    own = [p("Aerox Vortex 3 2026", price=190.0)]
    rows = compare(own, {"A": [p("Aerox Vortex 3 2026", price=180.0)],
                         "B": [p("Aerox Vortex 3 2026", price=185.0)]})
    assert rows[0].cheapest_competitor == ("A", 180.0)
    assert rows[0].difference_vs_cheapest == 10.0


def test_coverage_by_brand():
    own = [p("Aerox Vortex 3 2026"), p("Aerox Unique Model 2026")]
    rows = compare(own, {"A": [p("Aerox Vortex 3 2026")]})
    assert coverage_by_brand(rows)["AEROX"] == {"total": 2, "matched": 1}
