"""Excel report: summary, side-by-side comparison and one sheet per store."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from pricematcher.matching import ComparisonRow, coverage_by_brand
from pricematcher.models import Product

HEADER_FILL = PatternFill("solid", fgColor="2C3E50")
HEADER_FONT = Font(bold=True, color="FFFFFF")
CHEAPEST_FILL = PatternFill("solid", fgColor="27AE60")
LIGHT_FILL = PatternFill("solid", fgColor="F2F3F4")
EURO = '#,##0.00 "€"'
PALETTE = ["DDEEFF", "DDFFDD", "FFF3CC", "FFE5CC", "F0E6FA", "DAF7F0", "FADBD8", "E8DAEF"]


def _header(ws, row: int, titles: list[str]) -> None:
    for col, title in enumerate(titles, 1):
        cell = ws.cell(row=row, column=col, value=title)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", wrap_text=True)


def _widths(ws, widths: list[int]) -> None:
    for col, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(col)].width = w


def _summary_sheet(wb, own_name, stores: dict[str, list[Product]], rows: list[ComparisonRow]) -> None:
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws["A1"] = f"Price comparison · {datetime.now():%d/%m/%Y %H:%M}"
    ws["A1"].font = Font(bold=True, size=14)

    coverage = coverage_by_brand(rows)
    total = sum(c["total"] for c in coverage.values())
    matched = sum(c["matched"] for c in coverage.values())
    pct = round(matched / total * 100) if total else 0
    ws["A2"] = f"Coverage: {matched}/{total} of your products ({pct}%) found in at least one other store"
    ws["A2"].font = Font(italic=True, color="12655A", bold=True)

    cheaper = sum(1 for r in rows if (d := r.difference_vs_cheapest) is not None and d < 0)
    pricier = sum(1 for r in rows if (d := r.difference_vs_cheapest) is not None and d > 0)
    ws["A3"] = f"You are the cheapest in {cheaper} products and more expensive than someone in {pricier}."

    _header(ws, 5, ["Brand", "Store", "Products", "In stock", "Average price", f"% of {own_name} matched"])
    r = 6
    for store_i, (store, products) in enumerate(stores.items()):
        fill = PatternFill("solid", fgColor=PALETTE[store_i % len(PALETTE)])
        by_brand: dict[str, list[Product]] = defaultdict(list)
        for p in products:
            by_brand[p.brand].append(p)
        for brand, prods in sorted(by_brand.items()):
            prices = [p.price for p in prods if isinstance(p.price, float)]
            pct_brand = None
            if store == own_name and brand in coverage and coverage[brand]["total"]:
                pct_brand = round(coverage[brand]["matched"] / coverage[brand]["total"] * 100)
            known_stock = [p.available for p in prods if p.available is not None]
            in_stock = sum(known_stock) if known_stock else None  # None = the source doesn't show stock
            values = [brand, store, len(prods), in_stock,
                      round(sum(prices) / len(prices), 2) if prices else None, pct_brand]
            for c, v in enumerate(values, 1):
                cell = ws.cell(row=r, column=c, value=v)
                cell.fill = fill
                if c == 5 and v is not None:
                    cell.number_format = EURO
                if c == 6 and v is not None:
                    cell.number_format = '0"%"'
                    cell.font = Font(bold=True, color="27AE60" if v >= 90 else "F39C12" if v >= 60 else "E74C3C")
            r += 1
    ws.freeze_panes = "A6"
    _widths(ws, [18, 18, 11, 10, 14, 18])


def _comparison_sheet(wb, own_name: str, competitor_names: list[str], rows: list[ComparisonRow]) -> None:
    ws = wb.create_sheet("Comparison")
    ws.sheet_view.showGridLines = False
    titles = ["Brand", "Product", own_name]
    for s in competitor_names:
        titles += [s, f"{s} · matched name", f"{s} · score"]
    titles += ["Cheapest competitor", "You vs cheapest €"]
    _header(ws, 1, titles)

    for r, row in enumerate(rows, 2):
        cheapest = row.cheapest_competitor
        own_price = row.own.price
        own_is_cheapest = cheapest is None or (isinstance(own_price, float) and own_price <= cheapest[1])
        values: list = [row.own.brand, row.own.name, own_price]
        for s in competitor_names:
            m = row.matches.get(s)
            values += [m.product.price if m else None, m.product.name if m else None,
                       ("EAN" if m.method == "EAN" else m.score) if m else None]
        diff = row.difference_vs_cheapest
        values += [cheapest[0] if cheapest else None, diff]

        for c, v in enumerate(values, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.fill = LIGHT_FILL
            title = titles[c - 1]
            is_price = c == 3 or (title in competitor_names)
            if is_price and isinstance(v, float):
                cell.number_format = EURO
                cheapest_here = (c == 3 and own_is_cheapest and cheapest is not None) or (
                    title in competitor_names and cheapest and title == cheapest[0]
                    and not own_is_cheapest)
                if cheapest_here:
                    cell.fill = CHEAPEST_FILL
                    cell.font = Font(bold=True, color="FFFFFF")
            elif title.endswith("matched name"):
                cell.font = Font(italic=True, color="555555")
            elif title.endswith("score") and v is not None:
                cell.alignment = Alignment(horizontal="center")
                if v == "EAN":
                    cell.font = Font(bold=True, color="0B5ED7")
                else:
                    cell.font = Font(bold=True, color="27AE60" if v >= 90 else "F39C12")
            elif title == "You vs cheapest €" and isinstance(v, float):
                cell.number_format = '+#,##0.00 "€";-#,##0.00 "€";0.00 "€"'
                cell.font = Font(bold=True, color="E74C3C" if v > 0 else "27AE60")
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(titles))}{len(rows) + 1}"
    _widths(ws, [14, 38, 12] + [12, 32, 8] * len(competitor_names) + [20, 16])


def _store_sheet(wb, store: str, products: list[Product], color: str) -> None:
    ws = wb.create_sheet(store[:31])
    ws.sheet_view.showGridLines = False
    titles = ["Brand", "Name", "EAN", "Original price", "Price", "In stock", "URL"]
    _header(ws, 1, titles)
    fill = PatternFill("solid", fgColor=color)
    for r, p in enumerate(products, 2):
        values = [p.brand, p.name, p.ean, p.original_price, p.price,
                  None if p.available is None else ("Yes" if p.available else "No"), p.url]
        for c, v in enumerate(values, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.fill = fill
            if c in (4, 5) and isinstance(v, float):
                cell.number_format = EURO
            if c == 7 and v and str(v).startswith("http"):
                cell.hyperlink = v
                cell.font = Font(color="0563C1", underline="single")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:G{len(products) + 1}"
    _widths(ws, [14, 45, 16, 14, 12, 10, 40])


def write_report(path: str, own_name: str, own: list[Product],
                 competitors: dict[str, list[Product]], rows: list[ComparisonRow]) -> str:
    wb = Workbook()
    stores = {own_name: own, **competitors}
    _summary_sheet(wb, own_name, stores, rows)
    _comparison_sheet(wb, own_name, list(competitors), rows)
    for i, (store, products) in enumerate(stores.items()):
        _store_sheet(wb, store, products, PALETTE[i % len(PALETTE)])
    wb.save(path)
    return path
