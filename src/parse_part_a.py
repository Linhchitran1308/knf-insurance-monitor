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


# KNF publishes the files under Polish or English names, e.g. "A_informacje_IIQ2026_99684.xlsx"
# or "Part_A_Information_on_insurance_companies_2Q2024_update_17122024.xlsx"
FILE_PATTERNS = {
    "A": ["A_informacje*.xlsx", "Part_A*.xlsx"],
    "D": ["D_sprawozdanie*.xlsx", "Part_D*.xlsx"],
}


def find_part_file(folder, part):
    """Return the single Part A or Part D file in a period folder."""
    files = sorted({f for p in FILE_PATTERNS[part] for f in glob.glob(os.path.join(folder, p))})
    if len(files) != 1:
        raise FileNotFoundError(f"Expected one Part {part} file in {folder}, found {files}")
    return files[0]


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


PERIOD_RE = re.compile(r"01\.01\.(\d{4})\s*-\s*\d{2}\.(\d{2})\.(\d{4})")


def period_matches(text, period):
    """True/False if text holds a YTD date range ('01.01.2026 - 30.06.2026') for period; None if no range."""
    found = PERIOD_RE.search(text)
    if not found:
        return None
    year, quarter = (int(x) for x in period.split("Q"))
    start_year, end_month, end_year = (int(g) for g in found.groups())
    return (start_year, end_year, end_month) == (year, year, quarter * 3)


def check_period(df, period):
    """Raise if the period printed above the table (2025+ layout) does not match the folder name."""
    text = " ".join(df.iloc[:4, 0].astype(str))
    ok = period_matches(text, period)
    if ok is None:
        raise ValueError(f"No reporting period found in sheet header: {text!r}")
    if not ok:
        raise ValueError(f"Folder says {period}, sheet says {PERIOD_RE.search(text).group(0)}")


def select_columns(df, period=None):
    """Map the column holding each metric for `period` to its output name.

    Two KNF layouts exist:
      2025+   one column per metric; the period is printed above the table.
      to 2024 per metric: previous year | current year | change %, with a date range
              above each value column. The column whose dates match `period` is used.
    """
    labels = df[0].astype(str).str.strip()
    header_row = labels[labels.str.startswith("Wyszczególnienie")].index[0]
    start = labels[labels.str.startswith("Zakłady")].index[0]
    title_cols = [c for c in df.columns[1:] if pd.notna(df.loc[header_row, c])]

    chosen = {}
    for i, col in enumerate(title_cols):
        title = str(df.loc[header_row, col])
        matches = [name for key, name in COLUMN_KEYWORDS.items() if key in title]
        if len(matches) != 1:
            raise ValueError(f"Column {col}: expected 1 keyword match, got {matches}. Header: {title!r}")

        span_end = title_cols[i + 1] if i + 1 < len(title_cols) else df.columns[-1] + 1
        dated = {}
        for c in range(col, span_end):
            hits = [period_matches(str(df.loc[r, c]), period or "0Q0")
                    for r in range(header_row + 1, start)]
            hits = [h for h in hits if h is not None]
            if hits:
                dated[c] = any(hits)

        if dated:                                   # old layout: pick the matching period
            if period is None:
                raise ValueError("This sheet holds several periods; pass the period to choose one")
            picked = [c for c, ok in dated.items() if ok]
            if len(picked) != 1:
                raise ValueError(f"{title!r}: no single column for {period}")
            chosen[picked[0]] = matches[0]
        else:                                       # new layout: one column per metric
            if period is not None:
                check_period(df, period)
            chosen[col] = matches[0]
    return chosen


def read_part_a_sheet(xls, wanted, period=None):
    """Find, extract, check and name one Part A sheet."""
    sheet = find_sheet(xls.sheet_names, wanted)
    df = pd.read_excel(xls, sheet_name=sheet, header=None)
    columns = select_columns(df, period)

    companies, total_row = extract_insurer_rows(df)
    keep = [0] + list(columns)
    companies, total_row = companies[keep].copy(), total_row[keep]
    value_cols = list(columns)

    # "-" = no figures for this period (e.g. an insurer absorbed in a merger): drop such rows
    companies[value_cols] = companies[value_cols].replace("-", pd.NA)
    companies = companies.dropna(subset=value_cols, how="all")
    # Excel columns mix text headers and numbers, so pandas reads them as 'object'
    companies[value_cols] = companies[value_cols].apply(pd.to_numeric)
    check_total(companies, total_row)

    companies = companies.rename(columns={0: "insurer_raw", **columns})
    # Trailing asterisks are footnote marks and differ between sheets ("PZU SA*" vs "PZU SA***")
    companies["insurer_raw"] = (companies["insurer_raw"].astype(str).str.strip()
                                .str.replace(r"\s*\*+$", "", regex=True))
    return companies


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
    path = find_part_file(folder, "A")
    xls = pd.ExcelFile(path)

    for line in LINE_SHEETS:
        table = build_line_table(xls, line, period)
        table = add_period_columns(table, period, line)
        table = add_standard_names(table)

        out = f"data/processed/{line.replace('-', '')}_{period}.csv"
        table.to_csv(out, index=False)

        market_lr = table["claims_incurred_net"].sum() / table["earned_prem_net"].sum()
        print(f"{period} {line:8s}: {len(table)} insurers, market net LR {market_lr:.4f} -> {out}")


def cross_check_prior_year(folder, tol=1):
    """Compare the prior-year column printed in a period's file with that year's own parsed figures.

    Only older KNF files (to 2024) repeat the prior year. Differences are reported, not raised,
    because KNF can restate figures in a later bulletin. Returns a list of messages.
    """
    period = os.path.basename(folder.rstrip("/"))
    year, quarter = period.split("Q")
    prev = f"{int(year) - 1}Q{quarter}"
    xls = pd.ExcelFile(find_part_file(folder, "A"))
    messages = []
    for line, sheets in LINE_SHEETS.items():
        own_path = f"data/processed/{line.replace('-', '')}_{prev}.csv"
        if not os.path.exists(own_path):
            continue
        own = pd.read_csv(own_path).set_index("insurer_raw")
        for sheet in sheets:
            try:
                repeated = read_part_a_sheet(xls, sheet, prev).set_index("insurer_raw")
            except ValueError:
                continue                            # this file does not repeat the prior year
            joined = repeated.join(own[repeated.columns], rsuffix="_own", how="outer")
            sheet_ok = True
            for col in repeated.columns:
                diff = (joined[col] - joined[f"{col}_own"]).abs()
                bad = joined.index[(diff > tol) | diff.isna()].tolist()
                if bad:
                    sheet_ok = False
                    messages.append(f"{period} {sheet} {col}: {prev} differs from its own file for {bad}")
            if sheet_ok:
                messages.append(f"{period} {sheet}: repeated {prev} figures match")
    return messages


if __name__ == "__main__":
    for folder in sorted(glob.glob("data/raw/*Q*")):
        parse_period(folder)
