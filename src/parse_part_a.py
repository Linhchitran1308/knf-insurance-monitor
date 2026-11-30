import glob
import math
import pandas as pd


COLUMN_KEYWORDS = {
    "Earned premiums": "earned_prem_net",
    "Gross written premiums": "gwp",
    "Claims incurred": "claims_incurred_net",
    "Gross claims paid": "claims_paid_gross",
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


def name_columns(df, companies):
    """Rename numeric columns using the header row; column 0 becomes 'insurer_raw'."""
    # Layout: header row, then the "Zakłady ubezpieczeń" row, then the first insurer
    header_row = companies.index[0] - 2
    new_names = {0: "insurer_raw"}
    for col in companies.columns[1:]:
        title = str(df.loc[header_row, col])
        matches = [name for key, name in COLUMN_KEYWORDS.items() if key in title]
        if len(matches) != 1:
            raise ValueError(f"Column {col}: expected 1 keyword match, got {matches}. Header: {title!r}")
        new_names[col] = matches[0]
    return companies.rename(columns=new_names)


if __name__ == "__main__":
    path = glob.glob("data/raw/2026Q2/A_informacje_*.xlsx")[0]
    xls = pd.ExcelFile(path)

    for wanted in ["Tabl.A.14", "Tabl.A.18"]:   # note: no trailing dot
        sheet = find_sheet(xls.sheet_names, wanted)
        df = pd.read_excel(xls, sheet_name=sheet, header=None)
        companies, total_row = extract_insurer_rows(df)
        check_total(companies, total_row)
        companies = name_columns(df, companies)
        print(sheet, list(companies.columns))