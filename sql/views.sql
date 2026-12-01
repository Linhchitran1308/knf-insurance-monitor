-- Derived views. Run after schema.sql and load_db.py:
--   psql -U postgres -d knf -f sql/views.sql

DROP VIEW IF EXISTS insurer_ae;
DROP VIEW IF EXISTS insurer_period;
DROP VIEW IF EXISTS market_period;

-- Market totals per line and period
CREATE VIEW market_period AS
SELECT
    period, year, quarter, line,
    COUNT(*)                                       AS n_insurers,
    SUM(gwp)                                       AS gwp,
    SUM(earned_prem_net)                           AS earned_prem_net,
    SUM(claims_incurred_net)                       AS claims_incurred_net,
    SUM(claims_incurred_net) / SUM(earned_prem_net) AS loss_ratio_net
FROM insurer_results
GROUP BY period, year, quarter, line;

-- Insurer totals per line and period, on standard names (renamed entities combined)
CREATE VIEW insurer_period AS
SELECT
    period, year, quarter, line, insurer,
    SUM(gwp)                                        AS gwp,
    SUM(earned_prem_net)                            AS earned_prem_net,
    SUM(claims_incurred_net)                        AS claims_incurred_net,
    SUM(claims_incurred_net) / NULLIF(SUM(earned_prem_net), 0) AS loss_ratio_net
FROM insurer_results
GROUP BY period, year, quarter, line, insurer;

-- Actual vs expected claims.
-- Expected = insurer's net earned premium x market net loss ratio (same line, same period).
-- A/E = actual / expected = insurer loss ratio / market loss ratio.
-- ae_own_history uses the insurer's own pooled loss ratio from earlier years instead of the market.
-- Flags (assumptions, see README):
--   'not meaningful' earned premium zero or negative (e.g. premium returns)
--   'low volume'  earned premium below 100,000 (PLN thousands = PLN 100m): too small to judge
--   'adverse'     A/E above 1.15
--   'favourable'  A/E below 0.85
CREATE VIEW insurer_ae AS
WITH base AS (
    SELECT
        i.period, i.year, i.quarter, i.line, i.insurer,
        i.gwp, i.earned_prem_net,
        i.claims_incurred_net                       AS actual_claims,
        i.earned_prem_net * m.loss_ratio_net        AS expected_claims,
        i.loss_ratio_net,
        m.loss_ratio_net                            AS market_loss_ratio
    FROM insurer_period i
    JOIN market_period m USING (period, line)
),
with_history AS (
    SELECT
        b.*,
        b.actual_claims / NULLIF(b.expected_claims, 0)  AS ae_ratio,
        -- same period one year earlier (H1 vs H1)
        LAG(b.loss_ratio_net) OVER w                    AS loss_ratio_prev_year,
        LAG(b.earned_prem_net) OVER w                   AS earned_prem_prev_year,
        -- own history: all earlier periods of the same quarter, pooled (sum / sum)
        SUM(b.actual_claims) OVER w_prior               AS claims_prior_years,
        SUM(b.earned_prem_net) OVER w_prior             AS earned_prem_prior_years
    FROM base b
    WINDOW w AS (PARTITION BY b.line, b.insurer, b.quarter ORDER BY b.year),
           w_prior AS (PARTITION BY b.line, b.insurer, b.quarter ORDER BY b.year
                       ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
)
SELECT
    period, year, quarter, line, insurer, gwp, earned_prem_net,
    actual_claims, expected_claims, loss_ratio_net, market_loss_ratio, ae_ratio,
    loss_ratio_prev_year,
    -- only compare with last year when both years have enough volume
    CASE WHEN earned_prem_prev_year >= 100000 AND earned_prem_net >= 100000
         THEN loss_ratio_net - loss_ratio_prev_year
    END AS loss_ratio_change_yoy,
    -- A/E vs own history: expected = earned premium x the insurer's pooled earlier loss ratio
    CASE WHEN earned_prem_prior_years >= 100000 AND earned_prem_net >= 100000
         THEN actual_claims / NULLIF(earned_prem_net * claims_prior_years / earned_prem_prior_years, 0)
    END AS ae_own_history,
    CASE
        WHEN earned_prem_net <= 0     THEN 'not meaningful'
        WHEN earned_prem_net < 100000 THEN 'low volume'
        WHEN ae_ratio > 1.15          THEN 'adverse'
        WHEN ae_ratio < 0.85          THEN 'favourable'
        ELSE 'in line'
    END AS ae_flag
FROM with_history;
