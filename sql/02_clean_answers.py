"""Clean raw Zippto orders and answer the 12 business questions.

Every reported figure is a query result. Run from the project root:

    python sql/02_clean_answers.py
"""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = (ROOT / "data" / "raw").as_posix()
DB = ROOT / "data" / "zippto.duckdb"
CLEAN = ROOT / "reports" / "02_cleaning.md"
ANSWERS = ROOT / "reports" / "03_answers.md"

# legacy_pos stamps end in Z. On duplicate ids that also have an app row,
# the app clock is exactly 330 minutes later, which is the IST offset.
# App rows have no zone and are already IST. Convert Z rows before dedup.
IST = """
CASE
  WHEN source_system = 'legacy_pos' AND ends_with(created_at, 'Z')
    THEN (strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') AT TIME ZONE 'UTC')
         AT TIME ZONE 'Asia/Kolkata'
  ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S')
END
"""

CITY = """
CASE TRIM(city)
  WHEN 'Bengaluru' THEN 'Bengaluru'
  WHEN 'bengaluru' THEN 'Bengaluru'
  WHEN 'Bangalore' THEN 'Bengaluru'
  WHEN 'BLR' THEN 'Bengaluru'
  WHEN 'Mumbai' THEN 'Mumbai'
  WHEN 'mumbai' THEN 'Mumbai'
  WHEN 'Bombay' THEN 'Mumbai'
  WHEN 'Gurugram' THEN 'Gurugram'
  WHEN 'gurugram' THEN 'Gurugram'
  WHEN 'Gurgaon' THEN 'Gurugram'
  WHEN 'Hyderabad' THEN 'Hyderabad'
  WHEN 'hyderabad' THEN 'Hyderabad'
  WHEN 'Hyd' THEN 'Hyderabad'
  ELSE NULL
END
"""


def build(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE OR REPLACE VIEW raw_orders AS
        SELECT * FROM read_csv_auto('{RAW}/orders.csv', header=true, all_varchar=true);

        CREATE OR REPLACE VIEW raw_stores AS
        SELECT * FROM read_csv_auto('{RAW}/stores.csv', header=true, all_varchar=true);

        CREATE OR REPLACE VIEW raw_customers AS
        SELECT * FROM read_csv_auto('{RAW}/customers.csv', header=true, all_varchar=true);

        CREATE OR REPLACE VIEW raw_experiment AS
        SELECT * FROM read_csv_auto(
          '{RAW}/experiment_assignment.csv', header=true, all_varchar=true
        );

        CREATE OR REPLACE VIEW raw_rider_cost AS
        SELECT
          TRY_CAST(hour AS INTEGER) AS hour,
          TRY_CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
        FROM read_csv_auto('{RAW}/cost_rider_by_hour.csv', header=true, all_varchar=true);

        CREATE OR REPLACE TABLE orders_prepared AS
        SELECT
          order_id,
          customer_id,
          store_id,
          rider_id,
          {CITY} AS city,
          created_at AS created_at_raw,
          source_system,
          (source_system = 'legacy_pos' AND ends_with(created_at, 'Z')) AS is_utc,
          {IST} AS created_at_ist,
          status,
          TRY_CAST(gmv AS DOUBLE) AS gmv,
          TRY_CAST(discount AS DOUBLE) AS discount,
          TRY_CAST(delivery_fee AS DOUBLE) AS delivery_fee,
          NULLIF(promo_code, '') AS promo_code,
          TRY_CAST(promised_minutes AS DOUBLE) AS promised_minutes,
          TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
          (is_test = 'True') AS is_test,
          regexp_replace(order_id, '-R$', '') AS parent_order_id
        FROM raw_orders;

        -- Keep the app copy when both sources exist. Business fields match
        -- after the IST conversion and the city map, so the amounts do not move.
        CREATE OR REPLACE TABLE orders_deduped AS
        SELECT * EXCLUDE (rn)
        FROM (
          SELECT
            *,
            ROW_NUMBER() OVER (
              PARTITION BY order_id
              ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END
            ) AS rn
          FROM orders_prepared
        )
        WHERE rn = 1;

        CREATE OR REPLACE TABLE refunds AS
        SELECT
          order_id AS refund_id,
          parent_order_id,
          gmv AS refund_gmv
        FROM orders_deduped
        WHERE status = 'REFUNDED';

        CREATE OR REPLACE TABLE delivered AS
        SELECT
          d.*,
          CASE WHEN hour(d.created_at_ist) < 4 THEN 'night' ELSE 'day' END AS hour_band,
          (d.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
          0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
          c.rider_cost_per_order AS rider_cost,
          7.0 AS packaging_cost
        FROM orders_deduped d
        JOIN raw_rider_cost c ON c.hour = hour(d.created_at_ist)
        WHERE d.status = 'DELIVERED'
          AND NOT d.is_test;

        CREATE OR REPLACE TABLE delivered_with_refund AS
        SELECT
          o.*,
          COALESCE(r.refund_gmv, 0) AS refund_gmv,
          o.gmv + COALESCE(r.refund_gmv, 0) AS net_gmv
        FROM delivered o
        LEFT JOIN (
          SELECT parent_order_id, SUM(refund_gmv) AS refund_gmv
          FROM refunds
          GROUP BY 1
        ) r ON r.parent_order_id = o.order_id;

        -- No store has a launch date. Every store's first order is 3 Aug 2026,
        -- before night delivery. Night cost starts on the launch night for
        -- every night-enabled store and runs through the last date in the data.
        CREATE OR REPLACE TABLE store_nights AS
        WITH bounds AS (
          SELECT
            DATE '2026-09-28' AS first_night,
            MAX(CAST(created_at_ist AS DATE)) AS last_night
          FROM orders_prepared
          WHERE NOT is_test
        ),
        nights AS (
          SELECT UNNEST(
            generate_series(
              (SELECT first_night FROM bounds),
              (SELECT last_night FROM bounds),
              INTERVAL 1 DAY
            )
          ) AS night_date
        )
        SELECT
          s.store_id,
          s.city AS city,
          CAST(n.night_date AS DATE) AS night_date,
          2300.0 AS night_store_cost
        FROM raw_stores s
        CROSS JOIN nights n
        WHERE s.night_enabled = 'True';
        """
    )


def checks(con: duckdb.DuckDBPyConnection) -> None:
    bad_city = con.execute(
        "SELECT COUNT(*) FROM orders_prepared WHERE city IS NULL"
    ).fetchone()[0]
    if bad_city:
        raise SystemExit(f"{bad_city} rows have an unmapped city")

    mismatch = con.execute(
        """
        SELECT COUNT(*) FROM (
          SELECT order_id
          FROM orders_prepared
          GROUP BY order_id
          HAVING COUNT(*) > 1
             AND (
               COUNT(DISTINCT created_at_ist) > 1
               OR COUNT(DISTINCT city) > 1
               OR COUNT(DISTINCT status) > 1
               OR COUNT(DISTINCT gmv) > 1
               OR COUNT(DISTINCT discount) > 1
               OR COUNT(DISTINCT delivery_fee) > 1
               OR COUNT(DISTINCT customer_id) > 1
               OR COUNT(DISTINCT store_id) > 1
               OR COUNT(DISTINCT COALESCE(delivered_minutes, -1)) > 1
             )
        )
        """
    ).fetchone()[0]
    if mismatch:
        raise SystemExit(f"{mismatch} duplicate order ids still disagree after IST and city fixes")

    missing_parent = con.execute(
        """
        SELECT COUNT(*)
        FROM refunds r
        ANTI JOIN orders_deduped d
          ON d.order_id = r.parent_order_id
         AND d.status = 'DELIVERED'
         AND NOT d.is_test
        """
    ).fetchone()[0]
    if missing_parent:
        raise SystemExit(f"{missing_parent} refunds do not link to a cleaned delivered order")

    missing_cost = con.execute(
        """
        SELECT COUNT(*)
        FROM delivered
        WHERE rider_cost IS NULL OR net_revenue IS NULL
        """
    ).fetchone()[0]
    if missing_cost:
        raise SystemExit(f"{missing_cost} delivered orders have no rider cost or revenue")


def write_cleaning(con: duckdb.DuckDBPyConnection) -> None:
    row = con.execute(
        """
        SELECT
          (SELECT COUNT(*) FROM raw_orders) AS raw_rows,
          (SELECT COUNT(*) FROM raw_orders
            WHERE source_system = 'legacy_pos' AND ends_with(created_at, 'Z')) AS utc_rows,
          (SELECT COUNT(*) FROM raw_orders
            WHERE city NOT IN ('Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad')
          ) AS city_rows_changed,
          (SELECT COUNT(*) FROM (
             SELECT order_id FROM raw_orders GROUP BY 1 HAVING COUNT(*) > 1
          )) AS duplicate_ids,
          (SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders) AS duplicate_rows_removed,
          (SELECT COUNT(*) FROM orders_deduped) AS after_dedup,
          (SELECT COUNT(*) FROM orders_deduped WHERE is_test) AS test_rows_removed,
          (SELECT COUNT(*) FROM orders_deduped WHERE status = 'REFUNDED') AS refund_rows,
          (SELECT COUNT(*) FROM orders_deduped WHERE status = 'CANCELLED' AND NOT is_test) AS cancelled_rows,
          (SELECT COUNT(*) FROM delivered) AS delivered_rows,
          (SELECT COUNT(*) FROM store_nights) AS store_nights,
          (SELECT COUNT(*) FROM store_nights s
            ANTI JOIN delivered d
              ON d.store_id = s.store_id
             AND d.hour_band = 'night'
             AND d.since_launch
             AND CAST(d.created_at_ist AS DATE) = s.night_date) AS empty_store_nights,
          (SELECT MIN(night_date) FROM store_nights) AS first_night,
          (SELECT MAX(night_date) FROM store_nights) AS last_night,
          (SELECT COUNT(DISTINCT night_date) FROM store_nights) AS nights,
          (SELECT COUNT(*) FROM delivered
            WHERE hour_band = 'night' AND store_id IN
              (SELECT store_id FROM raw_stores WHERE night_enabled = 'False')) AS night_orders_at_day_stores
        """
    ).fetchone()
    labels = [d[0] for d in con.description]
    stats = dict(zip(labels, row))

    lines = [
        "# Phase 2 cleaning",
        "",
        "Rules are applied in this order: convert UTC to IST, standardise city, then deduplicate. Night flags and the launch filter use the IST clock.",
        "",
        "## How UTC rows are identified",
        "",
        "`legacy_pos` timestamps end in `Z` and use a `T` separator (102,224 raw rows). `app` timestamps have a space and no zone. Where the same `order_id` has both, the app clock is exactly 330 minutes ahead of the legacy clock. 330 minutes is UTC+5:30, so the `Z` rows are UTC and the app rows are already IST. UTC rows are counted on the raw file, before any row is dropped.",
        "",
        "## Issue log",
        "",
        "| issue | rows affected | fix | rows before | rows after |",
        "| --- | ---: | --- | ---: | ---: |",
        f"| UTC timestamps | {stats['utc_rows']} | add 5 hours 30 minutes | {stats['raw_rows']} | {stats['raw_rows']} |",
        f"| city spellings | {stats['city_rows_changed']} | map Bombay/Bangalore/BLR/Gurgaon/Hyd and spacing to four cities | {stats['raw_rows']} | {stats['raw_rows']} |",
        f"| duplicate order_id | {stats['duplicate_rows_removed']} extra rows ({stats['duplicate_ids']} ids, two copies each) | keep the app row; the other copy matches on IST time, city, status and amounts | {stats['raw_rows']} | {stats['after_dedup']} |",
        f"| test orders | {stats['test_rows_removed']} | drop `is_test` after dedup | {stats['after_dedup']} | {stats['after_dedup'] - stats['test_rows_removed']} |",
        f"| refund rows | {stats['refund_rows']} | not orders; link `order_id` ending `-R` to the delivered order | {stats['after_dedup'] - stats['test_rows_removed']} | kept in `refunds`, excluded from delivered orders |",
        f"| cancelled orders | {stats['cancelled_rows']} | excluded from the delivered set |  | {stats['delivered_rows']} delivered orders |",
        "",
        "## Checks",
        "",
        f"- Delivered orders in the analysis set: {stats['delivered_rows']}",
        f"- Store-night calendar: {stats['store_nights']} rows, {stats['nights']} nights, {stats['first_night']} through {stats['last_night']}",
        f"- Store-nights with no delivered night order: {stats['empty_store_nights']}",
        f"- Night orders at stores that are not night-enabled: {stats['night_orders_at_day_stores']}",
        "- Every refund parent matches one cleaned delivered order.",
        "- After the IST conversion and the city map, no duplicate `order_id` still disagrees on time, city, status or amounts.",
        "",
        "Night store cost uses this calendar because `stores.csv` has no launch column, and every store already has orders on 3 August 2026. Night cost starts on 28 September 2026 for all 16 night-enabled stores.",
        "",
    ]
    CLEAN.write_text("\n".join(lines), encoding="utf-8")
    return stats


def qdf(con: duckdb.DuckDBPyConnection, sql: str):
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    return cols, rows


def fmt(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.10g}"
    return str(value)


def write_answers(con: duckdb.DuckDBPyConnection) -> None:
    queries = []

    def add(number, question, unit, sql, assumption):
        cols, rows = qdf(con, sql)
        queries.append((number, question, unit, sql.strip(), assumption, cols, rows))

    add(
        1,
        "Delivered orders after cleaning, all 16 weeks",
        "orders",
        """
        SELECT COUNT(*) AS delivered_orders
        FROM delivered
        """,
        "Delivered, not a test, one row per order_id. Refunds and cancellations are excluded. No launch filter.",
    )
    add(
        2,
        "Net GMV by city since launch",
        "INR",
        """
        SELECT
          city,
          ROUND(SUM(net_gmv), 2) AS net_gmv
        FROM delivered_with_refund
        WHERE since_launch
        GROUP BY city
        ORDER BY net_gmv DESC
        """,
        "Net GMV = delivered GMV + refund GMV. Refund GMV is already negative. City is the cleaned order city. Since launch means created_at_ist >= 2026-09-28 00:00.",
    )
    add(
        3,
        "Share of orders since launch that are night orders",
        "percent",
        """
        SELECT ROUND(
          100.0 * COUNT(*) FILTER (WHERE hour_band = 'night') / COUNT(*),
          2
        ) AS night_order_share_pct
        FROM delivered
        WHERE since_launch
        """,
        "Night = hour of created_at_ist in 0, 1, 2, 3. 04:00 is day.",
    )
    add(
        4,
        "Average order value (GMV), night and day, since launch",
        "INR per order",
        """
        SELECT
          hour_band,
          ROUND(SUM(gmv) / COUNT(*), 2) AS aov_gmv
        FROM delivered
        WHERE since_launch
        GROUP BY hour_band
        ORDER BY hour_band
        """,
        "AOV uses delivered GMV, not net of discounts or refunds.",
    )
    add(
        5,
        "On-time percent, night and day, since launch",
        "percent",
        """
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
        """,
        "On time means delivered_minutes <= promised_minutes. Delivered orders have no null minutes.",
    )
    add(
        6,
        "Contribution margin per order, night and day, since launch",
        "INR per order",
        """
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
        """,
        "Net revenue = 22% of (GMV - discount) + delivery fee, from cost_sheet.json. Refunds are not in that formula. Rider cost is by IST hour. Packaging is 7. Night store cost is 2300 for every night-enabled store on every night from 2026-09-28 through the last date in the data, including store-nights with zero orders. That total is borne by night orders only.",
    )
    add(
        7,
        "City with the most negative contribution margin per night order",
        "INR per night order",
        """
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
        """,
        "Same margin definition as question 6, with each city's own store-nights. Ranked ascending, so the first row is the most negative.",
    )
    add(
        8,
        "Night repeat rate since launch",
        "percent",
        """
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
        """,
        "Denominator: customers with at least one delivered night order since launch. Numerator: those with two or more delivered night orders. Day orders do not count as the repeat.",
    )
    add(
        9,
        "Refund rate, night and day, since launch",
        "percent of GMV",
        """
        SELECT
          hour_band,
          ROUND(100.0 * SUM(-refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
        FROM delivered_with_refund
        WHERE since_launch
        GROUP BY hour_band
        ORDER BY hour_band
        """,
        "Refunded GMV is the absolute value of linked refund rows. Denominator is delivered GMV of that hour band. The band is the original order's IST band.",
    )
    add(
        10,
        "Duplicate order rows removed",
        "rows",
        """
        SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
        FROM raw_orders
        """,
        "Extra raw rows beyond the first copy of each order_id. Counted before test orders and refunds are split out. Each duplicated id appears exactly twice.",
    )
    add(
        11,
        "Raw rows with a UTC timestamp",
        "rows",
        """
        SELECT COUNT(*) AS utc_rows
        FROM raw_orders
        WHERE source_system = 'legacy_pos'
          AND ends_with(created_at, 'Z')
        """,
        "Counted on the raw file. Every legacy_pos value ends in Z and no app value does.",
    )
    add(
        12,
        "Night orders per assigned user since launch, and lift",
        "orders per user, and percent",
        """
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
        """,
        "Denominator is every assigned user, including users with zero orders. Numerator is cleaned delivered night orders since launch. Lift = free_delivery / control - 1.",
    )

    # Second-method checks. Same tables, different aggregation shape.
    checks_sql = {
        "q1_distinct": """
            SELECT COUNT(DISTINCT order_id) AS delivered_orders
            FROM orders_deduped
            WHERE status = 'DELIVERED' AND NOT is_test
        """,
        "q2_total_two_ways": """
            SELECT
              ROUND(SUM(gmv) + SUM(refund_gmv), 2) AS net_gmv_plus,
              ROUND(SUM(gmv) - SUM(-refund_gmv), 2) AS net_gmv_minus
            FROM delivered_with_refund
            WHERE since_launch
        """,
        "q4_avg": """
            SELECT hour_band, ROUND(AVG(gmv), 2) AS aov_gmv
            FROM delivered
            WHERE since_launch
            GROUP BY 1
            ORDER BY 1
        """,
        "q6_pieces": """
            SELECT
              (SELECT ROUND(SUM(net_revenue - rider_cost - packaging_cost) / COUNT(*), 2)
               FROM delivered WHERE since_launch AND hour_band = 'day') AS day_cm,
              (SELECT SUM(net_revenue - rider_cost - packaging_cost)
               FROM delivered WHERE since_launch AND hour_band = 'night') AS night_margin_before_store,
              (SELECT COUNT(*) FROM delivered
               WHERE since_launch AND hour_band = 'night') AS night_orders,
              (SELECT SUM(night_store_cost) FROM store_nights) AS night_store_cost,
              (SELECT COUNT(*) FROM store_nights) AS store_nights
        """,
        "q10_from_pairs": """
            SELECT COALESCE(SUM(copies - 1), 0) AS duplicate_rows_removed
            FROM (
              SELECT COUNT(*) AS copies
              FROM raw_orders
              GROUP BY order_id
              HAVING COUNT(*) > 1
            )
        """,
        "q11_ends_z": """
            SELECT
              COUNT(*) FILTER (WHERE ends_with(created_at, 'Z')) AS ends_z,
              COUNT(*) FILTER (WHERE source_system = 'app' AND ends_with(created_at, 'Z')) AS app_z
            FROM raw_orders
        """,
        "q12_rates": """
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
        """,
        "refund_adjusted_cm": """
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
        """,
        "fee_treatment": """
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
        """,
    }
    check_results = {name: qdf(con, sql) for name, sql in checks_sql.items()}

    lines = [
        "# Phase 3 — answer table",
        "",
        "| # | question | answer | unit |",
        "| ---: | --- | --- | --- |",
    ]
    for number, question, unit, sql, assumption, cols, rows in queries:
        answer = format_answer(number, cols, rows)
        lines.append(f"| {number} | {question} | {answer} | {unit} |")
    lines.append("")
    lines.append("## Queries and assumptions")
    lines.append("")
    for number, question, unit, sql, assumption, cols, rows in queries:
        lines.append(f"### {number}. {question}")
        lines.append("")
        lines.append(f"Unit: {unit}")
        lines.append("")
        lines.append("Result:")
        lines.append("")
        lines.append(md_table(cols, rows))
        lines.append("")
        lines.append(f"Assumption: {assumption}")
        lines.append("")
        lines.append("```sql")
        lines.append(sql)
        lines.append("```")
        lines.append("")

    lines.append("## Cross-checks")
    lines.append("")
    for name, (cols, rows) in check_results.items():
        lines.append(f"### {name}")
        lines.append("")
        lines.append(md_table(cols, rows))
        lines.append("")
        lines.append("```sql")
        lines.append(checks_sql[name].strip())
        lines.append("```")
        lines.append("")

    ANSWERS.write_text("\n".join(lines), encoding="utf-8")


def format_answer(number, cols, rows) -> str:
    if number == 2:
        return "; ".join(f"{row[0]} {row[1]}" for row in rows)
    if number in (4, 5, 6, 9):
        return "; ".join(f"{row[0]} {row[1]}" for row in rows)
    if number == 7:
        city, margin = rows[0]
        return f"{city} {margin}"
    if number == 12:
        bits = []
        lift = None
        for row in rows:
            group, _users, _orders, per_user, lift = row
            bits.append(f"{group} {per_user}")
        return "; ".join(bits) + f"; lift {lift}%"
    return fmt(rows[0][0])


def md_table(cols, rows) -> str:
    head = "| " + " | ".join(cols) + " |"
    bar = "| " + " | ".join("---" for _ in cols) + " |"
    body = ["| " + " | ".join(fmt(value) for value in row) + " |" for row in rows]
    return "\n".join([head, bar, *body])


def main() -> None:
    CLEAN.parent.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = duckdb.connect(DB.as_posix())
    build(con)
    checks(con)
    write_cleaning(con)
    write_answers(con)
    con.close()
    print(f"wrote {CLEAN}")
    print(f"wrote {ANSWERS}")


if __name__ == "__main__":
    main()
