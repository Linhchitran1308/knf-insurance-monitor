-- Analysis queries for the KNF insurance market monitor.
-- Requires schema.sql, load_db.py and views.sql. Amounts in PLN thousands.
-- Figures are cumulative year-to-date: only compare the same quarter across years.
-- "Latest" = the most recent period loaded; "previous" = same quarter one year earlier.


-- Q1. Market trend: GWP, growth and net loss ratio by line and year
SELECT
    line,
    period,
    n_insurers,
    ROUND(gwp)                                                              AS gwp,
    ROUND(100 * (gwp / LAG(gwp) OVER (PARTITION BY line, quarter ORDER BY year) - 1), 1)
                                                                            AS gwp_growth_pct,
    ROUND(100 * loss_ratio_net, 1)                                          AS loss_ratio_net_pct
FROM market_period
ORDER BY line, period;


-- Q2. Market share and rank by GWP, latest period
SELECT
    line,
    RANK() OVER (PARTITION BY line ORDER BY gwp DESC)          AS rank,
    insurer,
    ROUND(gwp)                                                 AS gwp,
    ROUND(100 * gwp / SUM(gwp) OVER (PARTITION BY line), 2)    AS market_share_pct
FROM insurer_period
WHERE period = (SELECT MAX(period) FROM insurer_period)
ORDER BY line, rank;


-- Q3. Market concentration over time: top-5 share and Herfindahl-Hirschman index (0-10,000)
WITH shares AS (
    SELECT
        period, line, insurer,
        100 * gwp / SUM(gwp) OVER (PARTITION BY period, line)                  AS share_pct,
        ROW_NUMBER() OVER (PARTITION BY period, line ORDER BY gwp DESC)        AS rn
    FROM insurer_period
)
SELECT
    period,
    line,
    ROUND(SUM(share_pct) FILTER (WHERE rn <= 5), 1)   AS top5_share_pct,
    ROUND(SUM(share_pct * share_pct))                 AS hhi
FROM shares
GROUP BY period, line
ORDER BY line, period;


-- Q4. GWP growth by insurer: latest vs previous year, and compound annual growth over all years
-- (standard names, so merged entities are combined pro forma)
WITH bounds AS (
    SELECT MAX(year) AS last_year, MIN(year) AS first_year,
           MAX(quarter) FILTER (WHERE year = (SELECT MAX(year) FROM insurer_period)) AS q
    FROM insurer_period
),
g AS (
    SELECT
        i.line, i.insurer,
        SUM(i.gwp) FILTER (WHERE i.year = b.first_year)    AS gwp_first,
        SUM(i.gwp) FILTER (WHERE i.year = b.last_year - 1) AS gwp_prev,
        SUM(i.gwp) FILTER (WHERE i.year = b.last_year)     AS gwp_last,
        b.last_year - b.first_year                         AS n_years
    FROM insurer_period i CROSS JOIN bounds b
    WHERE i.quarter = b.q
    GROUP BY i.line, i.insurer, b.last_year, b.first_year
)
SELECT
    line,
    insurer,
    ROUND(gwp_last)                                                   AS gwp_latest,
    CASE WHEN gwp_prev > 0
         THEN ROUND(100 * (gwp_last / gwp_prev - 1), 1)
    END                                                               AS growth_yoy_pct,
    CASE WHEN gwp_first > 0 AND gwp_last > 0
         THEN ROUND(100 * (POWER(gwp_last / gwp_first, 1.0 / n_years) - 1), 1)
    END                                                               AS cagr_pct
FROM g
WHERE gwp_last > 0
ORDER BY line, gwp_last DESC;


-- Q5. Actual vs expected in the latest period: vs the market and vs the insurer's own history
SELECT
    line,
    insurer,
    ROUND(earned_prem_net)                AS earned_prem_net,
    ROUND(100 * loss_ratio_net, 1)        AS loss_ratio_pct,
    ROUND(100 * market_loss_ratio, 1)     AS market_loss_ratio_pct,
    ROUND(ae_ratio, 2)                    AS ae_vs_market,
    ROUND(ae_own_history, 2)              AS ae_vs_own_history,
    ae_flag
FROM insurer_ae
WHERE period = (SELECT MAX(period) FROM insurer_ae)
  AND ae_flag NOT IN ('low volume', 'not meaningful')
ORDER BY line, ae_ratio DESC;


-- Q6. Persistent deviations: insurers flagged in the same direction in every year they were judged
SELECT
    line,
    insurer,
    MIN(ae_flag)                                                           AS ae_flag,
    COUNT(*)                                                               AS n_years_flagged,
    STRING_AGG(year || ': ' || ROUND(ae_ratio, 2), ', ' ORDER BY year)     AS ae_by_year
FROM insurer_ae
WHERE ae_flag IN ('adverse', 'favourable', 'in line')
GROUP BY line, insurer
HAVING COUNT(DISTINCT ae_flag) = 1
   AND MIN(ae_flag) <> 'in line'
   AND COUNT(*) >= 3
ORDER BY line, ae_flag, insurer;


-- Q7. Deteriorating vs own history: better than the market but worse than the insurer's own past
SELECT
    line,
    insurer,
    ROUND(ae_ratio, 2)                AS ae_vs_market,
    ROUND(ae_own_history, 2)          AS ae_vs_own_history,
    ROUND(100 * loss_ratio_net, 1)    AS loss_ratio_pct
FROM insurer_ae
WHERE period = (SELECT MAX(period) FROM insurer_ae)
  AND ae_own_history > 1.15
ORDER BY line, ae_own_history DESC;


-- Q8. Non-life classes: frequency, average claim and paid loss ratio, latest vs previous year
SELECT
    cur.class_no,
    cur.class_name,
    ROUND(cur.gwp_class)                                                 AS gwp_latest,
    ROUND(100 * (cur.gwp_class / prev.gwp_class - 1), 1)                AS gwp_growth_pct,
    ROUND(100 * cur.claim_frequency, 2)                                  AS claim_freq_pct,
    ROUND(cur.avg_claim_paid_pln)                                        AS avg_claim_pln,
    ROUND(100 * (cur.avg_claim_paid_pln / prev.avg_claim_paid_pln - 1), 1) AS avg_claim_change_pct,
    ROUND(100 * cur.paid_loss_ratio_gross, 1)                            AS paid_lr_latest_pct,
    ROUND(100 * prev.paid_loss_ratio_gross, 1)                           AS paid_lr_prev_pct
FROM class_results cur
JOIN class_results prev
  ON prev.class_no = cur.class_no
 AND prev.quarter = cur.quarter
 AND prev.year = cur.year - 1
WHERE cur.period = (SELECT MAX(period) FROM class_results)
ORDER BY cur.gwp_class DESC;


-- Q9. Motor (classes 3 and 10) over time: share of GWP, paid loss ratios, average claims
SELECT
    period,
    ROUND(100 * SUM(gwp_class) FILTER (WHERE class_no IN (3, 10)) / SUM(gwp_class), 1) AS motor_share_of_gwp_pct,
    ROUND(100 * SUM(claims_paid_class) FILTER (WHERE class_no = 10)
              / SUM(gwp_class) FILTER (WHERE class_no = 10), 1)                         AS mtpl_paid_lr_pct,
    ROUND(100 * SUM(claims_paid_class) FILTER (WHERE class_no = 3)
              / SUM(gwp_class) FILTER (WHERE class_no = 3), 1)                          AS casco_paid_lr_pct,
    ROUND(SUM(avg_claim_paid_pln) FILTER (WHERE class_no = 10))                         AS mtpl_avg_claim_pln,
    ROUND(SUM(avg_claim_paid_pln) FILTER (WHERE class_no = 3))                          AS casco_avg_claim_pln
FROM class_results
GROUP BY period
ORDER BY period;
