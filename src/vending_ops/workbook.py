"""集計・精算ブックの生成。

設計の芯は4つだけ。

1. **マスタ / 入力 / 集計 / 出力 を層で分ける。** シート名の接頭辞（M_ / IN_ / AGG_ / INV_）が
   そのまま層になっていて、どのセルを人が触ってよいかが名前から分かる。
2. **単価と契約条件を数式に書かない。** 値上げも料率変更もマスタの1行で終わる。
   `=A3*800+B3*520` を書いた瞬間、次の改定で全数式を触ることになる。
3. **セル直参照をやめて条件付き集計にする。** `='Sheet1'!AE3` の連鎖は、行を1本挿すだけで
   全部ずれる。SUMIFS なら並び順にも行数にも依存しない。
4. **同じ計算を支払先の数だけコピーしない。** 精算は SETTLEMENT の1表に集約し、
   請求書シートはそこを参照するだけの薄い層にする。

いずれも「作り込み」ではなく、引き継いだファイルが実際に壊れていた壊れ方への直接の対策。
"""

from __future__ import annotations

from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName

from .aggregate import WEEKDAYS
from .models import Dataset, Method

FONT = "Meiryo"
BLACK = Font(name=FONT, size=10)
BOLD = Font(name=FONT, size=10, bold=True)
TITLE = Font(name=FONT, size=13, bold=True)
NOTE = Font(name=FONT, size=9, color="808080")
INPUT_FONT = Font(name=FONT, size=10, color="0000FF")
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(name=FONT, size=10, bold=True, color="FFFFFF")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
WARN_FILL = PatternFill("solid", fgColor="FCE4D6")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
YEN = '¥#,##0;(¥#,##0);-'
NUM = '#,##0;(#,##0);-'
PCT = "0.0%"

SEL_MONTH = "SEL_MONTH"
HEADER_ROW = 5
FIRST_ROW = 6


def _header(ws, row: int, labels: list[str], widths: list[int] | None = None) -> None:
    for i, label in enumerate(labels, start=1):
        c = ws.cell(row, i, label)
        c.fill, c.font, c.border = HEAD_FILL, HEAD_FONT, BOX
        c.alignment = Alignment(horizontal="center")
    for i, width in enumerate(widths or [], start=1):
        ws.column_dimensions[get_column_letter(i)].width = width


def _title(ws, text: str, note: str = "") -> None:
    ws["A1"] = text
    ws["A1"].font = TITLE
    if note:
        ws["A2"] = note
        ws["A2"].font = NOTE


def _input(cell) -> None:
    cell.font = INPUT_FONT
    cell.fill = INPUT_FILL
    cell.border = BOX


def build_workbook(dataset: Dataset, path: Path | str) -> Path:
    wb = openpyxl.Workbook()
    _readme(wb, dataset)
    _masters(wb, dataset)
    _inputs(wb, dataset)
    _aggregates(wb, dataset)
    _settlement(wb, dataset)
    _invoices(wb, dataset)
    _checklist(wb, dataset)

    wb.defined_names.add(DefinedName(SEL_MONTH, attr_text="AGG_machine!$B$3"))
    # openpyxl は数式のキャッシュ値を書かない。これを立てないと、開いた人には空白に見える
    wb.calculation.fullCalcOnLoad = True

    path = Path(path)
    wb.save(path)
    return path


# --------------------------------------------------------------------------- README
def _readme(wb, dataset: Dataset) -> None:
    ws = wb.active
    ws.title = "README"
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 104

    lines = [
        (TITLE, "自販機 売上・精算ブック（サンプル）"),
        (NOTE, "このブックは合成データから生成されたサンプルです。実案件のデータは含みません。"),
        (None, ""),
        (BOLD, "■ シートの4層"),
        (BLACK, "M_*   マスタ。単価・契約・号機。条件が変わったらここだけ直す"),
        (BLACK, "IN_*  入力。日次の販売実績と、自販機以外の売上"),
        (BLACK, "AGG_* 集計。月次・曜日別。数式のみ。さわらない"),
        (BLACK, "INV_* 出力。支払先ごとの請求書。SETTLEMENT を参照するだけ"),
        (None, ""),
        (BOLD, "■ 触ってよいセル"),
        (INPUT_FONT, "青字＋黄色のセルだけが人の入力。黒字はすべて数式"),
        (None, ""),
        (BOLD, "■ 対象月の切り替え"),
        (BLACK, "AGG_machine の B3（名前定義 SEL_MONTH）を書き換えると、集計も請求書も一斉に切り替わる"),
        (None, ""),
        (BOLD, "■ 先に CHECKLIST を読むこと"),
        (BLACK, "契約条件が確認できていない支払先は、0円ではなく REVIEW として出してある"),
    ]
    for r, (font, text) in enumerate(lines, start=1):
        c = ws.cell(r, 2, text)
        if font:
            c.font = font


# --------------------------------------------------------------------------- masters
def _masters(wb, dataset: Dataset) -> None:
    ws = wb.create_sheet("M_machine")
    _title(ws, "自販機マスタ", "capacity はレーン×段の数式。実機の増設・撤去はこの表に行を足す")
    _header(ws, HEADER_ROW, ["code", "label", "location_type", "lanes", "tiers", "capacity"],
            [12, 18, 20, 8, 8, 10])
    for i, m in enumerate(dataset.machines):
        r = FIRST_ROW + i
        for col, value in enumerate([m.code, m.label, m.location_type, m.lanes, m.tiers], start=1):
            c = ws.cell(r, col, value)
            _input(c)
        c = ws.cell(r, 6, f"=D{r}*E{r}")
        c.font, c.border = BLACK, BOX

    ws = wb.create_sheet("M_price")
    _title(ws, "単価マスタ",
           "値上げは行を足す。過去の単価は消さない ── 消すと過去月の再計算が合わなくなる")
    _header(ws, HEADER_ROW, ["effective_from", "price"], [16, 10])
    for i, p in enumerate(dataset.prices):
        r = FIRST_ROW + i
        c = ws.cell(r, 1, p.effective_from)
        _input(c)
        c.number_format = "yyyy-mm-dd"
        c = ws.cell(r, 2, p.price)
        _input(c)
        c.number_format = YEN

    ws = wb.create_sheet("M_contract")
    _title(ws, "契約マスタ",
           "key = 支払先|号機。1つの支払先が複数号機を持つので、支払先名だけでは引けない")
    _header(ws, HEADER_ROW,
            ["key", "lessor", "machine_code", "method", "rate",
             "per_visit", "visits", "monthly_fixed", "note"],
            [22, 14, 14, 16, 8, 10, 8, 14, 46])
    for i, c_ in enumerate(dataset.contracts):
        r = FIRST_ROW + i
        key = ws.cell(r, 1, f"=B{r}&\"|\"&C{r}")
        key.font, key.border = BLACK, BOX
        values = [c_.lessor, c_.machine_code, c_.method.value, c_.rate,
                  c_.per_visit, c_.visits, c_.monthly_fixed, c_.note]
        for col, value in enumerate(values, start=2):
            cell = ws.cell(r, col, value)
            _input(cell)
        ws.cell(r, 5).number_format = PCT
        for col in (6, 8):
            ws.cell(r, col).number_format = YEN
        if c_.needs_review:
            for col in range(1, 10):
                ws.cell(r, col).fill = WARN_FILL

    ws = wb.create_sheet("M_lessor")
    _title(ws, "支払先マスタ",
           "請求書番号のコードは固定。並び順に依存させないので、支払先が増えても既存番号が動かない")
    _header(ws, HEADER_ROW, ["lessor", "code", "sheet"], [16, 8, 16])
    for i, lessor in enumerate(_lessors(dataset)):
        r = FIRST_ROW + i
        for col, value in enumerate([lessor, f"{i + 1:02d}", f"INV_{lessor}"], start=1):
            cell = ws.cell(r, col, value)
            _input(cell) if col == 2 else setattr(cell, "font", BLACK)
            cell.border = BOX


def _lessors(dataset: Dataset) -> list[str]:
    seen: list[str] = []
    for c in dataset.contracts:
        if c.lessor not in seen:
            seen.append(c.lessor)
    return seen


# --------------------------------------------------------------------------- inputs
def _inputs(wb, dataset: Dataset) -> None:
    ws = wb.create_sheet("IN_daily")
    _title(ws, "日次販売実績（取込）",
           "1行1日1号機。列を横に増やさない ── 号機が増えたら行が増えるだけにする")
    _header(ws, HEADER_ROW,
            ["date", "ym", "weekday", "machine_code", "units", "gross", "cash", "cashless"],
            [12, 10, 10, 14, 10, 12, 12, 12])
    for i, s in enumerate(sorted(dataset.sales, key=lambda s: (s.date, s.machine_code))):
        r = FIRST_ROW + i
        row = [s.date, s.date.strftime("%Y-%m"), WEEKDAYS[s.date.weekday()],
               s.machine_code, s.units, s.gross, s.cash, s.cashless]
        for col, value in enumerate(row, start=1):
            cell = ws.cell(r, col, value)
            cell.font = BLACK
        ws.cell(r, 1).number_format = "yyyy-mm-dd"
        for col in (6, 7, 8):
            ws.cell(r, col).number_format = YEN
    ws.freeze_panes = f"A{FIRST_ROW}"

    ws = wb.create_sheet("IN_other")
    _title(ws, "自販機以外の売上", "EC・催事・卸。1行1件。チャネルが増えても列は増やさない")
    _header(ws, HEADER_ROW, ["month", "channel", "label", "amount"], [12, 14, 18, 14])
    for i, o in enumerate(dataset.other_sales):
        r = FIRST_ROW + i
        for col, value in enumerate([o.month, o.channel, o.label, o.amount], start=1):
            _input(ws.cell(r, col, value))
        ws.cell(r, 4).number_format = YEN


# --------------------------------------------------------------------------- aggregates
def _aggregates(wb, dataset: Dataset) -> None:
    months = sorted({s.date.strftime("%Y-%m") for s in dataset.sales})

    ws = wb.create_sheet("AGG_machine")
    _title(ws, "号機別 月次集計", "B3 が対象月。名前定義 SEL_MONTH として全シートから参照される")
    ws["A3"] = "対象月"
    ws["A3"].font = BOLD
    cell = ws["B3"]
    cell.value = months[-1]
    cell.number_format = "@"   # 「2026-07」を日付に自動変換させない（SUMIFS の突合先は文字列）
    _input(cell)
    _header(ws, HEADER_ROW,
            ["machine_code", "label", "units", "gross", "cash", "cashless", "cashless_ratio"],
            [14, 18, 10, 14, 14, 14, 14])
    for i, m in enumerate(dataset.machines):
        r = FIRST_ROW + i
        ws.cell(r, 1, m.code).font = BLACK
        ws.cell(r, 2, f'=IFERROR(INDEX(M_machine!$B:$B,MATCH($A{r},M_machine!$A:$A,0)),"")')
        for col, src in ((3, "E"), (4, "F"), (5, "G"), (6, "H")):
            ws.cell(r, col,
                    f"=SUMIFS(IN_daily!${src}:${src},"
                    f"IN_daily!$B:$B,{SEL_MONTH},IN_daily!$D:$D,$A{r})")
        ws.cell(r, 7, f"=IFERROR(F{r}/D{r},0)")
        for col in range(2, 8):
            ws.cell(r, col).font = BLACK
            ws.cell(r, col).border = BOX
        for col in (4, 5, 6):
            ws.cell(r, col).number_format = YEN
        ws.cell(r, 3).number_format = NUM
        ws.cell(r, 7).number_format = PCT

    total = FIRST_ROW + len(dataset.machines)
    ws.cell(total, 2, "合計").font = BOLD
    for col in range(3, 7):
        L = get_column_letter(col)
        c = ws.cell(total, col, f"=SUM({L}{FIRST_ROW}:{L}{total - 1})")
        c.font, c.number_format = BOLD, (NUM if col == 3 else YEN)

    ws = wb.create_sheet("AGG_weekday")
    _title(ws, "号機別 曜日プロファイル（全期間・1日あたり平均本数）",
           "合計ではなく平均で持つ。月によって土曜が4回だったり5回だったりするため")
    _header(ws, HEADER_ROW, ["machine_code", "label", *WEEKDAYS, "peak/trough"],
            [14, 18, *[8] * 7, 12])
    for i, m in enumerate(dataset.machines):
        r = FIRST_ROW + i
        ws.cell(r, 1, m.code).font = BLACK
        ws.cell(r, 2, f'=IFERROR(INDEX(M_machine!$B:$B,MATCH($A{r},M_machine!$A:$A,0)),"")')
        for j in range(len(WEEKDAYS)):
            col = 3 + j
            L = get_column_letter(col)
            ws.cell(r, col,
                    f"=IFERROR(SUMIFS(IN_daily!$E:$E,IN_daily!$D:$D,$A{r},IN_daily!$C:$C,{L}${HEADER_ROW})"
                    f"/COUNTIFS(IN_daily!$D:$D,$A{r},IN_daily!$C:$C,{L}${HEADER_ROW}),0)")
            ws.cell(r, col).number_format = "0.0"
        last = get_column_letter(2 + len(WEEKDAYS))
        ws.cell(r, 3 + len(WEEKDAYS),
                f"=IFERROR(MAX(C{r}:{last}{r})/MIN(C{r}:{last}{r}),0)").number_format = "0.00"
        for col in range(2, 4 + len(WEEKDAYS)):
            ws.cell(r, col).font = BLACK
            ws.cell(r, col).border = BOX


# --------------------------------------------------------------------------- settlement
def _settlement(wb, dataset: Dataset) -> None:
    ws = wb.create_sheet("SETTLEMENT")
    _title(ws, "精算（支払先 × 号機）",
           "支払先ごとにシートを分けない。同じ計算が11回コピーされると、そのうち何枚かだけ壊れる")
    _header(ws, HEADER_ROW,
            ["lessor", "machine_code", "key", "method", "gross", "cash",
             "base", "deductions", "amount", "flag"],
            [14, 14, 22, 16, 14, 14, 14, 14, 14, 10])

    for i, c_ in enumerate(dataset.contracts):
        r = FIRST_ROW + i
        ws.cell(r, 1, c_.lessor)
        ws.cell(r, 2, c_.machine_code)
        ws.cell(r, 3, f'=A{r}&"|"&B{r}')
        idx = f'MATCH($C{r},M_contract!$A:$A,0)'
        ws.cell(r, 4, f'=IFERROR(INDEX(M_contract!$D:$D,{idx}),"")')
        for col, src in ((5, "F"), (6, "G")):
            ws.cell(r, col,
                    f"=SUMIFS(IN_daily!${src}:${src},"
                    f"IN_daily!$B:$B,{SEL_MONTH},IN_daily!$D:$D,$B{r})")
        # 現金渡しの土台は現金売上。総売上で計算すると、渡していない金額まで精算対象になる
        ws.cell(r, 7, f'=IF($D{r}="{Method.CASH_HANDOVER.value}",F{r},E{r})')
        ws.cell(r, 8,
                f'=IF($D{r}="{Method.CASH_HANDOVER.value}",'
                f"INDEX(M_contract!$F:$F,{idx})*INDEX(M_contract!$G:$G,{idx})"
                f"+INDEX(M_contract!$H:$H,{idx}),0)")
        ws.cell(r, 9,
                f'=IF($D{r}="{Method.UNKNOWN.value}",0,'
                f'IF($D{r}="{Method.RATE.value}",ROUND(G{r}*INDEX(M_contract!$E:$E,{idx}),0),'
                f"MAX(G{r}-H{r},0)))")
        ws.cell(r, 10,
                f'=IF($D{r}="{Method.UNKNOWN.value}","REVIEW",'
                f'IF(AND($D{r}="{Method.CASH_HANDOVER.value}",G{r}-H{r}<0),"REVIEW",""))')
        for col in range(1, 11):
            ws.cell(r, col).font = BLACK
            ws.cell(r, col).border = BOX
        for col in (5, 6, 7, 8, 9):
            ws.cell(r, col).number_format = YEN
        if c_.needs_review:
            for col in range(1, 11):
                ws.cell(r, col).fill = WARN_FILL

    total = FIRST_ROW + len(dataset.contracts)
    ws.cell(total, 1, "合計").font = BOLD
    c = ws.cell(total, 9, f"=SUM(I{FIRST_ROW}:I{total - 1})")
    c.font, c.number_format = BOLD, YEN


# --------------------------------------------------------------------------- invoices
def _invoices(wb, dataset: Dataset) -> None:
    for lessor in _lessors(dataset):
        rows = [c for c in dataset.contracts if c.lessor == lessor]
        ws = wb.create_sheet(f"INV_{lessor}")
        for col, width in enumerate([4, 26, 14, 14, 14, 16], start=1):
            ws.column_dimensions[get_column_letter(col)].width = width

        ws["E1"] = "発行日"
        ws["F1"] = "=TODAY()"
        ws["F1"].number_format = "yyyy-mm-dd"
        ws["E2"] = "請求番号"
        ws["F2"] = (f'="INV-"&SUBSTITUTE({SEL_MONTH},"-","")&"-"&'
                    f'IFERROR(INDEX(M_lessor!$B:$B,MATCH("{lessor}",M_lessor!$A:$A,0)),"??")')
        ws["B4"] = lessor
        ws["B4"].font = TITLE
        ws["B5"] = "設置手数料 お支払明細"
        ws["B5"].font = BOLD
        ws["B6"] = f"=\"対象期間: \"&{SEL_MONTH}"
        ws["B6"].font = NOTE

        head = 8
        _header(ws, head, ["", "対象", "売上（土台）", "控除", "お支払額", "備考"])
        for i, c_ in enumerate(rows):
            r = head + 1 + i
            key = f'"{lessor}|{c_.machine_code}"'
            ws.cell(r, 2, c_.machine_code)
            ws.cell(r, 3, f"=SUMIFS(SETTLEMENT!$G:$G,SETTLEMENT!$C:$C,{key})")
            ws.cell(r, 4, f"=SUMIFS(SETTLEMENT!$H:$H,SETTLEMENT!$C:$C,{key})")
            ws.cell(r, 5, f"=SUMIFS(SETTLEMENT!$I:$I,SETTLEMENT!$C:$C,{key})")
            ws.cell(r, 6,
                    f'=IF(COUNTIFS(SETTLEMENT!$C:$C,{key},SETTLEMENT!$J:$J,"REVIEW")>0,'
                    f'"要確認: 契約条件が未確定","")')
            for col in range(2, 7):
                ws.cell(r, col).font = BLACK
                ws.cell(r, col).border = BOX
            for col in (3, 4, 5):
                ws.cell(r, col).number_format = YEN

        total = head + 1 + len(rows)
        ws.cell(total, 4, "合計").font = BOLD
        c = ws.cell(total, 5, f"=SUM(E{head + 1}:E{total - 1})")
        c.font, c.number_format, c.border = BOLD, YEN, BOX
        ws.cell(total + 2, 2,
                "※ 金額は日次実績の再集計値です。数字の出どころは SETTLEMENT を参照してください。").font = NOTE


# --------------------------------------------------------------------------- checklist
def _checklist(wb, dataset: Dataset) -> None:
    ws = wb.create_sheet("CHECKLIST")
    _title(ws, "点検 ── 確認が必要なこと",
           "移行時に「分からなかったこと」を消さずに残す。0円で黙って通すより、REVIEW で出す")
    _header(ws, HEADER_ROW, ["区分", "対象", "内容", "状態"], [14, 20, 72, 12])

    r = FIRST_ROW
    for c_ in dataset.contracts:
        if not c_.needs_review and not c_.note:
            continue
        state = "REVIEW" if c_.needs_review else "確認中"
        for col, value in enumerate(
            ["契約条件", f"{c_.lessor} / {c_.machine_code}",
             c_.note or "備考なし", state], start=1
        ):
            cell = ws.cell(r, col, value)
            cell.font, cell.border = BLACK, BOX
            cell.alignment = Alignment(vertical="top", wrap_text=(col == 3))
            if c_.needs_review:
                cell.fill = WARN_FILL
        r += 1

    for question in [
        ("運用", "全号機", "満タン本数をマスタに登録して残数計算を動かすか（機能を使うか自体が未決）"),
        ("運用", "補充", "補充頻度は号機ごとに変えているか。誰が何本入れるかを決めているか"),
        ("原価", "全社", "1本あたり原価と、補充1回あたりのコスト（現状まったく分かっていない）"),
        ("廃棄", "全号機", "月あたりの廃棄本数。期限管理の記録が残っていれば実測できる"),
    ]:
        for col, value in enumerate([*question, "未回答"], start=1):
            cell = ws.cell(r, col, value)
            cell.font, cell.border = BLACK, BOX
            cell.alignment = Alignment(vertical="top", wrap_text=(col == 3))
        r += 1
