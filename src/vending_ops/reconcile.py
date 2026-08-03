"""再計算結果と、旧ファイルの数字との突合。

置き換えの正しさは「新しいほうが綺麗だから」では示せない。
旧ファイルの支払額を1件ずつ再現し、合わないものを全部並べて、
差の1件ずつに理由をつけるところまでやって初めて移行できる。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Discrepancy:
    key: str
    computed: int | None
    legacy: int | None
    diff: int | None
    reason: str

    @property
    def magnitude(self) -> int:
        return abs(self.diff) if self.diff is not None else 1 << 62


def reconcile(
    computed: dict[str, int],
    legacy: dict[str, int],
    tolerance: int = 0,
) -> list[Discrepancy]:
    """差分を、重い順に返す。

    tolerance は端数処理の揺れを飲むためだけのもの。
    「合わないから広げる」使い方をすると、突合そのものが意味を失う。
    """
    findings: list[Discrepancy] = []

    for key in sorted(set(computed) | set(legacy)):
        c = computed.get(key)
        l = legacy.get(key)

        if c is None:
            findings.append(Discrepancy(key, None, l, None, "computed_missing"))
            continue
        if l is None:
            findings.append(Discrepancy(key, c, None, None, "legacy_missing"))
            continue
        if c < 0 or l < 0:
            findings.append(Discrepancy(key, c, l, c - l, "impossible_value"))
            continue

        diff = c - l
        if abs(diff) > tolerance:
            findings.append(Discrepancy(key, c, l, diff, "amount_mismatch"))

    findings.sort(key=lambda d: d.magnitude, reverse=True)
    return findings
