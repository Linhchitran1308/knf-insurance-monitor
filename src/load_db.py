import glob
import pandas as pd
from sqlalchemy import create_engine, text

DB_URL = "postgresql+psycopg2://postgres@localhost:5432/knf"

def read_processed():
    """ Concatenate all processed CSV files into a single DataFrame. """
    files = sorted(glob.glob("data/processed/*_*Q*.csv"))
    if not files:
        raise FileNotFoundError("No processed CSV files found. Run src/parse_part_a.py first.")
    return pd.concat((pd.read_csv(f) for f in files), ignore_index=True)

def load(df, engine):
    """ Replace the contents of insurer_results with df (in one transaction). """
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE insurer_results"))
        df.to_sql("insurer_results", conn, if_exists="append", index=False)


if __name__ == "__main__":
    engine = create_engine(DB_URL)
    df = read_processed()
    load(df, engine)

    with engine.connect() as conn:
        n = conn.execute(text("SELECT COUNT(*) FROM insurer_results")).scalar()
    print(f"Loaded {len(df)} rows from CSV; table now has {n} rows")
