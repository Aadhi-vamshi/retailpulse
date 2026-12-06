-- ============================================================================
-- 03_kpi_tree.sql
-- KPI tree and daily aggregates.
--
-- Revenue = Valid Orders x Items per Valid Order x Average Item Price
--         = Valid Orders x (Items / Valid Orders) x (Revenue / Items)
--
-- All ratio measures are rebuilt from additive bases, never averaged.
-- ============================================================================

CREATE OR REPLACE TABLE daily_kpi_base AS
SELECT
    date,
    SUM(orders)            AS orders,
    SUM(valid_orders)      AS valid_orders,
    SUM(cancelled_orders)  AS cancelled_orders,
    SUM(items)             AS items,
    SUM(revenue)           AS revenue,
    SUM(freight)           AS freight,
    SUM(delivery_days_sum) AS delivery_days_sum,
    SUM(delivery_count)    AS delivery_count,
    SUM(late_deliveries)   AS late_deliveries,
    SUM(review_sum)        AS review_sum,
    SUM(review_count)      AS review_count
FROM cube
GROUP BY date;

CREATE OR REPLACE TABLE daily_kpi AS
SELECT
    *,
    CASE WHEN valid_orders > 0
         THEN revenue / valid_orders END                 AS average_order_value,
    CASE WHEN valid_orders > 0
         THEN items::DOUBLE / valid_orders END           AS items_per_order,
    CASE WHEN items > 0
         THEN revenue / items END                        AS average_item_price,
    CASE WHEN orders > 0
         THEN cancelled_orders::DOUBLE / orders END      AS cancellation_rate,
    CASE WHEN delivery_count > 0
         THEN delivery_days_sum::DOUBLE / delivery_count END AS avg_delivery_days,
    CASE WHEN review_count > 0
         THEN review_sum::DOUBLE / review_count END      AS avg_review_score,
    CASE WHEN delivery_count > 0
         THEN late_deliveries::DOUBLE / delivery_count END AS late_delivery_rate
FROM daily_kpi_base;

-- New vs returning revenue contribution.
CREATE OR REPLACE TABLE daily_customer_type AS
SELECT
    date,
    customer_type,
    SUM(orders)   AS orders,
    SUM(revenue)  AS revenue,
    SUM(items)    AS items
FROM cube
GROUP BY 1, 2;

-- Referential-integrity view used by the data-quality report.
CREATE OR REPLACE VIEW v_referential_integrity AS
SELECT
    (SELECT COUNT(*) FROM stg_orders o
      LEFT JOIN stg_customers c ON o.customer_id = c.customer_id
      WHERE c.customer_id IS NULL)                    AS orders_without_customer,
    (SELECT COUNT(*) FROM stg_order_items i
      LEFT JOIN stg_orders o ON i.order_id = o.order_id
      WHERE o.order_id IS NULL)                       AS items_without_order,
    (SELECT COUNT(*) FROM stg_order_items i
      LEFT JOIN stg_products p ON i.product_id = p.product_id
      WHERE p.product_id IS NULL)                     AS items_without_product,
    (SELECT COUNT(*) FROM stg_order_items i
      LEFT JOIN stg_sellers s ON i.seller_id = s.seller_id
      WHERE s.seller_id IS NULL)                      AS items_without_seller,
    (SELECT COUNT(*) FROM stg_payments p
      LEFT JOIN stg_orders o ON p.order_id = o.order_id
      WHERE o.order_id IS NULL)                       AS payments_without_order,
    (SELECT COUNT(*) FROM stg_reviews r
      LEFT JOIN stg_orders o ON r.order_id = o.order_id
      WHERE o.order_id IS NULL)                       AS reviews_without_order;
