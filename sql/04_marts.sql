-- 04 Reporting tables. Each one is a reusable answer to one question.

-- Q1. Which lead sources bring sellers who sign and then sell?
CREATE OR REPLACE TABLE mart_channel AS
WITH leads AS (
    SELECT
        channel,
        channel_order,
        COUNT(*)                                          AS leads,
        COUNT(*) FILTER (WHERE signed_in_window)          AS signed_in_window,
        COUNT(*) FILTER (WHERE signed_ever)               AS signed_ever,
        MEDIAN(days_to_sign) FILTER (WHERE signed_in_window) AS median_days_to_sign
    FROM int_lead_outcomes
    WHERE in_cohort AND sign_window_complete
    GROUP BY channel, channel_order
), act AS (
    SELECT
        channel,
        COUNT(*)                                          AS deals_scored,
        COUNT(*) FILTER (WHERE active_in_window)          AS active_sellers,
        ROUND(SUM(sales_in_window), 2)                    AS sales_in_window
    FROM deal_activation
    WHERE in_cohort AND signed_in_window AND active_window_complete
    GROUP BY channel
)
SELECT
    leads.*,
    COALESCE(act.deals_scored, 0)    AS deals_scored,
    COALESCE(act.active_sellers, 0)  AS active_sellers,
    COALESCE(act.sales_in_window, 0) AS sales_in_window
FROM leads
LEFT JOIN act USING (channel)
ORDER BY channel_order;

-- Q2. Is the share of leads that sign steady from month to month?
CREATE OR REPLACE TABLE mart_monthly AS
SELECT
    contact_month,
    COUNT(*)                                   AS leads,
    COUNT(*) FILTER (WHERE signed_in_window)   AS signed_in_window,
    BOOL_AND(in_cohort)                        AS in_cohort,
    BOOL_AND(sign_window_complete)             AS window_complete
FROM int_lead_outcomes
GROUP BY contact_month
ORDER BY contact_month;

CREATE OR REPLACE TABLE mart_monthly_channel AS
SELECT
    contact_month,
    channel,
    channel_order,
    COUNT(*)                                   AS leads,
    COUNT(*) FILTER (WHERE signed_in_window)   AS signed_in_window
FROM int_lead_outcomes
WHERE in_cohort
GROUP BY contact_month, channel, channel_order
ORDER BY contact_month, channel_order;

-- Q3. Which landing pages turn leads into signed sellers?
CREATE OR REPLACE TABLE mart_landing_pages AS
SELECT
    landing_page_id,
    COUNT(*)                                   AS leads,
    COUNT(*) FILTER (WHERE signed_in_window)   AS signed_in_window,
    MODE(channel)                              AS main_channel,
    COUNT(*) FILTER (WHERE channel = 'Unknown source') AS unknown_source_leads
FROM int_lead_outcomes
WHERE in_cohort
GROUP BY landing_page_id
ORDER BY leads DESC, landing_page_id;

CREATE OR REPLACE TABLE mart_page_channel AS
SELECT
    landing_page_id,
    channel,
    COUNT(*)                                   AS leads,
    COUNT(*) FILTER (WHERE signed_in_window)   AS signed_in_window
FROM int_lead_outcomes
WHERE in_cohort
GROUP BY landing_page_id, channel;

-- Q4. How long does a lead take to sign?
CREATE OR REPLACE TABLE mart_time_to_sign AS
SELECT
    CASE
        WHEN CEIL(days_to_sign) <= 7   THEN '0 to 7'
        WHEN CEIL(days_to_sign) <= 14  THEN '8 to 14'
        WHEN CEIL(days_to_sign) <= 30  THEN '15 to 30'
        WHEN CEIL(days_to_sign) <= 60  THEN '31 to 60'
        WHEN CEIL(days_to_sign) <= 90  THEN '61 to 90'
        WHEN CEIL(days_to_sign) <= 180 THEN '91 to 180'
        ELSE 'Over 180'
    END                                        AS days_bucket,
    MIN(days_to_sign)                          AS sort_key,
    COUNT(*)                                   AS deals
FROM int_lead_outcomes
WHERE in_cohort AND signed_ever
GROUP BY days_bucket
ORDER BY sort_key;
