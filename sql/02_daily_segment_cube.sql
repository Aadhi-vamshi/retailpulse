-- ============================================================================
-- 02_daily_segment_cube.sql
-- Order-level analytical fact table and the daily segment cube.
--
-- Grain: one row per order in order_fact. Every order is assigned exactly one
-- primary category, one primary payment type and one primary seller (largest
-- revenue contribution, deterministic tie-break). This guarantees the cube is
-- fully additive and prevents item/payment join fan-out from inflating revenue.
--
-- Cube grain:
--   Date x Customer State x Product Category x Payment Type x Customer Type
-- ============================================================================

CREATE OR REPLACE TABLE order_fact AS
WITH item_rollup AS (
    SELECT
        order_id,
        COUNT(*)          AS items,
        SUM(price)        AS item_revenue,
        SUM(freight_value) AS freight_value
    FROM stg_order_items
    GROUP BY order_id
),
item_category AS (
    SELECT
        oi.order_id,
        COALESCE(p.product_category, 'unknown') AS product_category,
        SUM(oi.price) AS category_revenue
    FROM stg_order_items oi
    LEFT JOIN stg_products p ON oi.product_id = p.product_id
    GROUP BY 1, 2
),
ranked_category AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY category_revenue DESC, product_category
        ) AS rn
    FROM item_category
),
primary_category AS (
    SELECT order_id, product_category FROM ranked_category WHERE rn = 1
),
ranked_seller AS (
    SELECT
        oi.order_id,
        oi.seller_id,
        SUM(oi.price) AS seller_revenue,
        ROW_NUMBER() OVER (
            PARTITION BY oi.order_id
            ORDER BY SUM(oi.price) DESC, oi.seller_id
        ) AS rn
    FROM stg_order_items oi
    GROUP BY 1, 2
),
primary_seller AS (
    SELECT order_id, seller_id FROM ranked_seller WHERE rn = 1
),
ranked_payment AS (
    SELECT
        order_id,
        payment_type,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY payment_value DESC, payment_type
        ) AS rn
    FROM stg_payments
),
primary_payment AS (
    SELECT order_id, payment_type FROM ranked_payment WHERE rn = 1
),
ranked_review AS (
    SELECT
        order_id,
        review_score,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY review_created_at DESC NULLS LAST, review_id
        ) AS rn
    FROM stg_reviews
),
primary_review AS (
    SELECT order_id, review_score FROM ranked_review WHERE rn = 1
),
customer_history AS (
    -- A cancelled or unavailable order must not make a customer look returning.
    -- Define the first purchase from valid orders only.
    SELECT
        c.customer_unique_id,
        MIN(o.purchase_date) AS first_valid_purchase_date
    FROM stg_orders o
    JOIN stg_customers c ON o.customer_id = c.customer_id
    WHERE o.is_valid = 1
    GROUP BY 1
)
SELECT
    o.order_id,
    o.purchase_date,
    DATE_TRUNC('month', o.purchase_date)::DATE AS purchase_month,
    c.customer_state,
    COALESCE(pc.product_category, 'unknown') AS product_category,
    COALESCE(pp.payment_type, 'not_defined') AS payment_type,
    CASE
        WHEN o.is_valid <> 1 THEN 'not_applicable'
        WHEN ch.first_valid_purchase_date = o.purchase_date THEN 'new'
        ELSE 'returning'
    END AS customer_type,
    CASE WHEN o.is_valid = 1 THEN COALESCE(ir.items, 0) ELSE 0 END AS items,
    CASE WHEN o.is_valid = 1 THEN COALESCE(ir.item_revenue, 0) ELSE 0 END AS revenue,
    CASE WHEN o.is_valid = 1 THEN COALESCE(ir.freight_value, 0) ELSE 0 END AS freight,
    o.order_status,
    o.is_valid AS valid_order,
    o.is_cancelled AS cancelled,
    ps.seller_id AS primary_seller_id,
    s.seller_state,
    CASE
        WHEN o.delivered_at IS NOT NULL
        THEN DATE_DIFF('day', o.purchased_at, o.delivered_at)
    END AS delivery_days,
    CASE
        WHEN o.delivered_at IS NOT NULL AND o.delivered_at > o.estimated_at THEN 1
        ELSE 0
    END AS late_delivery,
    pr.review_score
FROM stg_orders o
JOIN stg_customers c ON o.customer_id = c.customer_id
LEFT JOIN item_rollup ir      ON o.order_id = ir.order_id
LEFT JOIN primary_category pc ON o.order_id = pc.order_id
LEFT JOIN primary_payment pp  ON o.order_id = pp.order_id
LEFT JOIN primary_seller ps   ON o.order_id = ps.order_id
LEFT JOIN stg_sellers s       ON ps.seller_id = s.seller_id
LEFT JOIN primary_review pr   ON o.order_id = pr.order_id
LEFT JOIN customer_history ch ON c.customer_unique_id = ch.customer_unique_id
WHERE o.purchase_date BETWEEN DATE '2017-01-01' AND DATE '2018-08-31';

-- ---------------------------------------------------------------------------
-- Additive cube. All base measures are sums and can be re-aggregated safely.
CREATE OR REPLACE TABLE cube_base AS
SELECT
    purchase_date                        AS date,
    customer_state,
    product_category,
    payment_type,
    customer_type,
    COUNT(*)                             AS orders,
    SUM(valid_order)                     AS valid_orders,
    SUM(cancelled)                       AS cancelled_orders,
    SUM(items)                           AS items,
    SUM(revenue)                         AS revenue,
    SUM(freight)                         AS freight,
    SUM(delivery_days)                   AS delivery_days_sum,
    COUNT(delivery_days)                 AS delivery_count,
    SUM(late_delivery)                   AS late_deliveries,
    SUM(review_score)                    AS review_sum,
    COUNT(review_score)                  AS review_count
FROM order_fact
GROUP BY 1, 2, 3, 4, 5;

-- Derived ratio measures are computed from the additive bases so they remain
-- correct when the cube is sliced by the application.
CREATE OR REPLACE TABLE cube AS
SELECT
    *,
    CASE WHEN valid_orders > 0
         THEN revenue / valid_orders END            AS average_order_value,
    CASE WHEN orders > 0
         THEN cancelled_orders::DOUBLE / orders END AS cancellation_rate,
    CASE WHEN delivery_count > 0
         THEN delivery_days_sum::DOUBLE / delivery_count END AS avg_delivery_days,
    CASE WHEN review_count > 0
         THEN review_sum::DOUBLE / review_count END AS avg_review_score
FROM cube_base;
