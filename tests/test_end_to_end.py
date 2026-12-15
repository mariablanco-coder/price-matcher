import os
from pathlib import Path

from openpyxl import load_workbook

from pricematcher.cli import main

ROOT = Path(__file__).resolve().parent.parent


def test_demo_runs_and_writes_report(tmp_path):
    out = tmp_path / "report.xlsx"
    cwd = os.getcwd()
    os.chdir(ROOT)  # the demo config uses paths relative to the repository root
    try:
        assert main(["examples/demo/config.yaml", "-o", str(out)]) == 0
    finally:
        os.chdir(cwd)

    wb = load_workbook(out)
    assert wb.sheetnames == ["Summary", "Comparison", "My Store", "Store A", "Store B", "Store C"]
    rows = {r[1]: r for r in wb["Comparison"].iter_rows(min_row=2, values_only=True)}
    assert rows["Aerox Vortex 3 2026"][5] == "EAN"
    assert rows["Brava Strike 2.0 2025"][12] is None  # 3.0 in Store A must not match 2.0
    assert rows["Kairo Limited Gold 2023"][12] is None
