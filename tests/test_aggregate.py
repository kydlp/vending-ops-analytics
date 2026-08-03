import datetime as dt

from vending_ops.aggregate import (
    cashless_ratio,
    monthly_totals,
    stockout_loss,
    weekday_profile,
)
from vending_ops.models import DailySale


def sale(day, machine, units, gross, cash):
    return DailySale(day, machine, units=units, gross=gross, cash=cash, cashless=gross - cash)


SALES = [
    sale(dt.date(2026, 6, 1), "VM-01", 10, 8_600, 4_300),   # Mon
    sale(dt.date(2026, 6, 6), "VM-01", 30, 25_800, 8_600),  # Sat
    sale(dt.date(2026, 6, 8), "VM-01", 12, 10_320, 0),      # Mon
    sale(dt.date(2026, 6, 13), "VM-01", 40, 34_400, 0),     # Sat
    sale(dt.date(2026, 7, 4), "VM-01", 20, 17_200, 8_600),  # Sat, next month
    sale(dt.date(2026, 6, 6), "VM-02", 5, 4_300, 4_300),
]


def test_monthly_totals_are_keyed_by_month_and_machine():
    t = monthly_totals(SALES)
    assert t[("2026-06", "VM-01")].units == 92
    assert t[("2026-06", "VM-01")].gross == 79_120
    assert t[("2026-07", "VM-01")].units == 20
    assert t[("2026-06", "VM-02")].gross == 4_300


def test_monthly_totals_keep_the_cash_cashless_split():
    t = monthly_totals(SALES)[("2026-06", "VM-01")]
    assert t.cash == 12_900
    assert t.cashless == 66_220
    assert t.cash + t.cashless == t.gross


def test_weekday_profile_averages_per_occurrence_not_per_month():
    # 月に2回しかない土曜と4回ある月曜を、同じ「合計」で比べない
    p = weekday_profile(SALES, machine_code="VM-01")
    assert p["Mon"] == 11.0     # (10 + 12) / 2
    assert p["Sat"] == 30.0     # (30 + 40 + 20) / 3


def test_weekday_profile_reports_the_peak_to_trough_ratio():
    p = weekday_profile(SALES, machine_code="VM-01")
    assert p.peak == "Sat"
    assert p.trough == "Mon"
    assert round(p.spread, 2) == 2.73


def test_cashless_ratio_is_a_share_of_gross():
    t = monthly_totals(SALES)[("2026-06", "VM-01")]
    assert round(cashless_ratio(t), 3) == 0.837


def test_cashless_ratio_of_an_idle_machine_is_zero_not_a_crash():
    from vending_ops.aggregate import MonthlyTotal

    assert cashless_ratio(MonthlyTotal(0, 0, 0, 0)) == 0.0


def test_stockout_loss_converts_empty_lane_hours_into_yen():
    # 売切コラム × 経過時間を、その号機の日販ペースで金額換算する
    loss = stockout_loss(empty_lanes=9, hours=36, daily_units_per_lane=6.0, unit_price=860)
    assert loss == 69_660


def test_stockout_loss_is_zero_when_nothing_is_empty():
    assert stockout_loss(empty_lanes=0, hours=48, daily_units_per_lane=6.0, unit_price=860) == 0
