"""Unit tests for the Part A parsing and data quality checks, on small synthetic sheets."""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from parse_part_a import (add_standard_names, check_period, check_total,  # noqa: E402
                          extract_insurer_rows, find_sheet, name_columns)


def raw_sheet(rows, footer=("Razem / Total", 30.0, 300.0)):
    """A sheet laid out like KNF Part A: title, period, header, 'Zakłady' row, insurers, total."""
    data = [
        ["Tablica A.14. Składki", None, None],
        ["Table A.14. Premiums", None, None],
        ["za okres / for: 01.01.2026 - 30.06.2026", None, None],
        ["Wyszczególnienie / Specification",
         "Składka zarobiona (w tys. zł) /\nEarned premiums - net of reinsurance (in thous. ZL)",
         "Składka przypisana brutto (w tys. zł) /\nGross written premiums (in thous. ZL)"],
        ["Zakłady ubezpieczeń / Insurance companies", None, None],
        *rows,
        list(footer),
        ["* footnote", None, None],
    ]
    return pd.DataFrame(data)


INSURERS = [["INSURER A ", 10.0, 100.0], ["INSURER B", 20.0, 200.0]]


def test_find_sheet_ignores_trailing_dot():
    assert find_sheet(["Tabl.A.14.", "Tabl.A.18"], "Tabl.A.14") == "Tabl.A.14."
    assert find_sheet(["Tabl.A.14.", "Tabl.A.18"], "Tabl.A.18") == "Tabl.A.18"
    with pytest.raises(ValueError):
        find_sheet(["Tabl.A.14."], "Tabl.A.99")


def test_extract_insurer_rows_stops_at_total():
    companies, total = extract_insurer_rows(raw_sheet(INSURERS))
    assert len(companies) == 2
    assert total[0] == "Razem / Total"


def test_check_total_passes_and_fails():
    companies, total = extract_insurer_rows(raw_sheet(INSURERS))
    check_total(companies, total)                       # sums match
    with pytest.raises(ValueError):
        check_total(companies.iloc[:-1], total)         # one insurer missing


def test_check_period_detects_wrong_folder():
    df = raw_sheet(INSURERS)
    check_period(df, "2026Q2")
    with pytest.raises(ValueError):
        check_period(df, "2025Q2")
    with pytest.raises(ValueError):
        check_period(df, "2026Q4")


def test_name_columns_uses_header_keywords_and_strips_names():
    df = raw_sheet(INSURERS)
    companies, _ = extract_insurer_rows(df)
    named = name_columns(df, companies)
    assert list(named.columns) == ["insurer_raw", "earned_prem_net", "gwp"]
    assert named["insurer_raw"].tolist() == ["INSURER A", "INSURER B"]
    assert named["gwp"].dtype == float


def test_name_columns_rejects_unknown_header():
    df = raw_sheet(INSURERS)
    df.loc[3, 2] = "Some new column"
    companies, _ = extract_insurer_rows(df)
    with pytest.raises(ValueError):
        name_columns(df, companies)


def test_add_standard_names_flags_unmapped(tmp_path):
    mapping = tmp_path / "mapping.csv"
    mapping.write_text("insurer_raw,insurer\nINSURER A,A\n", encoding="utf-8")
    table = pd.DataFrame({"insurer_raw": ["INSURER A"], "gwp": [1.0]})
    assert add_standard_names(table, mapping)["insurer"].tolist() == ["A"]

    table = pd.DataFrame({"insurer_raw": ["INSURER A", "NEW INSURER"], "gwp": [1.0, 2.0]})
    with pytest.raises(ValueError, match="NEW INSURER"):
        add_standard_names(table, mapping)
