-- 03 One row per signed seller: did they make a first sale soon after signing?

CREATE OR REPLACE TABLE int_seller_orders AS
SELECT
    i.seller_id,
    o.order_id,
    o.purchased_at,
    ROUND(SUM(i.price), 2) AS order_value
FROM stg_order_items AS i
JOIN stg_orders AS o USING (order_id)
WHERE o.order_status NOT IN (${excluded_status})
GROUP BY i.seller_id, o.order_id, o.purchased_at;

CREATE OR REPLACE TABLE int_deal_activation AS
SELECT
    lo.mql_id,
    lo.seller_id,
    lo.channel,
    lo.channel_order,
    lo.in_cohort,
    lo.signed_in_window,
    lo.won_at,
    lo.won_at + INTERVAL ${active_window} DAY < TIMESTAMP '${orders_complete_until}'
                                                    AS active_window_complete,
    MIN(s.purchased_at)                             AS first_sale_at,
    COUNT(s.order_id) FILTER (WHERE s.purchased_at <= lo.won_at + INTERVAL ${active_window} DAY)
                                                    AS orders_in_window,
    ROUND(COALESCE(SUM(s.order_value) FILTER (WHERE s.purchased_at <= lo.won_at + INTERVAL ${active_window} DAY), 0), 2)
                                                    AS sales_in_window
FROM int_lead_outcomes AS lo
LEFT JOIN int_seller_orders AS s
       ON s.seller_id = lo.seller_id
      AND s.purchased_at >= lo.won_at
WHERE lo.signed_ever
GROUP BY ALL;

CREATE OR REPLACE TABLE deal_activation AS
SELECT *, orders_in_window > 0 AS active_in_window
FROM int_deal_activation;
