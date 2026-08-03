import re

import openpyxl
import pytest

from vending_ops.dataset import load_demo_dataset
from vending_ops.workbook import build_workbook

PRICE_LITERALS = re.compile(r"(?<![0-9.])(800|860|760|520)(?![0-9.])")
DIRECT_CELL_REF = re.compile(r"'[^']+'!\$?[A-Z]{1,2}\$?[0-9]+(?!:)")


@pytest.fixture(scope="module")
def book(tmp_path_factory):
    path = tmp_path_factory.mktemp("wb") / "demo.xlsx"
    build_workbook(load_demo_dataset(), path)
    return openpyxl.load_workbook(path)


def formulas(book):
    for ws in book.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    yield ws.title, cell.coordinate, cell.value


def test_the_book_opens_and_leads_with_a_readme(book):
    assert book.sheetnames[0] == "README"


def test_masters_inputs_outputs_are_separate_sheets(book):
    for name in ("M_machine", "M_price", "M_contract", "IN_daily", "AGG_machine", "SETTLEMENT"):
        assert name in book.sheetnames


def test_every_lessor_gets_its_own_invoice_sheet(book):
    dataset = load_demo_dataset()
    lessors = {c.lessor for c in dataset.contracts}
    invoices = {n for n in book.sheetnames if n.startswith("INV_")}
    assert len(invoices) == len(lessors)


def test_no_formula_hardcodes_a_unit_price(book):
    # 単価は M_price から引くこと。数式に単価を直接書いた瞬間、値上げのたびに全数式を触ることになる
    offenders = [(s, c, f) for s, c, f in formulas(book) if PRICE_LITERALS.search(f)]
    assert offenders == []


def test_no_formula_points_at_a_single_cell_on_another_sheet(book):
    # ='Sheet1'!AE3 形式の直参照は、行を1本足しただけで全部ずれる
    offenders = [(s, c, f) for s, c, f in formulas(book) if DIRECT_CELL_REF.search(f)]
    assert offenders == []


def test_aggregation_is_done_with_criteria_functions(book):
    agg = [f for s, c, f in formulas(book) if s.startswith("AGG_")]
    assert agg
    assert all("SUMIFS" in f or "SUM(" in f or "IFERROR" in f or "COUNTIFS" in f for f in agg)


def test_the_book_asks_excel_to_recalculate_on_open(book):
    # openpyxl は数式のキャッシュ値を書かない。これが False だと開いた人には空白に見える
    assert book.calculation.fullCalcOnLoad is True


def test_contracts_needing_review_are_listed_on_the_checklist(book):
    ws = book["CHECKLIST"]
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
    for contract in load_demo_dataset().contracts:
        if contract.needs_review:
            assert contract.lessor in text
