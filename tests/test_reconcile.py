from vending_ops.reconcile import reconcile


def test_matching_figures_produce_no_findings():
    assert reconcile({"LESSOR-01": 186_000}, {"LESSOR-01": 186_000}) == []


def test_a_difference_is_reported_with_its_signed_size():
    [d] = reconcile({"LESSOR-02": 412_500}, {"LESSOR-02": 438_900})
    assert d.key == "LESSOR-02"
    assert d.computed == 412_500
    assert d.legacy == 438_900
    assert d.diff == -26_400


def test_a_row_missing_from_the_legacy_file_is_a_finding_not_a_crash():
    [d] = reconcile({"LESSOR-03": 0}, {})
    assert d.legacy is None
    assert d.reason == "legacy_missing"


def test_a_row_missing_from_the_recomputation_is_also_a_finding():
    [d] = reconcile({}, {"LESSOR-04": 90_000})
    assert d.computed is None
    assert d.reason == "computed_missing"


def test_rounding_noise_can_be_tolerated_but_real_gaps_cannot():
    findings = reconcile(
        {"LESSOR-05": 74_130, "LESSOR-06": 21_500},
        {"LESSOR-05": 74_020, "LESSOR-06": 23_900},
        tolerance=200,
    )
    assert [f.key for f in findings] == ["LESSOR-06"]


def test_findings_come_back_worst_first():
    findings = reconcile(
        {"A": 100, "B": 100, "C": 100},
        {"A": 110, "B": 1_000, "C": 90},
    )
    assert [f.key for f in findings] == ["B", "A", "C"]


def test_negative_legacy_values_are_flagged_even_when_they_match():
    # 旧ファイルの「現金売上 = 売上 - キャッシュレス」がマイナスになる列が実在した
    [d] = reconcile({"LESSOR-07": -12_400}, {"LESSOR-07": -12_400})
    assert d.reason == "impossible_value"
