import glob
import math
import pandas as pd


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

if __name__ == "__main__":
    path = glob.glob("data/raw/2026Q2/A_informacje_*.xlsx")[0]
    xls = pd.ExcelFile(path)

    for wanted in ["Tabl.A.14", "Tabl.A.18"]:   # note: no trailing dot
        sheet = find_sheet(xls.sheet_names, wanted)
        df = pd.read_excel(xls, sheet_name=sheet, header=None)
        companies, total_row = extract_insurer_rows(df)
        check_total(companies, total_row)
        print(sheet, len(companies))