import datetime as dt

import pytest

from vending_ops.models import Contract, DailySale, Machine, Method, PriceTable, UnitPrice


def test_capacity_is_lanes_times_tiers():
    m = Machine(code="VM-01", label="Urban A", location_type="urban_arcade", lanes=10, tiers=10)
    assert m.capacity == 100


def test_price_table_returns_the_price_in_effect_on_a_given_day():
    table = PriceTable([
        UnitPrice(dt.date(2025, 1, 1), 800),
        UnitPrice(dt.date(2026, 7, 1), 860),
    ])
    assert table.price_on(dt.date(2026, 6, 30)) == 800
    assert table.price_on(dt.date(2026, 7, 1)) == 860
    assert table.price_on(dt.date(2026, 12, 31)) == 860


def test_price_table_is_order_independent():
    table = PriceTable([
        UnitPrice(dt.date(2026, 7, 1), 860),
        UnitPrice(dt.date(2025, 1, 1), 800),
    ])
    assert table.price_on(dt.date(2026, 1, 1)) == 800


def test_price_table_refuses_a_date_before_the_first_price():
    table = PriceTable([UnitPrice(dt.date(2025, 1, 1), 800)])
    with pytest.raises(LookupError):
        table.price_on(dt.date(2024, 12, 31))


def test_daily_sale_rejects_a_split_that_does_not_add_up():
    # 旧ファイルで現金がマイナスになっていた事故を、型の入口で止める
    with pytest.raises(ValueError):
        DailySale(dt.date(2026, 6, 1), "VM-01", units=10, gross=8600, cash=12000, cashless=0)


def test_daily_sale_accepts_a_consistent_split():
    s = DailySale(dt.date(2026, 6, 1), "VM-01", units=10, gross=8600, cash=4100, cashless=4500)
    assert s.cash + s.cashless == s.gross


def test_contract_rejects_a_rate_outside_zero_to_one():
    with pytest.raises(ValueError):
        Contract("LESSOR-01", "VM-01", Method.RATE, rate=15)


def test_unknown_contract_needs_no_numbers():
    c = Contract("LESSOR-09", "VM-04", Method.UNKNOWN, note="旧ファイルが #REF! で復元不能")
    assert c.method is Method.UNKNOWN
