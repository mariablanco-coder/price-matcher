"""Command-line entry point.

    python -m pricematcher config.yaml
    python -m pricematcher config.yaml -o prices.xlsx
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import yaml

from pricematcher.http import Fetcher
from pricematcher.matching import DEFAULT_STOPWORDS, DEFAULT_THRESHOLD, compare, coverage_by_brand
from pricematcher.models import Product, deduplicate
from pricematcher.report import write_report
from pricematcher.sources import build_sources

log = logging.getLogger("pricematcher")


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def fetch_all(sources) -> dict[str, list[Product]]:
    """Run every source. Different stores run in parallel; one store's errors don't stop the rest."""
    results: dict[str, list[Product]] = defaultdict(list)

    def run(source):
        try:
            return source.name, source.fetch()
        except Exception as e:  # noqa: BLE001 - report and keep going with the other stores
            log.warning("  %s: error (%s)", source.name, e)
            return source.name, []

    with ThreadPoolExecutor(max_workers=5) as pool:
        for name, products in pool.map(run, sources):
            results[name].extend(products)
    return {name: deduplicate(products) for name, products in results.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Compare your catalogue's prices against other online stores.")
    ap.add_argument("config", help="YAML config file (see config.example.yaml)")
    ap.add_argument("-o", "--output", help="Excel file to write (default: prices_<date>.xlsx)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(message)s")

    cfg = load_config(args.config)
    brands = [b.upper() for b in cfg.get("brands", [])]
    net = cfg.get("network", {})
    fetcher = Fetcher(delay=net.get("delay_seconds", 2.0), respect_robots=net.get("respect_robots", True))
    matching = cfg.get("matching", {})
    threshold = matching.get("threshold", DEFAULT_THRESHOLD)
    stopwords = DEFAULT_STOPWORDS | {w.lower() for w in matching.get("extra_stopwords", [])}

    own_cfg = cfg["own_catalogue"]
    own_name = own_cfg["name"]
    log.info("Reading your catalogue (%s)...", own_name)
    own = fetch_all(build_sources(own_cfg, brands, fetcher)).get(own_name, [])
    if brands:
        own = [p for p in own if p.brand.upper() in brands]
    if not own:
        log.error("Your catalogue is empty: nothing to compare.")
        return 1

    log.info("Fetching %d competitor store(s)...", len(cfg.get("competitors", [])))
    sources = [s for c in cfg.get("competitors", []) for s in build_sources(c, brands, fetcher)]
    competitors = fetch_all(sources)
    for name, products in competitors.items():
        log.info("  %s: %d products", name, len(products))

    rows = compare(own, competitors, threshold, stopwords)
    cov = coverage_by_brand(rows)
    matched = sum(c["matched"] for c in cov.values())
    log.info("Matched %d/%d of your products in at least one store.", matched, len(own))

    output = args.output or cfg.get("output") or f"prices_{datetime.now():%Y%m%d_%H%M}.xlsx"
    write_report(output, own_name, own, competitors, rows)
    log.info("Report saved: %s", output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
