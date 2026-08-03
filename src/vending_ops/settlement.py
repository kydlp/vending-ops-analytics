"""設置先への支払額の計算。

方式が3種類あるのに、元の手作業ファイルは支払先ごとに別シート・別数式で書かれていた
（同じ計算が11回コピーされ、うち何枚かだけ壊れていた）。ここでは1つの関数に閉じ込め、
支払先が増えても契約マスタに1行足すだけで済むようにする。
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .aggregate import MonthlyTotal
from .models import Contract, Method


@dataclass(frozen=True)
class SettlementLine:
    lessor: str
    machine_code: str
    method: Method
    base: int          # 計算の土台（料率＝総売上／現金渡し＝現金売上）
    deductions: int    # 管理手数料・保管費など
    amount: int        # 実際に支払う（または受け取る）金額
    needs_review: bool
    note: str = ""


def _yen(value: Decimal | float) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def settle(contract: Contract, totals: MonthlyTotal) -> SettlementLine:
    if contract.method is Method.UNKNOWN:
        return SettlementLine(
            contract.lessor, contract.machine_code, contract.method,
            base=totals.gross, deductions=0, amount=0, needs_review=True,
            note=contract.note or "契約条件が不明のため未計算",
        )

    if contract.method is Method.RATE:
        if contract.rate <= 0:
            raise ValueError(f"{contract.lessor}: 料率契約なのに料率が設定されていない")
        # 賃料は総売上に対して掛ける。決済手数料を引いてから掛けるのではない
        amount = _yen(Decimal(totals.gross) * Decimal(str(contract.rate)))
        return SettlementLine(
            contract.lessor, contract.machine_code, contract.method,
            base=totals.gross, deductions=0, amount=amount,
            needs_review=False, note=contract.note,
        )

    # 現金渡し：機械の現金だけが土台。総売上ではない
    deductions = contract.per_visit * contract.visits + contract.monthly_fixed
    amount = totals.cash - deductions
    if amount < 0:
        return SettlementLine(
            contract.lessor, contract.machine_code, contract.method,
            base=totals.cash, deductions=deductions, amount=0, needs_review=True,
            note="控除額が現金売上を上回る。回数または現金の取込を確認すること",
        )
    return SettlementLine(
        contract.lessor, contract.machine_code, contract.method,
        base=totals.cash, deductions=deductions, amount=amount,
        needs_review=False, note=contract.note,
    )
