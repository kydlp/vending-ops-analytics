"""合成サンプルデータの生成（決定的）。

実案件のデータは一切含まない。実在の号機名・設置先名・実売上は使わず、
「形だけ」を再現する ── 曜日で需要が2〜3倍振れること、号機によって現金比率が
10%台から50%台までばらつくこと、期中に単価改定が入ること。
分析コードとブック生成の検証には、この形が保たれていれば足りる。
"""

from __future__ import annotations

import csv
import datetime as dt
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "sample"

# code, label, location_type, 規模係数, 現金比率, 曜日の振れ幅
MACHINES = [
    ("VM-01", "Arcade A",        "urban_arcade",      1.00, 0.49, 1.7),
    ("VM-02", "Transit Mall",    "commuter_mall",     0.62, 0.12, 3.3),
    ("VM-03", "Night District",  "nightlife_street",  0.64, 0.53, 2.1),
    ("VM-04", "Tourist Street",  "tourist_district",  0.58, 0.38, 1.9),
    ("VM-05", "Regional Mall",   "regional_mall",     0.63, 0.35, 2.3),
    ("VM-06", "Station Store",   "terminal_station",  0.52, 0.55, 2.4),
    ("VM-07", "Suburban Mall",   "suburban_mall",     0.39, 0.40, 3.2),
    ("VM-08", "Arcade B",        "urban_arcade",      0.13, 0.30, 1.8),
]

PRICES = [(dt.date(2025, 8, 1), 800), (dt.date(2026, 3, 1), 860)]

# lessor, machine, method, rate, per_visit, visits, monthly_fixed, note
CONTRACTS = [
    ("LESSOR-01", "VM-06", "rate", 0.12, 0, 0, 0, ""),
    ("LESSOR-02", "VM-05", "rate", 0.12, 0, 0, 0, ""),
    ("LESSOR-03", "VM-05", "rate", 0.06, 0, 0, 0, "別チャネル分も同率"),
    ("LESSOR-04", "VM-01", "rate", 0.14, 0, 0, 0, ""),
    ("LESSOR-05", "VM-08", "rate", 0.09, 0, 0, 0, ""),
    ("LESSOR-06", "VM-02", "rate", 0.11, 0, 0, 0, ""),
    ("LESSOR-07", "VM-07", "rate", 0.07, 0, 0, 0, "旧ファイルは合計を手打ちで上書きしていた"),
    ("LESSOR-08", "VM-05", "cash_handover", 0, 2500, 18, 0, "回数は補充日ベース（要確認）"),
    ("LESSOR-09", "VM-04", "cash_handover", 0, 2800, 18, 15000, "月額はストッカー保管費"),
    ("LESSOR-10", "VM-03", "unknown", 0, 0, 0, 0, "旧ファイルが #REF! で計算不成立。契約条件が復元できない"),
]

OTHER_SALES = [
    ("2026-06", "ec", "EC-A", 1_800_000),
    ("2026-06", "ec", "EC-B", 900_000),
    ("2026-06", "ec", "GIFT", 220_000),
    ("2026-06", "event", "POPUP-A", 450_000),
    ("2026-06", "event", "POPUP-B", 130_000),
    ("2026-06", "wholesale", "WS-A", 110_000),
]

WEEKDAY_SHAPE = [0.72, 0.70, 0.55, 0.78, 0.72, 1.30, 1.25]  # Mon..Sun


def price_on(day: dt.date) -> int:
    return [p for d, p in PRICES if d <= day][-1]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20260804)

    with (OUT / "machines.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["code", "label", "location_type", "lanes", "tiers"])
        for code, label, loc, *_ in MACHINES:
            w.writerow([code, label, loc, 10, 10])

    with (OUT / "prices.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["effective_from", "price"])
        for d, p in PRICES:
            w.writerow([d.isoformat(), p])

    with (OUT / "contracts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["lessor", "machine_code", "method", "rate",
                    "per_visit", "visits", "monthly_fixed", "note"])
        w.writerows(CONTRACTS)

    with (OUT / "other_sales.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["month", "channel", "label", "amount"])
        w.writerows(OTHER_SALES)

    start, end = dt.date(2025, 8, 1), dt.date(2026, 7, 31)
    with (OUT / "daily_sales.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "machine_code", "units", "gross", "cash", "cashless"])
        day = start
        while day <= end:
            price = price_on(day)
            season = 1.0 + 0.18 * (1 if day.month in (7, 8) else 0)
            for code, _, _, scale, cash_ratio, swing in MACHINES:
                shape = WEEKDAY_SHAPE[day.weekday()] ** (swing / 2.0)
                base = 42 * scale * shape * season
                units = max(0, int(rng.gauss(base, base * 0.22)))
                gross = units * price
                cash = int(round(gross * rng.gauss(cash_ratio, 0.05) / price) * price)
                cash = min(max(cash, 0), gross)
                w.writerow([day.isoformat(), code, units, gross, cash, gross - cash])
            day += dt.timedelta(days=1)

    print(f"wrote sample data to {OUT}")


if __name__ == "__main__":
    main()
