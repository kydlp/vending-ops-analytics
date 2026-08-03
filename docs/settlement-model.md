# 精算モデル ── 契約方式3種

> 実装：[`src/vending_ops/settlement.py`](../src/vending_ops/settlement.py) ／
> テスト：[`tests/test_settlement.py`](../tests/test_settlement.py)

---

## 1. なぜ1つの式で書けないか

自販機の設置先への支払いは、契約ごとに**計算の土台が違います**。
「売上に何%を掛ける」という1つの形に見えて、実際には3種類ありました。

| 方式 | 土台 | 支払額 | 実務上の意味 |
|---|---|---|---|
| **料率** (`rate`) | **総売上** | `round(総売上 × 契約割合)` | 場所を借りている。売上に連動 |
| **現金渡し** (`cash_handover`) | **現金売上のみ** | `現金 − (訪問回数 × 単価 + 月額固定)` | 現金の回収を委託。回収分から手数料を引いて振り込む |
| **不明** (`unknown`) | — | 計算しない | 契約条件が確認できていない |

元のファイルが支払先ごとに別シートへ分岐していった原因は、ここだと見ています。
**方式の違いをシートの枚数で表現してしまった。** 本来は契約マスタの1列です。

---

## 2. 土台を取り違えると何が起きるか

現金渡しの土台を総売上にすると、**実際には渡していない金額まで精算対象になります。**
キャッシュレス売上は事業者の口座に直接入るので、回収業者は触っていません。

```python
def test_cash_handover_settles_against_cash_sales_not_gross():
    c = Contract("LESSOR-03", "VM-03", Method.CASH_HANDOVER, per_visit=3_000, visits=21)
    line = settle(c, totals(gross=820_000, cash=310_000))
    assert line.base == 310_000        # 総売上 820,000 ではない
    assert line.deductions == 63_000   # 3,000 × 21回
    assert line.amount == 247_000
```

キャッシュレス比率が機械によって10%台から50%台まで開いているので、
この取り違えは**機械によって誤差の大きさが変わります**。一律のチェックでは見つかりません。
だから土台そのものを型で分けています。

---

## 3. 「賃料 = 総売上 × 割合」であって、手数料を引いてからではない

料率契約で最初に立てた仮説は「決済手数料を引いた手取りに対して掛けるのでは」でした。
**これはクライアントに確認して否定されました。** 契約上は総売上に対して掛けます。

- 仮説のまま実装していたら、支払額が数%ずつ小さく出続けていた
- 「数%小さい」は目視では見つかりません。**旧ファイルとの突合で初めて表面化する**規模です

契約の解釈は、コードを書く前に一次情報で確定させる。これは技術判断ではなく、確認を取るかどうかの問題でした。

---

## 4. 「不明」を 0 円で通さない

契約条件が復元できなかった支払先を `0` にすると、**その 0 は正常な計算結果と見分けが付きません。**
請求書には 0 円と印字され、そのまま出てしまいます。

```python
def test_unknown_contract_yields_zero_and_flags_itself_for_review():
    c = Contract("LESSOR-09", "VM-05", Method.UNKNOWN, note="契約条件が不明")
    line = settle(c, totals(gross=650_000))
    assert line.amount == 0
    assert line.needs_review is True
    assert "不明" in line.note
```

`needs_review` が立った行は、

- `SETTLEMENT` の `flag` 列に `REVIEW` と出る
- 請求書シートの備考に「要確認: 契約条件が未確定」と出る
- `CHECKLIST` シートに理由つきで載る
- ブック上では背景色が変わる

の4箇所で目に入ります。**1箇所だと見落とされる**ので、意図的に重ねています。

同じ扱いを、**控除が現金売上を上回った場合**にもしています。これは計算としては
「マイナスの支払額」ですが、実務的には**訪問回数か取込が間違っている**という意味なので、
0 でクリップした上で `REVIEW` にします。黙って負の請求書を出すよりましです。

```python
def test_settlement_never_returns_a_negative_payout():
    c = Contract("LESSOR-05", "VM-06", Method.CASH_HANDOVER, per_visit=10_000, visits=21)
    line = settle(c, totals(gross=100_000, cash=30_000))
    assert line.amount == 0
    assert line.needs_review is True
```

---

## 5. 端数

`Decimal` の `ROUND_HALF_UP` で円未満を丸めます。Python 組み込みの `round()` は銀行丸め
（偶数丸め）なので、`round(0.5)` が `0` になります。金額計算では意図しない挙動です。

```python
def test_rate_contract_rounds_half_up_to_whole_yen():
    line = settle(Contract("LESSOR-02", "VM-02", Method.RATE, rate=0.13), totals(gross=100_005))
    assert line.amount == 13_001     # 13,000.65 → 13,001
```

ブック側は Excel の `ROUND()` で、こちらも半上げです。両者が一致することは
`scripts/build_demo_workbook.py` で毎回確かめています。

---

## 6. キーの持ち方

契約は **支払先 × 号機** で一意です。1つの支払先が複数台を持ち、
1台に複数の支払先がぶら下がる（場所の貸主と、現金回収の委託先が別）ケースがあるためです。

```
key = "LESSOR-05|VM-08"
```

支払先名だけをキーにすると、複数台持つ支払先で静かに合算されます。
ブック側でも `M_contract` の A列に `=B&"|"&C` で同じキーを作り、`INDEX`/`MATCH` の突合先にしています。

---

## 7. 未実装

- **税区分**（課税/非課税、内税/外税、インボイス登録番号）。請求書としては本来必要
- **支払サイト**（締め日・支払日）。現状は月単位の金額しか出していない
- **契約期間**。過去に終了した契約を、その期間だけ有効にする仕組みがない
- **承認**。生成された請求書を誰が確認して出すのか、が仕組みに入っていない
