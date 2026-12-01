DROP TABLE IF EXISTS insurer_results;

CREATE TABLE insurer_results (
    period               TEXT    NOT NULL,
    year                 INTEGER NOT NULL,
    quarter              INTEGER NOT NULL,
    line                 TEXT    NOT NULL,
    insurer_raw          TEXT    NOT NULL,
    insurer              TEXT    NOT NULL,
    earned_prem_net      NUMERIC,
    gwp                  NUMERIC,
    claims_incurred_net  NUMERIC,
    claims_paid_gross    NUMERIC,
    loss_ratio_net       NUMERIC,
    PRIMARY KEY (period, line, insurer_raw)
);