"""Run the whole pipeline end to end: KNF Excel -> CSV -> PostgreSQL -> views -> charts.

Adding a new quarter:
  1. put the two KNF files in data/raw/<YYYY>Q<q>/ (keep the original names)
  2. add any new insurer names to data/insurer_mapping.csv (the run stops and lists them)
  3. python3 src/run_pipeline.py
"""
import glob
import os
import sys

import pandas as pd
from sqlalchemy import create_engine

sys.path.insert(0, os.path.dirname(__file__))

import load_db
import make_charts
import parse_part_a
import parse_part_d


def run_sql_file(engine, path):
    """Execute a .sql file containing several statements."""
    with open(path, encoding="utf-8") as f, engine.begin() as conn:
        conn.exec_driver_sql(f.read())


def main():
    folders = sorted(glob.glob("data/raw/*Q*"))
    print(f"1/5 Parsing {len(folders)} periods: {', '.join(os.path.basename(f) for f in folders)}")
    os.makedirs("data/processed/classes", exist_ok=True)
    for folder in folders:
        parse_part_a.parse_period(folder)
        period = os.path.basename(folder)
        d_path = glob.glob(f"{folder}/D_sprawozdanie*.xlsx")[0]
        classes = parse_part_d.build_class_table(pd.ExcelFile(d_path), period)
        classes.to_csv(f"data/processed/classes/classes_{period}.csv", index=False)

    engine = create_engine(load_db.DB_URL)
    print("2/5 Creating tables (sql/schema.sql)")
    run_sql_file(engine, "sql/schema.sql")

    print("3/5 Loading CSV files into PostgreSQL")
    frames = {t: load_db.read_processed(p) for t, p in load_db.TABLE_SOURCES.items()}
    with engine.begin() as conn:
        for table, df in frames.items():
            load_db.load(df, table, conn)
            print(f"    {table}: {len(df)} rows")

    print("4/5 Creating views (sql/views.sql)")
    run_sql_file(engine, "sql/views.sql")

    print("5/5 Drawing charts")
    os.makedirs(make_charts.OUT_DIR, exist_ok=True)
    period = make_charts.latest_period(engine)
    make_charts.chart_market_share(engine, period)
    make_charts.chart_actual_vs_expected(engine, period)
    make_charts.chart_growth(engine)
    make_charts.chart_class_loss_ratio(engine)
    print(f"Done. Latest period: {period}. Charts in {make_charts.OUT_DIR}/")


if __name__ == "__main__":
    main()
