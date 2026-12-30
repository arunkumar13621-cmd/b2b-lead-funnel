-- 01 Staging: read every raw file as text, then cast types on purpose.
-- TRY_CAST turns a bad value into NULL, and the data checks count those NULLs.

CREATE OR REPLACE TABLE raw_leads AS
SELECT * FROM read_csv('${raw_dir}/olist_marketing_qualified_leads_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE raw_deals AS
SELECT * FROM read_csv('${raw_dir}/olist_closed_deals_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('${raw_dir}/olist_orders_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE raw_order_items AS
SELECT * FROM read_csv('${raw_dir}/olist_order_items_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE raw_sellers AS
SELECT * FROM read_csv('${raw_dir}/olist_sellers_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE channel_map AS
SELECT * FROM (VALUES ${channel_rows}) AS t(origin, channel, channel_order);

CREATE OR REPLACE TABLE stg_leads AS
SELECT
    mql_id,
    TRY_CAST(first_contact_date AS DATE)        AS first_contact_date,
    landing_page_id,
    COALESCE(NULLIF(TRIM(origin), ''), '(missing)') AS origin
FROM raw_leads;

CREATE OR REPLACE TABLE stg_deals AS
SELECT
    mql_id,
    seller_id,
    sdr_id,
    sr_id,
    TRY_CAST(won_date AS TIMESTAMP)             AS won_at,
    NULLIF(TRIM(business_segment), '')          AS business_segment,
    NULLIF(TRIM(lead_type), '')                 AS lead_type
FROM raw_deals;

CREATE OR REPLACE TABLE stg_orders AS
SELECT
    order_id,
    order_status,
    TRY_CAST(order_purchase_timestamp AS TIMESTAMP) AS purchased_at
FROM raw_orders;

CREATE OR REPLACE TABLE stg_order_items AS
SELECT
    order_id,
    TRY_CAST(order_item_id AS INTEGER)          AS order_item_id,
    seller_id,
    TRY_CAST(price AS DOUBLE)                   AS price
FROM raw_order_items;

CREATE OR REPLACE TABLE stg_sellers AS
SELECT seller_id, seller_state FROM raw_sellers;
