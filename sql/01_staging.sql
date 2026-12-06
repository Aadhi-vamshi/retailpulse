-- ============================================================================
-- 01_staging.sql
-- Typed, deduplicated and validated staging layer.
--
-- Source tables are loaded by src/retailpulse/ingest.py as raw_<entity>.
-- Every table is keyed and deduplicated with ROW_NUMBER so downstream joins
-- cannot fan out. Missing values are made explicit (COALESCE / NULL) rather
-- than silently dropped.
-- ============================================================================

CREATE OR REPLACE TABLE stg_customers AS
SELECT
    customer_id,
    customer_unique_id,
    LPAD(CAST(customer_zip_code_prefix AS VARCHAR), 5, '0') AS zip_prefix,
    COALESCE(customer_city, 'unknown') AS customer_city,
    COALESCE(customer_state, 'unknown') AS customer_state
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY customer_id) AS rn
    FROM raw_customers
)
WHERE rn = 1;

-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_orders AS
SELECT
    order_id,
    customer_id,
    order_status,
    CAST(order_purchase_timestamp AS TIMESTAMP)  AS purchased_at,
    CAST(order_approved_at AS TIMESTAMP)         AS approved_at,
    CAST(order_delivered_carrier_date AS TIMESTAMP) AS shipped_at,
    CAST(order_delivered_customer_date AS TIMESTAMP) AS delivered_at,
    CAST(order_estimated_delivery_date AS TIMESTAMP) AS estimated_at,
    CAST(order_purchase_timestamp AS DATE)       AS purchase_date,
    CASE WHEN order_status = 'canceled' THEN 1 ELSE 0 END AS is_cancelled,
    CASE WHEN order_status IN ('canceled', 'unavailable') THEN 0 ELSE 1 END AS is_valid
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id ORDER BY order_purchase_timestamp
        ) AS rn
    FROM raw_orders
)
WHERE rn = 1;

-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_order_items AS
SELECT
    order_id,
    order_item_id,
    product_id,
    seller_id,
    CAST(shipping_limit_date AS TIMESTAMP) AS shipping_limit_at,
    CAST(price AS DOUBLE)                  AS price,
    CAST(freight_value AS DOUBLE)          AS freight_value
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, order_item_id ORDER BY order_id
        ) AS rn
    FROM raw_order_items
)
WHERE rn = 1;

-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_payments AS
SELECT
    order_id,
    payment_sequential,
    COALESCE(payment_type, 'not_defined') AS payment_type,
    CAST(payment_installments AS INTEGER) AS payment_installments,
    CAST(payment_value AS DOUBLE)         AS payment_value
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, payment_sequential ORDER BY order_id
        ) AS rn
    FROM raw_order_payments
)
WHERE rn = 1;

-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_reviews AS
SELECT
    review_id,
    order_id,
    CAST(review_score AS INTEGER)      AS review_score,
    CAST(review_creation_date AS TIMESTAMP) AS review_created_at,
    CAST(review_answer_timestamp AS TIMESTAMP) AS review_answered_at
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY review_id, order_id ORDER BY review_id
        ) AS rn
    FROM raw_order_reviews
)
WHERE rn = 1;

-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_products AS
SELECT
    p.product_id,
    COALESCE(t.product_category_name_english, p.product_category_name, 'unknown')
        AS product_category,
    CAST(p.product_weight_g AS DOUBLE) AS weight_g
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY product_id) AS rn
    FROM raw_products
) p
LEFT JOIN raw_category_translation t
    ON p.product_category_name = t.product_category_name
WHERE p.rn = 1;

-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_sellers AS
SELECT
    seller_id,
    LPAD(CAST(seller_zip_code_prefix AS VARCHAR), 5, '0') AS zip_prefix,
    COALESCE(seller_city, 'unknown') AS seller_city,
    COALESCE(seller_state, 'unknown') AS seller_state
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY seller_id ORDER BY seller_id) AS rn
    FROM raw_sellers
)
WHERE rn = 1;

-- ---------------------------------------------------------------------------
-- Geolocation is aggregated to one row per ZIP prefix to avoid the classic
-- 1-to-many fan-out that multiplies order rows when joined directly.
CREATE OR REPLACE TABLE stg_geolocation AS
SELECT
    LPAD(CAST(geolocation_zip_code_prefix AS VARCHAR), 5, '0') AS zip_prefix,
    AVG(CAST(geolocation_lat AS DOUBLE)) AS latitude,
    AVG(CAST(geolocation_lng AS DOUBLE)) AS longitude,
    COUNT(*) AS observations
FROM raw_geolocation
GROUP BY 1;
