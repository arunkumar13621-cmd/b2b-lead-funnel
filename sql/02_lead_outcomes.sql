-- 02 One row per lead: did it sign, how fast, and can it be scored fairly?

CREATE OR REPLACE TABLE int_lead_outcomes AS
WITH joined AS (
    SELECT
        l.mql_id,
        l.first_contact_date,
        date_trunc('month', l.first_contact_date)          AS contact_month,
        l.landing_page_id,
        l.origin,
        m.channel,
        m.channel_order,
        d.seller_id,
        d.won_at,
        date_diff('second', CAST(l.first_contact_date AS TIMESTAMP), d.won_at) / 86400.0
                                                           AS days_to_sign_raw
    FROM stg_leads AS l
    LEFT JOIN stg_deals AS d USING (mql_id)
    LEFT JOIN channel_map AS m USING (origin)
)
SELECT
    *,
    -- A win logged before the first contact date is a logging slip; count it as day 0
    -- (data check D08 reports how many). GREATEST skips NULLs in DuckDB, so leads
    -- without a deal are handled first: they have no days to sign.
    CASE WHEN won_at IS NULL THEN NULL ELSE GREATEST(days_to_sign_raw, 0) END
                                                           AS days_to_sign,
    won_at IS NOT NULL                                     AS signed_ever,
    won_at IS NOT NULL AND GREATEST(days_to_sign_raw, 0) <= ${sign_window}
                                                           AS signed_in_window,
    first_contact_date BETWEEN DATE '${cohort_start}' AND DATE '${cohort_end}'
                                                           AS in_cohort,
    first_contact_date + INTERVAL ${sign_window} DAY < TIMESTAMP '${deals_complete_until}'
                                                           AS sign_window_complete
FROM joined;
