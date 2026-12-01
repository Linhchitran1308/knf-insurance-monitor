"""Parse KNF Part D (statistics by class of non-life insurance) into one tidy CSV per period.

Tabl.D.2a: number of policies, insured risks and claims (direct business).
Tabl.D.2c: gross written premium and gross claims paid (activity in Poland).
"""
import glob
import math
import os
import re

import pandas as pd

from parse_part_a import find_sheet

# Non-life classes from Annex to the Polish Insurance Activity Act (section II)
CLASS_NAMES = {
    1: "Accident",
    2: "Sickness",
    3: "Motor own damage (casco)",
    4: "Railway rolling stock",
    5: "Aircraft",
    6: "Ships",
    7: "Goods in transit",
    8: "Fire and natural forces",
    9: "Other damage to property",
    10: "Motor third-party liability (MTPL)",
    11: "Aircraft liability",
    12: "Ships liability",
    13: "General liability",
    14: "Credit",
    15: "Suretyship",
    16: "Miscellaneous financial loss",
    17: "Legal expenses",
    18: "Assistance",
}

# column position -> (output name, keyword that must appear in the header above it)
D2A_COLUMNS = {
    1: ("policies_written", "Written in the reporting period"),
    2: ("policies_in_force", "In force as of the end"),
    3: ("risks_written", "In the reporting period"),
    4: ("risks_in_force", "In force as of the end"),
    5: ("claims_settled", "Number of claims settled"),
}
D2C_COLUMNS = {
    1: ("gwp_class", "Gross written premium"),
    5: ("claims_paid_class", "Gross claims paid"),
}


def check_period_d(df, period):
    """Raise if the Part D header ('01.01. - 30.06.2026') does not match the folder name."""
    year, quarter = (int(x) for x in period.split("Q"))
    text = " ".join(df.iloc[:5, 0].astype(str))
    found = re.search(r"01\.01\.\s*-\s*\d{2}\.(\d{2})\.(\d{4})", text)
    if not found:
        raise ValueError(f"No reporting period found in sheet header: {text!r}")
    end_month, end_year = (int(g) for g in found.groups())
    if (end_year, end_month) != (year, quarter * 3):
        raise ValueError(f"Folder says {period}, sheet says {found.group(0)}")


def header_text(df, col, header_rows):
    """All header cells above the data for one column, joined (handles merged two-level headers)."""
    cells = df.iloc[header_rows, col].astype(str).tolist()
    # a merged cell is stored only in its first column, so also look one column to the left
    if col > 1:
        cells += df.iloc[header_rows, col - 1].astype(str).tolist()
    return " ".join(cells)


def read_class_table(xls, wanted, columns, period):
    """Return one row per class (1-18) with the requested columns, plus the raw sheet."""
    df = pd.read_excel(xls, sheet_name=find_sheet(xls.sheet_names, wanted), header=None)
    check_period_d(df, period)

    labels = df[0].astype(str).str.strip()
    class_rows = labels.str.match(r"Grupa \d+ / Class \d+")
    first_class = class_rows.idxmax()
    header_rows = list(range(4, first_class - 1))   # rows between the period line and the Total row

    for col, (name, keyword) in columns.items():
        if keyword not in header_text(df, col, header_rows):
            raise ValueError(f"{wanted} column {col}: expected header containing {keyword!r}")

    table = df.loc[class_rows, list(columns)].apply(pd.to_numeric)
    table.columns = [name for name, _ in columns.values()]
    table.insert(0, "class_no", labels[class_rows].str.extract(r"Grupa (\d+)")[0].astype(int).values)

    if sorted(table["class_no"]) != list(range(1, 19)):
        raise ValueError(f"{wanted}: expected classes 1-18, got {sorted(table['class_no'])}")
    return table.reset_index(drop=True), df


def check_d2c_total(table, df, tol=1):
    """Classes 1-18 plus active reinsurance must add up to the 'Ogółem / Total' row."""
    labels = df[0].astype(str).str.strip()
    total = df[labels.str.startswith("Ogółem")].iloc[0]
    reins = df[labels.str.startswith("Reasekuracja")].iloc[0]
    for col, (name, _) in D2C_COLUMNS.items():
        s = table[name].sum() + float(reins[col])
        if not math.isclose(s, float(total[col]), abs_tol=tol):
            raise ValueError(f"D.2c {name}: classes + reinsurance = {s}, total = {total[col]}")


def build_class_table(xls, period):
    """Merge D.2a counts with D.2c amounts and add frequency / severity / paid loss ratio."""
    counts, _ = read_class_table(xls, "Tabl.D.2a", D2A_COLUMNS, period)
    amounts, raw_d2c = read_class_table(xls, "Tabl.D.2c", D2C_COLUMNS, period)
    check_d2c_total(amounts, raw_d2c)

    table = counts.merge(amounts, on="class_no", validate="one_to_one")
    table.insert(1, "class_name", table["class_no"].map(CLASS_NAMES))

    # Approximations (see README): H1 claim counts over end-of-period exposure,
    # and claims paid (activity in Poland) over claims settled (direct business).
    table["claim_frequency"] = table["claims_settled"] / table["risks_in_force"]
    table["avg_claim_paid_pln"] = table["claims_paid_class"] * 1000 / table["claims_settled"]
    table["paid_loss_ratio_gross"] = table["claims_paid_class"] / table["gwp_class"]

    year, quarter = period.split("Q")
    table.insert(0, "quarter", int(quarter))
    table.insert(0, "year", int(year))
    table.insert(0, "period", period)
    return table


if __name__ == "__main__":
    for folder in sorted(glob.glob("data/raw/*Q*")):
        period = os.path.basename(folder)
        path = glob.glob(f"{folder}/D_sprawozdanie*.xlsx")[0]
        table = build_class_table(pd.ExcelFile(path), period)

        out = f"data/processed/classes/classes_{period}.csv"
        os.makedirs(os.path.dirname(out), exist_ok=True)
        table.to_csv(out, index=False)
        print(f"{period}: {len(table)} classes, GWP {table['gwp_class'].sum():,.0f} -> {out}")
