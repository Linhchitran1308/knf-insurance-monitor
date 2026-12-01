-- Schema for the KNF insurance market monitor. Amounts are in PLN thousands unless stated.
-- Views from views.sql depend on the tables, so drop them first
DROP VIEW IF EXISTS insurer_ae;
DROP VIEW IF EXISTS insurer_period;
DROP VIEW IF EXISTS market_period;
DROP TABLE IF EXISTS insurer_results;
DROP TABLE IF EXISTS class_results;

-- One row per insurer, line of business and period (KNF Part A)
CREATE TABLE insurer_results (
    period               TEXT    NOT NULL,   -- e.g. '2026Q2' (cumulative year-to-date)
    year                 INTEGER NOT NULL,
    quarter              INTEGER NOT NULL,
    line                 TEXT    NOT NULL,   -- 'life' / 'non-life'
    insurer_raw          TEXT    NOT NULL,   -- name as printed by KNF
    insurer              TEXT    NOT NULL,   -- standard name from insurer_mapping.csv
    earned_prem_net      NUMERIC,
    gwp                  NUMERIC,
    claims_incurred_net  NUMERIC,
    claims_paid_gross    NUMERIC,
    loss_ratio_net       NUMERIC,
    PRIMARY KEY (period, line, insurer_raw)
);

-- One row per non-life class and period (KNF Part D, tables D.2a and D.2c)
CREATE TABLE class_results (
    period                 TEXT    NOT NULL,
    year                   INTEGER NOT NULL,
    quarter                INTEGER NOT NULL,
    class_no               INTEGER NOT NULL,  -- 1-18
    class_name             TEXT    NOT NULL,
    policies_written       BIGINT,
    policies_in_force      BIGINT,
    risks_written          BIGINT,
    risks_in_force         BIGINT,
    claims_settled         BIGINT,            -- number of claims
    gwp_class              NUMERIC,           -- PLN thousands, activity in Poland
    claims_paid_class      NUMERIC,           -- PLN thousands, activity in Poland
    claim_frequency        NUMERIC,           -- claims_settled / risks_in_force (approximation)
    avg_claim_paid_pln     NUMERIC,           -- PLN (not thousands)
    paid_loss_ratio_gross  NUMERIC,
    PRIMARY KEY (period, class_no)
);
