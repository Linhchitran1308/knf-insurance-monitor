# Polish Insurance Market Monitor (KNF data)

A reproducible pipeline and analysis of the Polish insurance market built on **real, public data**
from the quarterly bulletins of the Polish Financial Supervision Authority (KNF, *Biuletyn kwartalny.
Rynek ubezpieczeń*). It parses KNF's Excel files, reconciles them, loads them into PostgreSQL and
analyses premiums, market share, loss ratios and claim statistics, with an **actual vs expected**
(A/E) view that flags insurers whose claims experience deviates from the market.

**Stack:** Python (pandas, openpyxl, SQLAlchemy, matplotlib), PostgreSQL 17, SQL (window functions,
CTEs, views), pytest.

**Coverage:** H1 2025 and H1 2026 (cumulative 01.01–30.06), 27 non-life and 20 life insurers,
18 non-life classes of business.

---

## Key findings (H1 2026 vs H1 2025)

All amounts are gross written premium (GWP) or claims in PLN, from KNF Part A unless stated.
KNF figures are cumulative year-to-date, so only H1 is compared with H1.

| | Non-life | Life |
|---|---|---|
| GWP H1 2026 | PLN 33.70 bn | PLN 13.61 bn |
| GWP growth vs H1 2025 | +4.3% | +12.5% |
| Net loss ratio H1 2026 (H1 2025) | 62.8% (62.3%) | 68.6% (73.7%)* |
| Top-5 share of GWP | 77.5% | 76.1% |
| HHI (0–10,000) | 1,525 | 2,022 (2,380 in H1 2025) |

\* For life insurance "claims" include maturities and surrenders on savings products, so the
loss ratio is a much weaker profitability signal than in non-life. See *Limitations*.

1. **A concentrated market led by PZU.** PZU writes 26.6% of non-life GWP; together with Warta
   (20.0%) and Ergo Hestia (15.9%) the top three hold 62.5%. In life, PZU Życie alone holds 40.2%.
   Life concentration fell (HHI 2,380 → 2,022) as Allianz Życie (+20.2%), CA Życie (+59.5%) and
   PKO Życie (GWP ×7.8) grew much faster than PZU Życie (+1.7%).

2. **Non-life growth is modest and motor-driven pricing pressure is visible.** Motor (classes 3
   and 10) is 55.0% of non-life GWP (Part D). Gross *paid* loss ratios worsened in both motor
   classes: MTPL 66.4% → 69.4% and own damage (casco) 60.7% → 66.5%, while GWP grew only 3.1% and
   1.7%. The average MTPL claim paid rose 4.9% to about PLN 12,200 and the average casco claim
   4.3% to about PLN 11,000, i.e. claims inflation outpaced premium growth.

3. **Property improved.** Paid loss ratios fell in fire and natural forces (43.2% → 38.9%) and other
   damage to property (47.8% → 39.8%).

4. **Actual vs expected flags (insurers with at least PLN 100m net earned premium).** Expected claims
   = insurer's net earned premium × market net loss ratio for the same line and period.
   - Non-life, **adverse in both years:** TU Zdrowie (A/E 1.28 in H1 2025, 1.21 in H1 2026).
   - Non-life, **favourable in both years:** Saltus TUW (0.32), TU Europa (0.59), PKO TU (0.76),
     TUW PZUW (0.78). The large insurers (PZU, Warta, Ergo Hestia, Compensa) all sit within ±7% of
     the market, which is expected since they largely *are* the market.
   - Life, **adverse in both years:** Vienna Life (1.34 → 1.37).

   A flag is a prompt for investigation (business mix, reinsurance, reserving, one-off events),
   not a conclusion: A/E against the whole market does not adjust for product mix.

![Non-life market share](dashboard/market_share_nonlife.png)
![Actual vs expected](dashboard/actual_vs_expected.png)
![GWP growth](dashboard/gwp_growth_nonlife.png)
![Paid loss ratio by class](dashboard/class_paid_loss_ratio.png)

---

## Pipeline

```
data/raw/<YYYYQq>/*.xlsx  (original KNF files, never edited)
        │  src/parse_part_a.py   insurers: life (A.3, A.7) + non-life (A.14, A.18)
        │  src/parse_part_d.py   classes:  D.2a (counts) + D.2c (amounts)
        ▼
data/processed/*.csv      tidy tables, one per line and period
        │  src/load_db.py        TRUNCATE + insert in one transaction (idempotent)
        ▼
PostgreSQL  insurer_results, class_results      (sql/schema.sql)
        │  sql/views.sql         market_period, insurer_period, insurer_ae
        ▼
sql/analysis.sql  (8 queries)   +   src/make_charts.py -> dashboard/*.png
```

`python3 src/run_pipeline.py` runs every step. **Adding a new quarter:** drop the two KNF files into
`data/raw/<YYYYQq>/` with their original names, run the pipeline, and add any new insurer names it
reports to `data/insurer_mapping.csv`.

## Data quality checks (in code; the run stops on failure)

1. **Reconciliation:** the sum over insurers equals KNF's *Razem / Total* row for every numeric
   column (tolerance PLN 1k, the rounding unit). For Part D, classes 1–18 plus active reinsurance
   equal the *Ogółem / Total* row.
2. **Completeness of joins:** premiums and claims tables are outer-joined with an indicator;
   any insurer missing from one side stops the run.
3. **Name mapping:** every raw insurer name must exist in `data/insurer_mapping.csv`
   (many raw names → one standard name, e.g. renames).
4. **Period check:** the reporting period printed in each sheet must match the folder name.
5. **Header check:** columns are identified by keywords in their headers, not by position; an
   unknown or ambiguous header stops the run.
6. **Sanity check:** H1 2026 non-life market net loss ratio = 62.8%, PZU has the largest GWP.

Unit tests (`pytest tests`) cover these checks on synthetic sheets.

## Method and assumptions

- **Net loss ratio** = net claims incurred / net earned premium (KNF A.14/A.18 and A.3/A.7).
  Market ratios are ratios of totals, never averages of insurer ratios.
- **A/E thresholds:** adverse if A/E > 1.15, favourable if < 0.85; insurers below PLN 100m net
  earned premium are marked *low volume* and not judged. These thresholds are judgement calls, not
  a credibility model.
- **Claim frequency** (Part D) = claims settled in H1 / risks in force at period end. This mixes a
  flow with a point-in-time exposure, so it is an approximate H1 rate, not an annual frequency.
- **Average claim paid** = gross claims paid (D.2c, activity in Poland) / number of claims settled
  (D.2a, direct business). Bases differ slightly; treat as approximate.
- **Insurer renames** mapped to one standard name: TUZ TUW → TUZ Ubezpieczenia TUiR S.A.
  (conversion to a joint-stock company, confirmed in the company's statute); Santander Allianz →
  Erste Allianz for both the life and non-life companies (**assumption** based on the Erste Group's
  2026 takeover of Santander Bank Polska and continuity of volumes; not yet confirmed in the KRS).

## Limitations and next steps

- Two periods only (H1 2025, H1 2026); more history would make the "own history" comparison
  and trend analysis meaningful.
- Life loss ratios are distorted by savings business, premium returns (e.g. negative GWP at
  Europa Życie in H1 2025) and run-off books; a product-level split would be needed.
- A/E against the market ignores business mix; a better expected value would weight market loss
  ratios by each insurer's class mix (needs insurer × class data, not published in Part A).
- Motor share by insurer (Tabl.A.17) is not parsed yet.
- The dashboard is static PNGs; a Power BI report on top of the PostgreSQL views is a next step.

## How to run

```bash
pip install -r requirements.txt
createdb -U postgres knf                    # PostgreSQL running locally; password via ~/.pgpass
python3 src/run_pipeline.py                 # parse, load, build views, draw charts
psql -U postgres -d knf -f sql/analysis.sql # analysis queries
python3 -m pytest tests                     # unit tests
```

## Repository structure

```
data/raw/<period>/        original KNF files, never edited
data/processed/           tidy CSVs (insurer level; classes/ for Part D)
data/insurer_mapping.csv  raw insurer name -> standard name
src/                      parsers, loader, charts, run_pipeline.py
sql/                      schema.sql, views.sql, analysis.sql
dashboard/                charts used in this README
tests/                    pytest unit tests
```

*Source: KNF, Biuletyn kwartalny. Rynek ubezpieczeń, Q2 2025 and Q2 2026 (Parts A and D).*
