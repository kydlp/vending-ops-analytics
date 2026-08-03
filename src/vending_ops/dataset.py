"""サンプルデータの読み込み。"""

from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from .models import Contract, DailySale, Dataset, Machine, Method, OtherSale, PriceTable, UnitPrice

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"


def _rows(path: Path):
    with path.open(encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def load_dataset(directory: Path | str = SAMPLE_DIR) -> Dataset:
    d = Path(directory)
    machines = [
        Machine(r["code"], r["label"], r["location_type"], int(r["lanes"]), int(r["tiers"]))
        for r in _rows(d / "machines.csv")
    ]
    prices = PriceTable([
        UnitPrice(dt.date.fromisoformat(r["effective_from"]), int(r["price"]))
        for r in _rows(d / "prices.csv")
    ])
    contracts = [
        Contract(
            lessor=r["lessor"],
            machine_code=r["machine_code"],
            method=Method(r["method"]),
            rate=float(r["rate"]),
            per_visit=int(r["per_visit"]),
            visits=int(r["visits"]),
            monthly_fixed=int(r["monthly_fixed"]),
            note=r["note"],
        )
        for r in _rows(d / "contracts.csv")
    ]
    sales = [
        DailySale(
            dt.date.fromisoformat(r["date"]), r["machine_code"],
            int(r["units"]), int(r["gross"]), int(r["cash"]), int(r["cashless"]),
        )
        for r in _rows(d / "daily_sales.csv")
    ]
    other = [
        OtherSale(r["month"], r["channel"], r["label"], int(r["amount"]))
        for r in _rows(d / "other_sales.csv")
    ]
    return Dataset(machines=machines, prices=prices, contracts=contracts,
                   sales=sales, other_sales=other)


def load_demo_dataset() -> Dataset:
    return load_dataset(SAMPLE_DIR)
