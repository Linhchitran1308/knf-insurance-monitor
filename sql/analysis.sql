-- Analysis queries for the KNF insurance market monitor.
-- Requires schema.sql, load_db.py and views.sql. Amounts in PLN thousands.
-- Figures are cumulative year-to-date: only compare the same quarter across years.


-- Q1. Market overview: GWP, growth and net loss ratio by line, H1 vs H1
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


-- Q3. Market concentration: top-5 share and Herfindahl-Hirschman index (HHI, 0-10,000)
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


-- Q4. GWP growth by insurer, H1 2025 vs H1 2026 (insurers present in both years)
SELECT
    line,
    insurer,
    ROUND(SUM(gwp) FILTER (WHERE year = 2025))                       AS gwp_2025,
    ROUND(SUM(gwp) FILTER (WHERE year = 2026))                       AS gwp_2026,
    ROUND(100 * (SUM(gwp) FILTER (WHERE year = 2026)
               / NULLIF(SUM(gwp) FILTER (WHERE year = 2025), 0) - 1), 1) AS growth_pct
FROM insurer_period
WHERE quarter = 2
GROUP BY line, insurer
HAVING SUM(gwp) FILTER (WHERE year = 2025) > 0
   AND SUM(gwp) FILTER (WHERE year = 2026) > 0
ORDER BY line, gwp_2026 DESC;


-- Q5. Actual vs expected: insurers flagged in the latest period
SELECT
    line,
    insurer,
    ROUND(earned_prem_net)               AS earned_prem_net,
    ROUND(100 * loss_ratio_net, 1)       AS loss_ratio_pct,
    ROUND(100 * market_loss_ratio, 1)    AS market_loss_ratio_pct,
    ROUND(ae_ratio, 2)                   AS ae_ratio,
    ROUND(100 * loss_ratio_change_yoy, 1) AS lr_change_yoy_pp,
    ae_flag
FROM insurer_ae
WHERE period = (SELECT MAX(period) FROM insurer_ae)
  AND ae_flag IN ('adverse', 'favourable')
ORDER BY line, ae_ratio DESC;


-- Q6. Insurers flagged in both years (persistent deviation, not one-off noise)
SELECT
    line,
    insurer,
    STRING_AGG(period || ': ' || ROUND(ae_ratio, 2), ', ' ORDER BY period) AS ae_by_period,
    MIN(ae_flag)                                                           AS ae_flag
FROM insurer_ae
WHERE ae_flag IN ('adverse', 'favourable')
GROUP BY line, insurer
HAVING COUNT(DISTINCT period) = 2 AND COUNT(DISTINCT ae_flag) = 1
ORDER BY line, insurer;


-- Q7. Non-life classes: frequency, average claim and paid loss ratio, H1 vs H1
SELECT
    c26.class_no,
    c26.class_name,
    ROUND(c26.gwp_class)                                              AS gwp_2026,
    ROUND(100 * (c26.gwp_class / c25.gwp_class - 1), 1)              AS gwp_growth_pct,
    ROUND(100 * c26.claim_frequency, 2)                               AS claim_freq_2026_pct,
    ROUND(c26.avg_claim_paid_pln)                                     AS avg_claim_2026_pln,
    ROUND(100 * (c26.avg_claim_paid_pln / c25.avg_claim_paid_pln - 1), 1) AS avg_claim_change_pct,
    ROUND(100 * c26.paid_loss_ratio_gross, 1)                         AS paid_lr_2026_pct,
    ROUND(100 * c25.paid_loss_ratio_gross, 1)                         AS paid_lr_2025_pct
FROM class_results c26
JOIN class_results c25
  ON c25.class_no = c26.class_no
 AND c25.quarter = c26.quarter
 AND c25.year = c26.year - 1
WHERE c26.year = 2026
ORDER BY c26.gwp_class DESC;


-- Q8. Motor focus (classes 3 and 10): share of non-life GWP and claims drivers
SELECT
    period,
    ROUND(100 * SUM(gwp_class) FILTER (WHERE class_no IN (3, 10)) / SUM(gwp_class), 1) AS motor_share_of_gwp_pct,
    ROUND(SUM(claims_paid_class) FILTER (WHERE class_no = 10)
        / SUM(gwp_class) FILTER (WHERE class_no = 10) * 100, 1)                         AS mtpl_paid_lr_pct,
    ROUND(SUM(claims_paid_class) FILTER (WHERE class_no = 3)
        / SUM(gwp_class) FILTER (WHERE class_no = 3) * 100, 1)                          AS casco_paid_lr_pct
FROM class_results
GROUP BY period
ORDER BY period;
