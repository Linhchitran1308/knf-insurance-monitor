# Polish Insurance Market Monitor (KNF data)

A reproducible pipeline and analysis of the Polish insurance market built on **real, public data**
from the quarterly bulletins of the Polish Financial Supervision Authority (KNF, *Biuletyn kwartalny.
Rynek ubezpieczeń*). It parses KNF's Excel files (two different layouts across years), reconciles
them, loads them into PostgreSQL and analyses premiums, market share, loss ratios and claim
statistics, with an **actual vs expected** (A/E) view that flags insurers whose claims experience
deviates from the market and from their own history.

**Stack:** Python (pandas, openpyxl, SQLAlchemy, matplotlib), PostgreSQL 17, SQL (window functions,
CTEs, views), pytest.

**Coverage:** H1 2023 – H1 2026 (cumulative 01.01–30.06 each year), up to 29 non-life and 23 life
insurers, 18 non-life classes of business. Mergers are combined *pro forma* so growth is like-for-like.

---

## Key findings

All amounts are from KNF Part A unless stated. KNF figures are cumulative year-to-date, so only
H1 is compared with H1.

| | Non-life | Life |
|---|---|---|
| GWP H1 2026 | PLN 33.70 bn | PLN 13.61 bn |
| GWP CAGR H1 2023 → H1 2026 | 6.7% a year | 6.5% a year |
| GWP growth, last three years | +12.0%, +4.0%, +4.3% | +4.6%, +2.6%, +12.5% |
| Net loss ratio H1 2023 → H1 2026 | 61.0% → 62.8% | 75.3% → 68.6%* |
| Top-5 share / HHI, H1 2026 | 77.5% / 1,525 | 76.1% / 2,022 |

\* For life insurance "claims" include maturities and surrenders on savings products, so the
loss ratio is a much weaker profitability signal than in non-life. See *Limitations*.

1. **Motor margins are being squeezed by claim severity, not frequency.** Motor (classes 3 and 10)
   is 55% of non-life GWP (Part D). For MTPL the number of claims settled *fell* (−1.1% a year;
   frequency 2.01% → 1.73% of risks in force), but the average claim paid rose 9.9% a year
   (PLN 9,198 → 12,210), faster than MTPL premium (+7.6% a year). Own damage (casco) shows the
   same pattern more sharply: average claim +7.2% a year, premium +5.9% a year, and the gross paid
   loss ratio rose from 55.4% to 66.5%. This is consistent with repair-cost and claims inflation
   outpacing pricing.

2. **Non-life growth has slowed** from +12.0% (H1 2024) to about +4% in each of the last two years,
   while the market net loss ratio drifted up from 61.0% to 62.8%.

3. **A concentrated market led by PZU.** PZU writes 26.6% of non-life GWP; with Warta (20.0%) and
   Ergo Hestia (15.9%) the top three hold 62.5%. In life, PZU Życie alone holds 40.2%.
   Concentration is stable in non-life (HHI 1,504 → 1,525).

4. **Actual vs expected, two lenses** (insurers with at least PLN 100m net earned premium):
   - *Versus the market* (expected = insurer earned premium × market loss ratio).
     **Persistent in all four years:** Vienna Life adverse and worsening (A/E 1.27 → 1.33 → 1.34 →
     1.37); Saltus TUW (≈0.33), TU Europa and PKO TU (non-life) and Cardif, Erste Allianz Życie,
     Unum Życie and Ergo Hestia Życie (life) favourable. The largest non-life insurers (PZU, Warta, Ergo Hestia, Compensa) stay within ±7%
     of the market, as expected since they largely *are* the market.
   - *Versus own history* (expected = insurer earned premium × its own pooled loss ratio from
     earlier years). This catches deterioration that the market view hides: **TU Europa** is still
     better than the market (A/E 0.59) but 55% worse than its own past (A/E 1.55); Cardif Polska
     Życie (1.40) and Erste Allianz Życie (1.17) show the same pattern.

   A flag is a prompt for investigation (business mix, reinsurance, reserving, one-off events), not
   a conclusion: A/E against the whole market does not adjust for product mix.

![Motor claims inflation](dashboard/motor_trend.png)
![Actual vs expected](dashboard/actual_vs_expected.png)
![Non-life market share](dashboard/market_share_nonlife.png)
![GWP growth](dashboard/gwp_growth_nonlife.png)
![Paid loss ratio by class](dashboard/class_paid_loss_ratio.png)

---

## Pipeline

```
data/raw/<YYYYQq>/*.xlsx  (original KNF files, never edited; Polish or English file names)
        │  src/parse_part_a.py   insurers: life (A.3, A.7) + non-life (A.14, A.18)
        │  src/parse_part_d.py   classes:  D.2a (counts) + D.2c (amounts)
        ▼
data/processed/*.csv      tidy tables, one per line and period
        │  src/load_db.py        TRUNCATE + insert in one transaction (idempotent)
        ▼
PostgreSQL  insurer_results, class_results      (sql/schema.sql)
        │  sql/views.sql         market_period, insurer_period, insurer_ae
        ▼
sql/analysis.sql  (9 queries)   +   src/make_charts.py -> dashboard/*.png
```

`python3 src/run_pipeline.py` runs every step. **Adding a new period:** drop the two KNF files into
`data/raw/<YYYYQq>/` with their original names, run the pipeline, and add any new insurer names it
reports to `data/insurer_mapping.csv`.

## Handling KNF's file formats

- **Two layouts.** From 2025 each table has one column per metric and the period printed above it.
  Up to 2024 each metric has three columns (previous year, current year, % change) with a date
  range above each. The parser identifies columns by **header keywords** and picks the value
  column whose **date range matches the folder's period**, never by position.
- **Inconsistent names.** Sheet names with and without a trailing dot (`Tabl.A.14.` vs
  `Tabl.A.18`); files published under Polish or English names; footnote marks appended to insurer
  names that differ between sheets (`AVIVA ...*` vs `AVIVA ...***`).
- **Mergers.** Absorbed insurers appear with `-` instead of figures in the year after a merger;
  such rows are dropped. Renamed and merged insurers are mapped to one standard name
  (`data/insurer_mapping.csv`), so the analysis compares like with like.

## Data quality checks (in code; the run stops on failure)

1. **Reconciliation:** the sum over insurers equals KNF's *Razem / Total* row for every metric
   (tolerance PLN 1k, the rounding unit). For Part D, classes 1–18 plus active reinsurance equal
   the *Ogółem / Total* row.
2. **Completeness of joins:** premiums and claims are outer-joined with an indicator; an insurer
   missing from either side stops the run.
3. **Name mapping:** every raw insurer name must exist in the mapping file.
4. **Period check:** the reporting period printed in each sheet must match the folder name.
5. **Header check:** an unknown or ambiguous column header stops the run.
6. **Cross-file consistency:** files up to 2024 repeat the prior year's figures; these are compared
   with that year's own file. H1 2023 figures in the 2024 file match the 2023 file exactly.
7. **Sanity check:** H1 2026 non-life market net loss ratio = 62.8%, PZU has the largest GWP.

Unit tests (`pytest tests`, 9 tests) cover these checks and both layouts on synthetic sheets.

## Method and assumptions

- **Net loss ratio** = net claims incurred / net earned premium (KNF A.14/A.18 and A.3/A.7).
  Market and pooled ratios are ratios of totals, never averages of insurer ratios.
- **A/E thresholds:** adverse if A/E > 1.15, favourable if < 0.85; insurers below PLN 100m net
  earned premium are *low volume* and not judged; zero or negative earned premium is *not
  meaningful*. These thresholds are judgement calls, not a credibility model.
- **Claim frequency** (Part D) = claims settled in H1 / risks in force at period end: a flow over a
  point-in-time exposure, so an approximate H1 rate, not an annual frequency.
- **Average claim paid** = gross claims paid (D.2c, activity in Poland) / number of claims settled
  (D.2a, direct business). Bases differ slightly; treat as approximate.
- **Mergers and renames** mapped to one standard name (pro forma):
  - Aviva TU Ogólnych → Allianz Polska, NNLife + Nationale-Nederlanden (both noted in KNF's own
    footnotes; the absorbed entities report no figures after the merger);
  - Wiener → Compensa (merger 1 July 2024);
  - Aegon Życie and Compensa Życie → Vienna Life (merger 1 October 2024);
  - TUZ TUW → TUZ Ubezpieczenia TUiR S.A. (conversion to a joint-stock company);
  - Santander Allianz → Erste Allianz, life and non-life (**assumption** based on the Erste Group's
    2026 takeover of Santander Bank Polska and continuity of volumes; not confirmed in the KRS).

## Limitations and next steps

- Life loss ratios are distorted by savings business, premium returns (e.g. negative GWP at
  Europa Życie in H1 2025) and run-off books; a product-level split would be needed.
- A/E against the market ignores business mix; a better expected value would weight market loss
  ratios by each insurer's class mix (needs insurer × class data, not published in Part A).
- Paid loss ratios by class (Part D) are gross and on a paid basis, so they lag incurred experience.
- Motor share by insurer (Tabl.A.17) is not parsed yet.
- The dashboard is static PNGs; a Power BI or Tableau report on top of the PostgreSQL views is a
  next step.

## How to run

```bash
pip install -r requirements.txt
createdb -U postgres knf                    # PostgreSQL running locally; password via ~/.pgpass
python3 src/run_pipeline.py                 # parse, check, load, build views, draw charts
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

*Source: KNF, Biuletyn kwartalny. Rynek ubezpieczeń, Q2 2023 – Q2 2026 (Parts A and D).*
