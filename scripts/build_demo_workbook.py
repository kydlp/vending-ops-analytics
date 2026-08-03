"""サンプルデータからブックを生成し、Python 側の再計算と突合する。

ブックの数式が正しいことは、openpyxl では確かめられない（数式は文字列としてしか
書かれず、値は入らない）。なので LibreOffice に一度計算させて、その結果を
Python 実装の答えと突き合わせる。ここが合わないまま出すと、
「綺麗になったが金額が変わったブック」を渡すことになる。
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vending_ops.aggregate import MonthlyTotal, monthly_totals  # noqa: E402
from vending_ops.dataset import load_demo_dataset  # noqa: E402
from vending_ops.reconcile import reconcile  # noqa: E402
from vending_ops.settlement import settle  # noqa: E402
from vending_ops.workbook import build_workbook  # noqa: E402

SOFFICE_CANDIDATES = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    "/usr/bin/soffice",
    "soffice",
]


def python_side(month: str) -> dict[str, int]:
    dataset = load_demo_dataset()
    totals = monthly_totals(dataset.sales)
    out: dict[str, int] = {}
    for c in dataset.contracts:
        t = totals.get((month, c.machine_code), MonthlyTotal(0, 0, 0, 0))
        line = settle(c, t)
        out[f"{c.lessor}|{c.machine_code}"] = line.amount
    return out


def workbook_side(path: Path) -> dict[str, int] | None:
    """LibreOffice に再計算させ、SETTLEMENT の値を読み戻す。"""
    soffice = next((p for p in SOFFICE_CANDIDATES if shutil.which(p) or Path(p).exists()), None)
    if soffice is None:
        return None

    import openpyxl

    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [soffice, "--headless", "--norestore", "--convert-to", "xlsx",
             "--outdir", tmp, str(path)],
            check=True, capture_output=True, timeout=180,
        )
        recalced = Path(tmp) / path.name
        wb = openpyxl.load_workbook(recalced, data_only=True)
        ws = wb["SETTLEMENT"]
        out: dict[str, int] = {}
        for row in ws.iter_rows(min_row=6):
            key, amount = row[2].value, row[8].value
            if not key:
                continue
            out[str(key)] = int(round(float(amount or 0)))
        return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/demo.xlsx")
    ap.add_argument("--month", default=None, help="対象月 (YYYY-MM)。既定は最新月")
    args = ap.parse_args()

    dataset = load_demo_dataset()
    month = args.month or max(s.date.strftime("%Y-%m") for s in dataset.sales)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    build_workbook(dataset, out)
    print(f"built {out}  (対象月: {month})")

    expected = python_side(month)
    actual = workbook_side(out)
    if actual is None:
        print("LibreOffice が見つからないので、数式側の検算はスキップした")
        return 0

    findings = reconcile(actual, expected)
    if findings:
        print(f"\n数式と Python 実装が {len(findings)} 件ずれている:")
        for f in findings:
            print(f"  {f.key:24} workbook={f.computed} python={f.legacy} ({f.reason})")
        return 1

    print(f"数式側と Python 側が {len(expected)} 件すべて一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
