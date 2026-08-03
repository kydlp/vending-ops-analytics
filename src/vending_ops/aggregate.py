"""集計。

「合計」ではなく「1回あたり」で持つのが肝。月ごとに土曜が4回だったり5回だったりする
ので、合計で曜日を比べると営業日数の差を需要の差と読み違える。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .models import DailySale

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


@dataclass(frozen=True)
class MonthlyTotal:
    units: int
    gross: int
    cash: int
    cashless: int


def monthly_totals(sales: list[DailySale]) -> dict[tuple[str, str], MonthlyTotal]:
    acc: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for s in sales:
        key = (s.date.strftime("%Y-%m"), s.machine_code)
        bucket = acc[key]
        bucket[0] += s.units
        bucket[1] += s.gross
        bucket[2] += s.cash
        bucket[3] += s.cashless
    return {k: MonthlyTotal(*v) for k, v in acc.items()}


class WeekdayProfile(dict):
    """曜日 -> 1日あたり平均本数。peak / trough / spread を添えて返す。"""

    @property
    def peak(self) -> str:
        return max(self, key=lambda d: self[d])

    @property
    def trough(self) -> str:
        return min(self, key=lambda d: self[d])

    @property
    def spread(self) -> float:
        low = self[self.trough]
        return self[self.peak] / low if low else float("inf")


def weekday_profile(sales: list[DailySale], machine_code: str | None = None) -> WeekdayProfile:
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for s in sales:
        if machine_code and s.machine_code != machine_code:
            continue
        bucket = acc[WEEKDAYS[s.date.weekday()]]
        bucket[0] += s.units
        bucket[1] += 1
    return WeekdayProfile(
        (day, acc[day][0] / acc[day][1]) for day in WEEKDAYS if day in acc
    )


def cashless_ratio(total: MonthlyTotal) -> float:
    return total.cashless / total.gross if total.gross else 0.0


def stockout_loss(
    empty_lanes: int, hours: float, daily_units_per_lane: float, unit_price: int
) -> int:
    """売切レーン × 空だった時間を、機会損失の金額に換算する。

    「9レーン売切」だけでは誰も動かないが、「その間に7万円分売れなかった」なら動く。
    その号機の実測ペース（daily_units_per_lane）を使うので、暇な号機を過大評価しない。
    """
    if empty_lanes <= 0 or hours <= 0:
        return 0
    lost_units = empty_lanes * daily_units_per_lane * (hours / 24.0)
    return int(lost_units * unit_price)
