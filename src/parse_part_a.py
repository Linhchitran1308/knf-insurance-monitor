"""Parse KNF Part A (data by insurer) into tidy CSV files, one per line of business and period."""
import glob
import math
import os
import re

import pandas as pd


COLUMN_KEYWORDS = {
    "Earned premiums": "earned_prem_net",
    "Gross written premiums": "gwp",
    "Claims incurred": "claims_incurred_net",
    "Gross claims paid": "claims_paid_gross",
}

# line of business -> (premiums sheet, claims sheet), names without the trailing dot
LINE_SHEETS = {
    "non-life": ("Tabl.A.14", "Tabl.A.18"),
    "life": ("Tabl.A.3", "Tabl.A.7"),
}


def find_sheet(sheet_names, wanted):
    """Return the real sheet name, ignoring a trailing dot ('Tabl.A.14.' == 'Tabl.A.14')."""
    for name in sheet_names:
        if name.strip().rstrip(".") == wanted:
            return name
    raise ValueError(f"Sheet {wanted} not found. Available: {sheet_names}")


def extract_insurer_rows(df):
    """Return (companies, total_row) from a raw KNF Part A sheet."""
    names = df[0].astype(str).str.strip()
    start = names[names.str.startswith("Zakłady")].index[0]
    after = names.loc[start + 1:]
    end = after[after.str.startswith(("Razem", "*"))].index[0]
    companies = df.iloc[start + 1 : end]
    total_row = df.iloc[end]
    return companies, total_row


def check_total(companies, total_row, tol=1):
    """Raise if the sum over insurers differs from the 'Razem / Total' row by more than tol."""
    for col in companies.columns[1:]:      # skip column 0 (names)
        s = companies[col].sum()
        t = total_row[col]
        if not math.isclose(s, t, abs_tol=tol):
            raise ValueError(f"Column {col}: sum={s}, total={t}, diff={s - t}")


def check_period(df, period):
    """Raise if the sheet's reporting period ('01.01.2026 - 30.06.2026') does not match the folder name."""
    year, quarter = (int(x) for x in period.split("Q"))
    text = " ".join(df.iloc[:4, 0].astype(str))
    found = re.search(r"01\.01\.(\d{4})\s*-\s*\d{2}\.(\d{2})\.(\d{4})", text)
    if not found:
        raise ValueError(f"No reporting period found in sheet header: {text!r}")
    start_year, end_month, end_year = (int(g) for g in found.groups())
    if (start_year, end_year, end_month) != (year, year, quarter * 3):
        raise ValueError(f"Folder says {period}, sheet says {found.group(0)}")


def name_columns(df, companies):
    """Rename columns using the header row and convert the numeric ones to float."""
    # Layout: header row, then the "Zakłady ubezpieczeń" row, then the first insurer
    header_row = companies.index[0] - 2
    new_names = {0: "insurer_raw"}
    for col in companies.columns[1:]:
        title = str(df.loc[header_row, col])
        matches = [name for key, name in COLUMN_KEYWORDS.items() if key in title]
        if len(matches) != 1:
            raise ValueError(f"Column {col}: expected 1 keyword match, got {matches}. Header: {title!r}")
        new_names[col] = matches[0]

    companies = companies.rename(columns=new_names)
    companies["insurer_raw"] = companies["insurer_raw"].astype(str).str.strip()
    numeric_cols = [col for col in companies.columns if col != "insurer_raw"]
    # Excel columns mix text headers and numbers, so pandas reads them as 'object'
    companies[numeric_cols] = companies[numeric_cols].apply(pd.to_numeric)
    return companies


def read_part_a_sheet(xls, wanted, period=None):
    """Find, extract, check and name one Part A sheet."""
    sheet = find_sheet(xls.sheet_names, wanted)
    df = pd.read_excel(xls, sheet_name=sheet, header=None)
    if period is not None:
        check_period(df, period)
    companies, total_row = extract_insurer_rows(df)
    check_total(companies, total_row)
    return name_columns(df, companies)


def build_line_table(xls, line, period=None):
    """Merge premiums and claims for one line of business and add the net loss ratio."""
    prem_sheet, claims_sheet = LINE_SHEETS[line]
    premiums = read_part_a_sheet(xls, prem_sheet, period)
    claims = read_part_a_sheet(xls, claims_sheet, period)

    merged = pd.merge(premiums, claims, on="insurer_raw", how="outer",
                      validate="one_to_one", indicator=True)

    unmatched = merged[merged["_merge"] != "both"]
    if len(unmatched) > 0:
        raise ValueError(f"Insurers not in both {prem_sheet} and {claims_sheet}:\n"
                         f"{unmatched[['insurer_raw', '_merge']]}")

    merged = merged.drop(columns="_merge")
    merged["loss_ratio_net"] = merged["claims_incurred_net"] / merged["earned_prem_net"]
    return merged


def add_period_columns(table, period, line):
    """Add period, year, quarter and line columns; period looks like '2026Q2'."""
    year, quarter = period.split("Q")
    table = table.copy()
    table["period"] = period
    table["year"] = int(year)
    table["quarter"] = int(quarter)
    table["line"] = line
    first = ["period", "year", "quarter", "line"]
    return table[first + [c for c in table.columns if c not in first]]


def add_standard_names(table, mapping_path="data/insurer_mapping.csv"):
    """Add the standard 'insurer' name next to 'insurer_raw'; raise if a raw name is unmapped."""
    mapping = pd.read_csv(mapping_path)
    if mapping["insurer_raw"].duplicated().any():
        raise ValueError("Duplicate insurer_raw values in the mapping file")

    merged = table.merge(mapping, on="insurer_raw", how="left", validate="many_to_one")

    missing = merged.loc[merged["insurer"].isna(), "insurer_raw"]
    if len(missing) > 0:
        raise ValueError(f"Raw insurer names missing from mapping: {missing.tolist()}")

    cols = list(table.columns)
    i = cols.index("insurer_raw") + 1
    return merged[cols[:i] + ["insurer"] + cols[i:]]


def parse_period(folder):
    """Parse all lines of business for one period folder and write one CSV per line."""
    period = os.path.basename(folder.rstrip("/"))        # e.g. "2026Q2"
    path = glob.glob(f"{folder}/A_informacje_*.xlsx")[0]
    xls = pd.ExcelFile(path)

    for line in LINE_SHEETS:
        table = build_line_table(xls, line, period)
        table = add_period_columns(table, period, line)
        table = add_standard_names(table)

        out = f"data/processed/{line.replace('-', '')}_{period}.csv"
        table.to_csv(out, index=False)

        market_lr = table["claims_incurred_net"].sum() / table["earned_prem_net"].sum()
        print(f"{period} {line:8s}: {len(table)} insurers, market net LR {market_lr:.4f} -> {out}")


if __name__ == "__main__":
    for folder in sorted(glob.glob("data/raw/*Q*")):
        parse_period(folder)
