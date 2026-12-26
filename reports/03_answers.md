# Phase 3 — answer table

| # | question | answer | unit |
| ---: | --- | --- | --- |
| 1 | Delivered orders after cleaning, all 16 weeks | 316981 | orders |
| 2 | Net GMV by city since launch | Bengaluru 32123771.74; Mumbai 29164027.49; Gurugram 17017372.66; Hyderabad 16815852.52 | INR |
| 3 | Share of orders since launch that are night orders | 16.89 | percent |
| 4 | Average order value (GMV), night and day, since launch | day 575.3; night 475.08 | INR per order |
| 5 | On-time percent, night and day, since launch | day 66.58; night 80.31 | percent |
| 6 | Contribution margin per order, night and day, since launch | day 97.17; night -22.78 | INR per order |
| 7 | City with the most negative contribution margin per night order | Hyderabad -53.96 | INR per night order |
| 8 | Night repeat rate since launch | 85.72 | percent |
| 9 | Refund rate, night and day, since launch | day 1.81; night 2.72 | percent of GMV |
| 10 | Duplicate order rows removed | 3702 | rows |
| 11 | Raw rows with a UTC timestamp | 102224 | rows |
| 12 | Night orders per assigned user since launch, and lift | control 0.650129; free_delivery 0.746706; lift 14.85% | orders per user, and percent |

## Queries and assumptions

### 1. Delivered orders after cleaning, all 16 weeks

Unit: orders

Result:

| delivered_orders |
| --- |
| 316981 |

Assumption: Delivered, not a test, one row per order_id. Refunds and cancellations are excluded. No launch filter.

```sql
SELECT COUNT(*) AS delivered_orders
        FROM delivered
```

### 2. Net GMV by city since launch

Unit: INR

Result:

| city | net_gmv |
| --- | --- |
| Bengaluru | 32123771.74 |
| Mumbai | 29164027.49 |
| Gurugram | 17017372.66 |
| Hyderabad | 16815852.52 |

Assumption: Net GMV = delivered GMV + refund GMV. Refund GMV is already negative. City is the cleaned order city. Since launch means created_at_ist >= 2026-09-28 00:00.

```sql
SELECT
          city,
          ROUND(SUM(net_gmv), 2) AS net_gmv
        FROM delivered_with_refund
        WHERE since_launch
        GROUP BY city
        ORDER BY net_gmv DESC
```

### 3. Share of orders since launch that are night orders

Unit: percent

Result:

| night_order_share_pct |
| --- |
| 16.89 |

Assumption: Night = hour of created_at_ist in 0, 1, 2, 3. 04:00 is day.

```sql
SELECT ROUND(
          100.0 * COUNT(*) FILTER (WHERE hour_band = 'night') / COUNT(*),
          2
        ) AS night_order_share_pct
        FROM delivered
        WHERE since_launch
```

### 4. Average order value (GMV), night and day, since launch

Unit: INR per order

Result:

| hour_band | aov_gmv |
| --- | --- |
| day | 575.3 |
| night | 475.08 |

Assumption: AOV uses delivered GMV, not net of discounts or refunds.

```sql
SELECT
          hour_band,
          ROUND(SUM(gmv) / COUNT(*), 2) AS aov_gmv
        FROM delivered
        WHERE since_launch
        GROUP BY hour_band
        ORDER BY hour_band
```

### 5. On-time percent, night and day, since launch

Unit: percent

Result:

| hour_band | on_time_pct |
| --- | --- |
| day | 66.58 |
| night | 80.31 |

Assumption: On time means delivered_minutes <= promised_minutes. Delivered orders have no null minutes.

```sql
SELECT
          hour_band,
          ROUND(
            100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes)
              / COUNT(*),
            2
          ) AS on_time_pct
        FROM delivered
        WHERE since_launch
        GROUP BY hour_band
        ORDER BY hour_band
```

### 6. Contribution margin per order, night and day, since launch

Unit: INR per order

Result:

| hour_band | contribution_margin_per_order |
| --- | --- |
| day | 97.17 |
| night | -22.78 |

Assumption: Net revenue = 22% of (GMV - discount) + delivery fee, from cost_sheet.json. Refunds are not in that formula. Rider cost is by IST hour. Packaging is 7. Night store cost is 2300 for every night-enabled store on every night from 2026-09-28 through the last date in the data, including store-nights with zero orders. That total is borne by night orders only.

```sql
WITH order_margin AS (
          SELECT
            hour_band,
            net_revenue - rider_cost - packaging_cost AS margin_before_store
          FROM delivered
          WHERE since_launch
        ),
        store_cost AS (
          SELECT SUM(night_store_cost) AS night_store_cost
          FROM store_nights
        )
        SELECT
          m.hour_band,
          ROUND(
            CASE
              WHEN m.hour_band = 'night'
                THEN (SUM(m.margin_before_store) - MAX(s.night_store_cost)) / COUNT(*)
              ELSE SUM(m.margin_before_store) / COUNT(*)
            END,
            2
          ) AS contribution_margin_per_order
        FROM order_margin m
        CROSS JOIN store_cost s
        GROUP BY m.hour_band
        ORDER BY m.hour_band
```

### 7. City with the most negative contribution margin per night order

Unit: INR per night order

Result:

| city | contribution_margin_per_night_order |
| --- | --- |
| Hyderabad | -53.96 |
| Gurugram | -52.41 |
| Mumbai | -10.43 |
| Bengaluru | -2.68 |

Assumption: Same margin definition as question 6, with each city's own store-nights. Ranked ascending, so the first row is the most negative.

```sql
WITH night_orders AS (
          SELECT
            city,
            net_revenue - rider_cost - packaging_cost AS margin_before_store
          FROM delivered
          WHERE since_launch
            AND hour_band = 'night'
        ),
        store_cost AS (
          SELECT city, SUM(night_store_cost) AS night_store_cost
          FROM store_nights
          GROUP BY city
        )
        SELECT
          o.city,
          ROUND(
            (SUM(o.margin_before_store) - MAX(s.night_store_cost)) / COUNT(*),
            2
          ) AS contribution_margin_per_night_order
        FROM night_orders o
        JOIN store_cost s USING (city)
        GROUP BY o.city
        ORDER BY contribution_margin_per_night_order ASC
```

### 8. Night repeat rate since launch

Unit: percent

Result:

| night_repeat_rate_pct |
| --- |
| 85.72 |

Assumption: Denominator: customers with at least one delivered night order since launch. Numerator: those with two or more delivered night orders. Day orders do not count as the repeat.

```sql
WITH night_customers AS (
          SELECT customer_id, COUNT(*) AS night_orders
          FROM delivered
          WHERE since_launch
            AND hour_band = 'night'
          GROUP BY customer_id
        )
        SELECT ROUND(
          100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*),
          2
        ) AS night_repeat_rate_pct
        FROM night_customers
```

### 9. Refund rate, night and day, since launch

Unit: percent of GMV

Result:

| hour_band | refund_rate_pct |
| --- | --- |
| day | 1.81 |
| night | 2.72 |

Assumption: Refunded GMV is the absolute value of linked refund rows. Denominator is delivered GMV of that hour band. The band is the original order's IST band.

```sql
SELECT
          hour_band,
          ROUND(100.0 * SUM(-refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
        FROM delivered_with_refund
        WHERE since_launch
        GROUP BY hour_band
        ORDER BY hour_band
```

### 10. Duplicate order rows removed

Unit: rows

Result:

| duplicate_rows_removed |
| --- |
| 3702 |

Assumption: Extra raw rows beyond the first copy of each order_id. Counted before test orders and refunds are split out. Each duplicated id appears exactly twice.

```sql
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
        FROM raw_orders
```

### 11. Raw rows with a UTC timestamp

Unit: rows

Result:

| utc_rows |
| --- |
| 102224 |

Assumption: Counted on the raw file. Every legacy_pos value ends in Z and no app value does.

```sql
SELECT COUNT(*) AS utc_rows
        FROM raw_orders
        WHERE source_system = 'legacy_pos'
          AND ends_with(created_at, 'Z')
```

### 12. Night orders per assigned user since launch, and lift

Unit: orders per user, and percent

Result:

| experiment_group | assigned_users | night_orders | night_orders_per_assigned_user | lift_free_vs_control_pct |
| --- | --- | --- | --- | --- |
| control | 20902 | 13589 | 0.650129 | 14.85 |
| free_delivery | 21098 | 15754 | 0.746706 | 14.85 |

Assumption: Denominator is every assigned user, including users with zero orders. Numerator is cleaned delivered night orders since launch. Lift = free_delivery / control - 1.

```sql
WITH users AS (
          SELECT customer_id, experiment_group
          FROM raw_experiment
        ),
        night_orders AS (
          SELECT customer_id, COUNT(*) AS night_orders
          FROM delivered
          WHERE since_launch
            AND hour_band = 'night'
          GROUP BY customer_id
        ),
        by_group AS (
          SELECT
            u.experiment_group,
            COUNT(*) AS assigned_users,
            SUM(COALESCE(n.night_orders, 0)) AS night_orders,
            SUM(COALESCE(n.night_orders, 0)) * 1.0 / COUNT(*) AS per_user
          FROM users u
          LEFT JOIN night_orders n USING (customer_id)
          GROUP BY u.experiment_group
        )
        SELECT
          experiment_group,
          assigned_users,
          night_orders,
          ROUND(per_user, 6) AS night_orders_per_assigned_user,
          ROUND(
            100.0 * (
              (SELECT per_user FROM by_group WHERE experiment_group = 'free_delivery')
              / (SELECT per_user FROM by_group WHERE experiment_group = 'control')
              - 1
            ),
            2
          ) AS lift_free_vs_control_pct
        FROM by_group
        ORDER BY experiment_group
```

## Cross-checks

### q1_distinct

| delivered_orders |
| --- |
| 316981 |

```sql
SELECT COUNT(DISTINCT order_id) AS delivered_orders
            FROM orders_deduped
            WHERE status = 'DELIVERED' AND NOT is_test
```

### q2_total_two_ways

| net_gmv_plus | net_gmv_minus |
| --- | --- |
| 95121024.41 | 95121024.41 |

```sql
SELECT
              ROUND(SUM(gmv) + SUM(refund_gmv), 2) AS net_gmv_plus,
              ROUND(SUM(gmv) - SUM(-refund_gmv), 2) AS net_gmv_minus
            FROM delivered_with_refund
            WHERE since_launch
```

### q4_avg

| hour_band | aov_gmv |
| --- | --- |
| day | 575.3 |
| night | 475.08 |

```sql
SELECT hour_band, ROUND(AVG(gmv), 2) AS aov_gmv
            FROM delivered
            WHERE since_launch
            GROUP BY 1
            ORDER BY 1
```

### q6_pieces

| day_cm | night_margin_before_store | night_orders | night_store_cost | store_nights |
| --- | --- | --- | --- | --- |
| 97.17 | 1429286.57 | 29343 | 2097600.0 | 912 |

```sql
SELECT
              (SELECT ROUND(SUM(net_revenue - rider_cost - packaging_cost) / COUNT(*), 2)
               FROM delivered WHERE since_launch AND hour_band = 'day') AS day_cm,
              (SELECT SUM(net_revenue - rider_cost - packaging_cost)
               FROM delivered WHERE since_launch AND hour_band = 'night') AS night_margin_before_store,
              (SELECT COUNT(*) FROM delivered
               WHERE since_launch AND hour_band = 'night') AS night_orders,
              (SELECT SUM(night_store_cost) FROM store_nights) AS night_store_cost,
              (SELECT COUNT(*) FROM store_nights) AS store_nights
```

### q10_from_pairs

| duplicate_rows_removed |
| --- |
| 3702 |

```sql
SELECT COALESCE(SUM(copies - 1), 0) AS duplicate_rows_removed
            FROM (
              SELECT COUNT(*) AS copies
              FROM raw_orders
              GROUP BY order_id
              HAVING COUNT(*) > 1
            )
```

### q11_ends_z

| ends_z | app_z |
| --- | --- |
| 102224 | 0 |

```sql
SELECT
              COUNT(*) FILTER (WHERE ends_with(created_at, 'Z')) AS ends_z,
              COUNT(*) FILTER (WHERE source_system = 'app' AND ends_with(created_at, 'Z')) AS app_z
            FROM raw_orders
```

### q12_rates

| experiment_group | assigned_users | night_orders |
| --- | --- | --- |
| control | 20902 | 13589 |
| free_delivery | 21098 | 15754 |

```sql
SELECT
              e.experiment_group,
              COUNT(DISTINCT e.customer_id) AS assigned_users,
              COUNT(d.order_id) AS night_orders
            FROM raw_experiment e
            LEFT JOIN delivered d
              ON d.customer_id = e.customer_id
             AND d.since_launch
             AND d.hour_band = 'night'
            GROUP BY 1
            ORDER BY 1
```

### refund_adjusted_cm

| hour_band | cm_if_refunds_reduce_goods |
| --- | --- |
| day | 94.88 |
| night | -25.62 |

```sql
WITH night_orders AS (
              SELECT
                city,
                hour_band,
                0.22 * (gmv + refund_gmv - discount) + delivery_fee
                  - rider_cost - packaging_cost AS margin_before_store
              FROM delivered_with_refund
              WHERE since_launch
            ),
            store_cost AS (
              SELECT SUM(night_store_cost) AS night_store_cost FROM store_nights
            )
            SELECT
              n.hour_band,
              ROUND(
                CASE
                  WHEN n.hour_band = 'night'
                    THEN (SUM(n.margin_before_store) - MAX(s.night_store_cost)) / COUNT(*)
                  ELSE SUM(n.margin_before_store) / COUNT(*)
                END,
                2
              ) AS cm_if_refunds_reduce_goods
            FROM night_orders n
            CROSS JOIN store_cost s
            GROUP BY n.hour_band
            ORDER BY n.hour_band
```

### fee_treatment

| experiment_group | hour_band | orders | fee_zero |
| --- | --- | --- | --- |
| control | day | 71512 | 0 |
| control | night | 13589 | 0 |
| free_delivery | day | 72871 | 0 |
| free_delivery | night | 15754 | 15754 |

```sql
SELECT
              e.experiment_group,
              d.hour_band,
              COUNT(*) AS orders,
              COUNT(*) FILTER (WHERE d.delivery_fee = 0) AS fee_zero
            FROM delivered d
            JOIN raw_experiment e USING (customer_id)
            WHERE d.since_launch
            GROUP BY 1, 2
            ORDER BY 1, 2
```
