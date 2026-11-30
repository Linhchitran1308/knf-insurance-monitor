import glob
import math
import pandas as pd

path = glob.glob("data/raw/2026Q2/A_informacje_*.xlsx")[0]
df = pd.read_excel(path, sheet_name="Tabl.A.18", header=None)

names = df[0].astype(str).str.strip()
start = names[names.str.startswith("Zakłady")].index[0]
after = names.loc[start + 1:]
end = after[after.str.startswith(("Razem", "*"))].index[0]

companies = df.iloc[start + 1 : end]
total_row = df.iloc[end]
print("rows:", start, end, "insurers:", len(companies))

for col in df.columns[1:]:
    s = companies[col].sum()
    t = total_row[col]
    print(col, s - t, math.isclose(s, t, abs_tol=1))