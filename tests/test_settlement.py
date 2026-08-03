import pytest

from vending_ops.aggregate import MonthlyTotal
from vending_ops.models import Contract, Method
from vending_ops.settlement import settle


def totals(gross=1_000_000, cash=400_000, units=1_000):
    return MonthlyTotal(units=units, gross=gross, cash=cash, cashless=gross - cash)


def test_rate_contract_pays_a_share_of_gross_sales_with_no_fee_deducted_first():
    # 賃料 = 総売上 × 契約割合。決済手数料を引いてから掛けるのではない（契約確認済みの前提）
    line = settle(Contract("LESSOR-01", "VM-01", Method.RATE, rate=0.15), totals(gross=1_240_000))
    assert line.base == 1_240_000
    assert line.amount == 186_000
    assert line.needs_review is False


def test_rate_contract_rounds_half_up_to_whole_yen():
    line = settle(Contract("LESSOR-02", "VM-02", Method.RATE, rate=0.13), totals(gross=100_005))
    assert line.amount == 13_001


def test_cash_handover_settles_against_cash_sales_not_gross():
    # 現金渡しの支払先は、機械の現金だけを受け取り、そこから手数料を引いて振り込む
    c = Contract("LESSOR-03", "VM-03", Method.CASH_HANDOVER, per_visit=3_000, visits=21)
    line = settle(c, totals(gross=820_000, cash=310_000))
    assert line.base == 310_000        # 総売上ではない
    assert line.deductions == 63_000
    assert line.amount == 247_000


def test_cash_handover_adds_a_monthly_fixed_charge_on_top_of_per_visit_fees():
    c = Contract("LESSOR-04", "VM-04", Method.CASH_HANDOVER,
                 per_visit=3_300, visits=21, monthly_fixed=22_000)
    line = settle(c, totals(gross=700_000, cash=260_000))
    assert line.deductions == 3_300 * 21 + 22_000
    assert line.amount == 260_000 - line.deductions


def test_unknown_contract_yields_zero_and_flags_itself_for_review():
    # 契約条件が復元できない支払先を「0円」で黙って通さない。必ず点検対象として出す
    c = Contract("LESSOR-09", "VM-05", Method.UNKNOWN, note="契約条件が不明")
    line = settle(c, totals(gross=650_000))
    assert line.amount == 0
    assert line.needs_review is True
    assert "不明" in line.note


def test_settlement_never_returns_a_negative_payout():
    c = Contract("LESSOR-05", "VM-06", Method.CASH_HANDOVER, per_visit=10_000, visits=21)
    line = settle(c, totals(gross=100_000, cash=30_000))
    assert line.amount == 0
    assert line.needs_review is True


def test_rate_contract_requires_a_rate():
    with pytest.raises(ValueError):
        settle(Contract("LESSOR-06", "VM-07", Method.RATE, rate=0.0), totals())
