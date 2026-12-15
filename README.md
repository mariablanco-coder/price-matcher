# price-matcher

**Compare your catalogue's prices against other online stores, product by product.**

It downloads competitor catalogues, finds which of their products are the same as yours (by barcode, or by name when there is no barcode) and writes an Excel report showing who is cheapest for each product.

It started as a daily pricing tool at a sports retailer, comparing thousands of products across several stores. This is a generic, config-driven version: no store-specific code, and the store list lives in a private config file.

```
$ python -m pricematcher examples/demo/config.yaml
Reading your catalogue (My Store)...
Fetching 3 competitor store(s)...
  Store A: 7 products
  Store B: 6 products
  Store C: 4 products
Matched 10/12 of your products in at least one store.
Report saved: demo_report.xlsx
```

## The hard part: knowing it's the same product

Stores rarely write product names the same way:

| Your catalogue | Another store | Same product? |
|---|---|---|
| Aerox Vortex 3 **2026** | Racket Aerox Vortex 3 **26** | ✅ yes: same year, written differently |
| Brava Nova Light 2026 | Brava Nova Light 2026 - **Ana Ruiz** | ✅ yes: a player name added on one side |
| Brava Strike **2.0** 2025 | Brava Strike **3.0** 2025 | ❌ no: different model number |
| Corvus Atlas 11 **2024** | Corvus Atlas 11 **2025** | ❌ no: different year |

The matcher works in two steps:

1. **Barcode (EAN)**: if both products have the same EAN, it's a match. No guessing.
2. **Name**, when there is no barcode:
   - names are normalised: lowercase, no accents, no brand, no punctuation, no generic words;
   - **hard rules** discard candidates with a different model number or a different year (accepting both `2026` and `26`);
   - the remaining candidates get a score that combines token-sort similarity (word order doesn't matter) with the best of **Jaccard similarity** and the **overlap coefficient**. The overlap coefficient tolerates extra words on one side only, like a player name or a sponsor;
   - the best candidate is accepted only above a threshold (82 by default).

The hard rules matter more than the score: in product catalogues, "Model 2.0" and "Model 3.0" look almost identical as text, but they are different products with different prices.

## Features

- 🛒 **Shopify stores** through their public `products.json` endpoint: structured data with prices, stock and barcodes, and much lighter for the store than scraping HTML.
- 🧩 **Any HTML listing** described with CSS selectors in the config, with no code changes.
- 🧹 **Defensive scraping** based on real-world issues:
  - some platforms keep returning "full" pages of *other brands* after a brand's catalogue ends, so products that don't mention the expected brand are skipped and pagination stops;
  - some stores redirect unknown categories to a generic listing with a 200 status instead of a 404, and the same filter protects against that.
- 🤝 **Polite by default**: identifies itself, respects `robots.txt` and `Crawl-delay`, waits between requests and never sends parallel requests to the same store.
- 📊 **Excel report**: a summary with coverage per brand, a side-by-side comparison with the cheapest price highlighted, and one sheet per store.
- 🧪 **Offline demo and tests**: three fictional stores (Shopify JSON + HTML) stored as local files.

## Quick start

```bash
git clone https://github.com/mariablanco-coder/price-matcher
cd price-matcher
pip install -r requirements.txt

# Offline demo with fictional stores (no internet needed)
python -m pricematcher examples/demo/config.yaml
```

Open `demo_report.xlsx` to see the result.

## Use it with real stores

```bash
cp config.example.yaml config.yaml   # config.yaml is git-ignored
# edit config.yaml: your brands, your catalogue CSV and the stores to compare
python -m pricematcher config.yaml
```

Your catalogue is a CSV with the columns `brand`, `name`, `price` and, optionally, `ean` and `url`.

Each store is one entry in the config:

```yaml
competitors:
  - name: Some Shopify Store
    type: shopify
    base_url: https://shop.example.com
    collection: all

  - name: Some Other Store
    type: html
    url_template: "https://other.example.com/category/{brand}?page={page}"
    per_brand: [BRAND ONE, BRAND TWO]
    selectors:
      item: .product-item
      name: .product-name a
      price: .price
```

> **Be responsible.** Check each store's terms of use before collecting its prices, keep the default delays, and don't remove the `robots.txt` check.

## Project structure

```
pricematcher/
├── matching.py      # EAN + fuzzy name matching, comparison, coverage
├── sources/
│   ├── shopify.py   # Shopify products.json
│   ├── html.py      # generic HTML listing with CSS selectors
│   └── csv_source.py
├── http.py          # polite fetching: robots.txt, delays, per-store locks
├── report.py        # Excel report
└── cli.py           # config loading and orchestration
```

## Tests

```bash
pip install pytest
pytest
```

## Ideas for next steps

- An evaluation set of manually labelled product pairs, to measure precision and recall and tune the threshold with real numbers.
- Price history, to show trends rather than a single snapshot.
- Email or Teams alerts when a competitor drops below your price.

## License

All rights reserved. Contact me if you'd like to use it.
