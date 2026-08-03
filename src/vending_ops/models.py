"""ドメイン型。

このモジュールの役割は「ありえない状態を作れなくする」ことに尽きる。
元になった手作業ファイルの事故は、ほぼ全部が
「現金がマイナス」「単価が数式に埋まっている」「契約条件が空欄のまま0円で通る」
の3つに集約できたので、そこを型の入口で止めている。
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum


class Method(str, Enum):
    """設置先への支払い方式。"""

    RATE = "rate"                    # 賃料 = 総売上 × 契約割合
    CASH_HANDOVER = "cash_handover"  # 現金を回収業者が受け取り、手数料を引いて振り込む
    UNKNOWN = "unknown"              # 契約条件が確認できていない。0円で黙って通さない


@dataclass(frozen=True)
class Machine:
    code: str
    label: str
    location_type: str
    lanes: int
    tiers: int

    @property
    def capacity(self) -> int:
        return self.lanes * self.tiers


@dataclass(frozen=True)
class UnitPrice:
    effective_from: dt.date
    price: int


class PriceTable:
    """適用開始日つきの単価表。

    値上げは「行を1本足す」で終わらせる。過去の単価は消さない
    ── 消すと、過去月を再計算したときに違う答えが出るため。
    """

    def __init__(self, prices: list[UnitPrice]):
        if not prices:
            raise ValueError("単価が1件も登録されていない")
        self._prices = sorted(prices, key=lambda p: p.effective_from)

    def price_on(self, day: dt.date) -> int:
        applicable = [p for p in self._prices if p.effective_from <= day]
        if not applicable:
            raise LookupError(f"{day} 時点の単価が未登録（最古の適用開始日は {self._prices[0].effective_from}）")
        return applicable[-1].price

    def __iter__(self):
        return iter(self._prices)

    def __len__(self) -> int:
        return len(self._prices)


@dataclass(frozen=True)
class Contract:
    lessor: str
    machine_code: str
    method: Method
    rate: float = 0.0
    per_visit: int = 0
    visits: int = 0
    monthly_fixed: int = 0
    note: str = ""

    def __post_init__(self):
        if not 0.0 <= self.rate <= 1.0:
            raise ValueError(f"契約割合は 0〜1 で持つ（受け取った値: {self.rate}）")
        for name in ("per_visit", "visits", "monthly_fixed"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} が負")

    @property
    def needs_review(self) -> bool:
        return self.method is Method.UNKNOWN


@dataclass(frozen=True)
class DailySale:
    date: dt.date
    machine_code: str
    units: int
    gross: int
    cash: int
    cashless: int

    def __post_init__(self):
        if min(self.units, self.gross, self.cash, self.cashless) < 0:
            raise ValueError("販売実績に負の値が入っている")
        if self.cash + self.cashless != self.gross:
            raise ValueError(
                f"現金{self.cash} + キャッシュレス{self.cashless} が総額{self.gross} に一致しない"
            )


@dataclass(frozen=True)
class OtherSale:
    """自販機以外の売上（EC・催事・卸）。1行1件で持ち、列を増やさない。"""

    month: str
    channel: str
    label: str
    amount: int


@dataclass
class Dataset:
    machines: list[Machine] = field(default_factory=list)
    prices: PriceTable | None = None
    contracts: list[Contract] = field(default_factory=list)
    sales: list[DailySale] = field(default_factory=list)
    other_sales: list[OtherSale] = field(default_factory=list)
