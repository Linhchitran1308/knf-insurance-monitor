"""Unit tests for the Part A parsing and data quality checks, on small synthetic sheets."""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from parse_part_a import (add_standard_names, check_period, check_total,  # noqa: E402
                          extract_insurer_rows, find_sheet, read_part_a_sheet, select_columns)

EARNED = "Składka zarobiona (w tys. zł) /\nEarned premiums - net of reinsurance (in thous. ZL)"
GWP = "Składka przypisana brutto (w tys. zł) /\nGross written premiums (in thous. ZL)"


def new_layout(rows, total=("Razem / Total", 30.0, 300.0)):
    """2025+ layout: period above the table, one column per metric."""
    return pd.DataFrame([
        ["Tablica A.14. Składki", None, None],
        ["Table A.14. Premiums", None, None],
        ["za okres / for: 01.01.2026 - 30.06.2026", None, None],
        ["Wyszczególnienie / Specification", EARNED, GWP],
        ["Zakłady ubezpieczeń / Insurance companies", None, None],
        *rows,
        list(total),
        ["* footnote", None, None],
    ])


def old_layout(rows, total):
    """Layout up to 2024: per metric previous year | current year | change %."""
    return pd.DataFrame([
        ["Tablica A.14. Składki", None, None, None, None, None, None],
        ["Table A.14. Premiums", None, None, None, None, None, None],
        [None] * 7,
        ["Wyszczególnienie / Specification", EARNED, None, None, GWP, None, None],
        [None, "Za okres / For:", None, "Zmiana (w %)", "Za okres / For:", None, "Zmiana (w %)"],
        [None, "01.01.2023 - 30.06.2023", "01.01.2024 - 30.06.2024", None,
         "01.01.2023 - 30.06.2023", "01.01.2024 - 30.06.2024", None],
        ["Zakłady ubezpieczeń / Insurance companies"] + [None] * 6,
        *rows,
        list(total),
        ["* 01.07.2022 - merger footnote"] + [None] * 6,
    ])


class FakeExcel:
    """Stands in for pd.ExcelFile so read_part_a_sheet can be tested without a file."""
    def __init__(self, sheets):
        self.sheets = sheets
        self.sheet_names = list(sheets)


@pytest.fixture
def patch_read_excel(monkeypatch):
    monkeypatch.setattr(pd, "read_excel", lambda xls, sheet_name, header: xls.sheets[sheet_name])


NEW_ROWS = [["INSURER A ", 10.0, 100.0], ["INSURER B", 20.0, 200.0]]
OLD_ROWS = [
    ["INSURER A*", 5.0, 10.0, 100.0, 50.0, 100.0, 100.0],
    ["ABSORBED CO (zamknięty)*", 7.0, "-", "-", 70.0, "-", "-"],   # merged away: no current figures
    ["INSURER B", 8.0, 20.0, 150.0, 80.0, 200.0, 150.0],
]
OLD_TOTAL = ["Razem / Total", 20.0, 30.0, 50.0, 200.0, 300.0, 50.0]


def test_find_sheet_ignores_trailing_dot():
    assert find_sheet(["Tabl.A.14.", "Tabl.A.18"], "Tabl.A.14") == "Tabl.A.14."
    assert find_sheet(["Tabl.A.14.", "Tabl.A.18"], "Tabl.A.18") == "Tabl.A.18"
    with pytest.raises(ValueError):
        find_sheet(["Tabl.A.14."], "Tabl.A.99")


def test_extract_insurer_rows_stops_at_total():
    companies, total = extract_insurer_rows(new_layout(NEW_ROWS))
    assert len(companies) == 2
    assert total[0] == "Razem / Total"


def test_check_total_passes_and_fails():
    companies, total = extract_insurer_rows(new_layout(NEW_ROWS))
    companies[[1, 2]] = companies[[1, 2]].astype(float)
    check_total(companies, total)                       # sums match
    with pytest.raises(ValueError):
        check_total(companies.iloc[:-1], total)         # one insurer missing


def test_check_period_detects_wrong_folder():
    df = new_layout(NEW_ROWS)
    check_period(df, "2026Q2")
    with pytest.raises(ValueError):
        check_period(df, "2025Q2")
    with pytest.raises(ValueError):
        check_period(df, "2026Q4")


def test_select_columns_new_layout():
    assert select_columns(new_layout(NEW_ROWS), "2026Q2") == {1: "earned_prem_net", 2: "gwp"}


def test_select_columns_old_layout_picks_current_year_by_date():
    df = old_layout(OLD_ROWS, OLD_TOTAL)
    assert select_columns(df, "2024Q2") == {2: "earned_prem_net", 5: "gwp"}
    assert select_columns(df, "2023Q2") == {1: "earned_prem_net", 4: "gwp"}
    with pytest.raises(ValueError):
        select_columns(df, "2022Q2")                     # period not in the sheet


def test_select_columns_rejects_unknown_header():
    df = new_layout(NEW_ROWS)
    df.loc[3, 2] = "Some new column"
    with pytest.raises(ValueError):
        select_columns(df, "2026Q2")


def test_read_old_layout_drops_absorbed_rows_and_footnote_marks(patch_read_excel):
    xls = FakeExcel({"Tabl.A.14.": old_layout(OLD_ROWS, OLD_TOTAL)})
    table = read_part_a_sheet(xls, "Tabl.A.14", "2024Q2")
    assert table["insurer_raw"].tolist() == ["INSURER A", "INSURER B"]
    assert table["earned_prem_net"].tolist() == [10.0, 20.0]
    assert table["gwp"].tolist() == [100.0, 200.0]


def test_add_standard_names_flags_unmapped(tmp_path):
    mapping = tmp_path / "mapping.csv"
    mapping.write_text("insurer_raw,insurer\nINSURER A,A\n", encoding="utf-8")
    table = pd.DataFrame({"insurer_raw": ["INSURER A"], "gwp": [1.0]})
    assert add_standard_names(table, mapping)["insurer"].tolist() == ["A"]

    table = pd.DataFrame({"insurer_raw": ["INSURER A", "NEW INSURER"], "gwp": [1.0, 2.0]})
    with pytest.raises(ValueError, match="NEW INSURER"):
        add_standard_names(table, mapping)
