"""Load the processed CSV files into PostgreSQL (database 'knf')."""
import glob
import pandas as pd
from sqlalchemy import create_engine, text

# Password is read from ~/.pgpass, never written in code
DB_URL = "postgresql+psycopg2://postgres@localhost:5432/knf"

# table name -> glob pattern of the CSV files that feed it
TABLE_SOURCES = {
    "insurer_results": "data/processed/*_*Q*.csv",
    "class_results": "data/processed/classes/classes_*Q*.csv",
}


def read_processed(pattern):
    """Concatenate all CSV files matching pattern into one DataFrame."""
    files = sorted(glob.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No files match {pattern}. Run the parsers first.")
    return pd.concat((pd.read_csv(f) for f in files), ignore_index=True)


def load(df, table, conn):
    """Replace the contents of table with df."""
    conn.execute(text(f"TRUNCATE {table}"))
    df.to_sql(table, conn, if_exists="append", index=False)


if __name__ == "__main__":
    engine = create_engine(DB_URL)
    frames = {table: read_processed(pattern) for table, pattern in TABLE_SOURCES.items()}

    with engine.begin() as conn:          # one transaction: all tables load, or none
        for table, df in frames.items():
            load(df, table, conn)

    with engine.connect() as conn:
        for table, df in frames.items():
            n = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            print(f"{table}: loaded {len(df)} rows from CSV; table now has {n} rows")
