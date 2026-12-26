"""Phase 1: profile raw Zippto files. No cleaning."""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "reports" / "01_profile.md"

TABLES = {
    "orders": "orders.csv",
    "customers": "customers.csv",
    "experiment_assignment": "experiment_assignment.csv",
    "stores": "stores.csv",
    "riders": "riders.csv",
    "cost_rider_by_hour": "cost_rider_by_hour.csv",
}


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    lines: list[str] = ["# Phase 1 profile — raw data", ""]

    for name, filename in TABLES.items():
        path = (RAW / filename).as_posix()
        con.execute(
            f"CREATE OR REPLACE VIEW {name} AS "
            f"SELECT * FROM read_csv_auto('{path}', header=true, all_varchar=true)"
        )

    lines.append("## Row counts")
    lines.append("")
    lines.append("| table | rows |")
    lines.append("| --- | ---: |")
    for name in TABLES:
        n = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        lines.append(f"| {name} | {n} |")
    lines.append("")

    lines.append("## Schema (all columns read as text)")
    lines.append("")
    for name in TABLES:
        lines.append(f"### {name}")
        lines.append("")
        lines.append("| column | duckdb type |")
        lines.append("| --- | --- |")
        for row in con.execute(f"DESCRIBE {name}").fetchall():
            lines.append(f"| {row[0]} | {row[1]} |")
        lines.append("")

    lines.append("## Nulls and blanks")
    lines.append("")
    lines.append("| table | column | nulls | blanks |")
    lines.append("| --- | --- | ---: | ---: |")
    for name in TABLES:
        cols = [r[0] for r in con.execute(f"DESCRIBE {name}").fetchall()]
        for col in cols:
            nulls, blanks = con.execute(
                f"""
                SELECT
                    COUNT(*) FILTER (WHERE {col} IS NULL),
                    COUNT(*) FILTER (WHERE {col} IS NOT NULL AND TRIM({col}) = '')
                FROM {name}
                """
            ).fetchone()
            if nulls or blanks:
                lines.append(f"| {name} | {col} | {nulls} | {blanks} |")
    lines.append("")

    lines.append("## Keys")
    lines.append("")
    key_sql = """
        SELECT 'orders' AS table_name, 'order_id' AS key_col,
               COUNT(*) AS rows, COUNT(DISTINCT order_id) AS distinct_keys
        FROM orders
        UNION ALL
        SELECT 'customers', 'customer_id', COUNT(*), COUNT(DISTINCT customer_id)
        FROM customers
        UNION ALL
        SELECT 'experiment_assignment', 'customer_id', COUNT(*), COUNT(DISTINCT customer_id)
        FROM experiment_assignment
        UNION ALL
        SELECT 'stores', 'store_id', COUNT(*), COUNT(DISTINCT store_id)
        FROM stores
        UNION ALL
        SELECT 'riders', 'rider_id', COUNT(*), COUNT(DISTINCT rider_id)
        FROM riders
        UNION ALL
        SELECT 'cost_rider_by_hour', 'hour', COUNT(*), COUNT(DISTINCT hour)
        FROM cost_rider_by_hour
    """
    lines.append("| table | key | rows | distinct keys |")
    lines.append("| --- | --- | ---: | ---: |")
    for row in con.execute(key_sql).fetchall():
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} |")
    lines.append("")

    dup_sql = """
        SELECT order_id, COUNT(*) AS n
        FROM orders
        GROUP BY 1
        HAVING COUNT(*) > 1
    """
    dup_orders, dup_extra = con.execute(
        f"SELECT COUNT(*), COALESCE(SUM(n - 1), 0) FROM ({dup_sql})"
    ).fetchone()
    lines.append(
        f"Order ids that appear more than once: **{dup_orders}**. "
        f"Extra rows beyond the first copy: **{dup_extra}**."
    )
    lines.append("")

    lines.append("## Orders: value counts")
    lines.append("")
    for col in ["status", "source_system", "is_test", "city"]:
        lines.append(f"### orders.{col}")
        lines.append("")
        lines.append("| value | rows |")
        lines.append("| --- | ---: |")
        for value, n in con.execute(
            f"""
            SELECT COALESCE({col}, '<null>'), COUNT(*)
            FROM orders
            GROUP BY 1
            ORDER BY 2 DESC
            """
        ).fetchall():
            shown = str(value).replace("|", "\\|")
            lines.append(f"| `{shown}` | {n} |")
        lines.append("")

    lines.append("## Timestamp shape")
    lines.append("")
    lines.append("| source_system | rows | ends with Z | has T | has space | min created_at | max created_at |")
    lines.append("| --- | ---: | ---: | ---: | ---: | --- | --- |")
    for row in con.execute(
        """
        SELECT
            source_system,
            COUNT(*),
            COUNT(*) FILTER (WHERE created_at LIKE '%Z'),
            COUNT(*) FILTER (WHERE created_at LIKE '%T%'),
            COUNT(*) FILTER (WHERE created_at LIKE '% %'),
            MIN(created_at),
            MAX(created_at)
        FROM orders
        GROUP BY 1
        ORDER BY 1
        """
    ).fetchall():
        lines.append(
            f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]} | {row[5]} | {row[6]} |"
        )
    lines.append("")

    lines.append("## Numeric-looking fields (still text)")
    lines.append("")
    lines.append("| check | rows |")
    lines.append("| --- | ---: |")
    checks = [
        ("gmv not numeric", "TRY_CAST(gmv AS DOUBLE) IS NULL"),
        ("gmv < 0", "TRY_CAST(gmv AS DOUBLE) < 0"),
        ("gmv = 0", "TRY_CAST(gmv AS DOUBLE) = 0"),
        ("discount not numeric", "TRY_CAST(discount AS DOUBLE) IS NULL"),
        ("discount < 0", "TRY_CAST(discount AS DOUBLE) < 0"),
        ("delivery_fee not numeric", "TRY_CAST(delivery_fee AS DOUBLE) IS NULL"),
        ("delivery_fee < 0", "TRY_CAST(delivery_fee AS DOUBLE) < 0"),
        ("promised_minutes not numeric", "TRY_CAST(promised_minutes AS DOUBLE) IS NULL"),
        ("delivered_minutes blank or null", "delivered_minutes IS NULL OR TRIM(delivered_minutes) = ''"),
        ("delivered_minutes not numeric", "TRIM(delivered_minutes) <> '' AND TRY_CAST(delivered_minutes AS DOUBLE) IS NULL"),
        ("promo_code blank", "promo_code IS NULL OR TRIM(promo_code) = ''"),
    ]
    for label, predicate in checks:
        n = con.execute(f"SELECT COUNT(*) FROM orders WHERE {predicate}").fetchone()[0]
        lines.append(f"| {label} | {n} |")
    lines.append("")

    lines.append("### status vs sign of gmv")
    lines.append("")
    lines.append("| status | gmv sign | rows |")
    lines.append("| --- | --- | ---: |")
    for row in con.execute(
        """
        SELECT
            status,
            CASE
                WHEN TRY_CAST(gmv AS DOUBLE) < 0 THEN 'negative'
                WHEN TRY_CAST(gmv AS DOUBLE) = 0 THEN 'zero'
                WHEN TRY_CAST(gmv AS DOUBLE) > 0 THEN 'positive'
                ELSE 'not numeric'
            END,
            COUNT(*)
        FROM orders
        GROUP BY 1, 2
        ORDER BY 1, 2
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} |")
    lines.append("")

    lines.append("## Orphan keys")
    lines.append("")
    orphan_sql = """
        SELECT 'order customer not in customers' AS check_name, COUNT(*) AS n
        FROM orders o
        LEFT JOIN customers c ON o.customer_id = c.customer_id
        WHERE c.customer_id IS NULL
        UNION ALL
        SELECT 'order store not in stores', COUNT(*)
        FROM orders o
        LEFT JOIN stores s ON o.store_id = s.store_id
        WHERE s.store_id IS NULL
        UNION ALL
        SELECT 'order rider not in riders', COUNT(*)
        FROM orders o
        LEFT JOIN riders r ON o.rider_id = r.rider_id
        WHERE r.rider_id IS NULL
        UNION ALL
        SELECT 'customer not in experiment', COUNT(*)
        FROM customers c
        LEFT JOIN experiment_assignment e ON c.customer_id = e.customer_id
        WHERE e.customer_id IS NULL
        UNION ALL
        SELECT 'experiment customer not in customers', COUNT(*)
        FROM experiment_assignment e
        LEFT JOIN customers c ON e.customer_id = c.customer_id
        WHERE c.customer_id IS NULL
    """
    lines.append("| check | rows |")
    lines.append("| --- | ---: |")
    for name, n in con.execute(orphan_sql).fetchall():
        lines.append(f"| {name} | {n} |")
    lines.append("")

    lines.append("## Other dimensions")
    lines.append("")
    for title, sql in [
        (
            "customers.city",
            "SELECT COALESCE(city, '<null>'), COUNT(*) FROM customers GROUP BY 1 ORDER BY 2 DESC",
        ),
        (
            "stores.city and night_enabled",
            "SELECT city || ' | ' || night_enabled, COUNT(*) FROM stores GROUP BY 1 ORDER BY 1",
        ),
        (
            "riders.city",
            "SELECT city, COUNT(*) FROM riders GROUP BY 1 ORDER BY 1",
        ),
        (
            "experiment_group",
            "SELECT experiment_group, COUNT(*) FROM experiment_assignment GROUP BY 1 ORDER BY 2 DESC",
        ),
        (
            "assigned_at",
            "SELECT assigned_at, COUNT(*) FROM experiment_assignment GROUP BY 1 ORDER BY 1",
        ),
        (
            "promo_code",
            "SELECT COALESCE(NULLIF(TRIM(promo_code), ''), '<blank>'), COUNT(*) FROM orders GROUP BY 1 ORDER BY 2 DESC",
        ),
        (
            "delivery_fee values",
            "SELECT delivery_fee, COUNT(*) FROM orders GROUP BY 1 ORDER BY 2 DESC",
        ),
        (
            "signup_date range",
            "SELECT MIN(signup_date), MAX(signup_date), COUNT(*) FROM customers",
        ),
    ]:
        lines.append(f"### {title}")
        lines.append("")
        rows = con.execute(sql).fetchall()
        width = len(rows[0])
        header = " | ".join(f"c{i+1}" for i in range(width))
        lines.append(f"| {header} |")
        lines.append("| " + " | ".join("---" for _ in range(width)) + " |")
        for row in rows:
            lines.append("| " + " | ".join(str(v) for v in row) + " |")
        lines.append("")

    lines.append("## Duplicate order rows: are copies identical?")
    lines.append("")
    lines.append("| identical on all columns | order ids |")
    lines.append("| --- | ---: |")
    for row in con.execute(
        """
        WITH d AS (
            SELECT order_id
            FROM orders
            GROUP BY 1
            HAVING COUNT(*) > 1
        ),
        sig AS (
            SELECT
                o.order_id,
                COUNT(*) AS copies,
                COUNT(DISTINCT
                    customer_id || '|' || store_id || '|' || rider_id || '|' || city || '|' ||
                    created_at || '|' || source_system || '|' || status || '|' || gmv || '|' ||
                    discount || '|' || delivery_fee || '|' || COALESCE(promo_code, '') || '|' ||
                    promised_minutes || '|' || COALESCE(delivered_minutes, '') || '|' || is_test
                ) AS distinct_payloads
            FROM orders o
            JOIN d ON o.order_id = d.order_id
            GROUP BY 1
        )
        SELECT
            CASE WHEN distinct_payloads = 1 THEN 'yes' ELSE 'no' END,
            COUNT(*)
        FROM sig
        GROUP BY 1
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("## Anomaly checks")
    lines.append("")

    lines.append("### delivered_minutes null by status")
    lines.append("")
    lines.append("| status | null delivered_minutes | rows |")
    lines.append("| --- | ---: | ---: |")
    for row in con.execute(
        """
        SELECT status,
               COUNT(*) FILTER (WHERE delivered_minutes IS NULL),
               COUNT(*)
        FROM orders
        GROUP BY 1
        ORDER BY 1
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} |")
    lines.append("")

    lines.append("### is_test vs customer present")
    lines.append("")
    lines.append("| is_test | customer in customers | rows |")
    lines.append("| --- | --- | ---: |")
    for row in con.execute(
        """
        SELECT o.is_test,
               CASE WHEN c.customer_id IS NULL THEN 'no' ELSE 'yes' END,
               COUNT(*)
        FROM orders o
        LEFT JOIN customers c ON o.customer_id = c.customer_id
        GROUP BY 1, 2
        ORDER BY 1, 2
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} |")
    lines.append("")

    lines.append("### copies per duplicated order_id")
    lines.append("")
    lines.append("| copies | order ids |")
    lines.append("| ---: | ---: |")
    for row in con.execute(
        """
        SELECT n, COUNT(*) FROM (
            SELECT order_id, COUNT(*) AS n FROM orders GROUP BY 1 HAVING COUNT(*) > 1
        )
        GROUP BY 1 ORDER BY 1
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("### columns that differ inside a duplicated order_id")
    lines.append("")
    lines.append("| column | order ids where the two rows differ |")
    lines.append("| --- | ---: |")
    for col in [
        "customer_id", "store_id", "rider_id", "city", "created_at",
        "source_system", "status", "gmv", "discount", "delivery_fee",
        "promo_code", "promised_minutes", "delivered_minutes", "is_test",
    ]:
        n = con.execute(
            f"""
            WITH d AS (
                SELECT order_id FROM orders GROUP BY 1 HAVING COUNT(*) > 1
            )
            SELECT COUNT(*) FROM (
                SELECT o.order_id
                FROM orders o
                JOIN d USING (order_id)
                GROUP BY o.order_id
                HAVING COUNT(DISTINCT COALESCE(CAST({col} AS VARCHAR), '<null>')) > 1
            )
            """
        ).fetchone()[0]
        lines.append(f"| {col} | {n} |")
    lines.append("")

    lines.append("### status pairs on duplicated order_id")
    lines.append("")
    lines.append("| statuses | order ids |")
    lines.append("| --- | ---: |")
    for row in con.execute(
        """
        WITH pairs AS (
            SELECT
                order_id,
                STRING_AGG(DISTINCT status, ' + ' ORDER BY status) AS statuses
            FROM orders
            GROUP BY order_id
            HAVING COUNT(*) > 1
        )
        SELECT statuses, COUNT(*)
        FROM pairs
        GROUP BY 1
        ORDER BY 2 DESC
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("### refund order_id also present as DELIVERED")
    lines.append("")
    refund_both, refund_only = con.execute(
        """
        WITH r AS (
            SELECT DISTINCT order_id FROM orders WHERE status = 'REFUNDED'
        ),
        d AS (
            SELECT DISTINCT order_id FROM orders WHERE status = 'DELIVERED'
        )
        SELECT
            (SELECT COUNT(*) FROM r JOIN d USING (order_id)),
            (SELECT COUNT(*) FROM r LEFT JOIN d USING (order_id) WHERE d.order_id IS NULL)
        """
    ).fetchone()
    lines.append(
        f"Refunded order ids that also have a DELIVERED row: **{refund_both}**. "
        f"Refunded order ids with no DELIVERED row: **{refund_only}**."
    )
    lines.append("")

    lines.append("### duplicate pair pattern")
    lines.append("")
    lines.append("| pattern | order ids |")
    lines.append("| --- | ---: |")
    for row in con.execute(
        """
        WITH p AS (
            SELECT
                order_id,
                COUNT(DISTINCT city) AS cities,
                COUNT(DISTINCT source_system) AS sources,
                COUNT(DISTINCT created_at) AS times
            FROM orders
            GROUP BY 1
            HAVING COUNT(*) > 1
        )
        SELECT
            CASE
                WHEN cities = 1 AND sources = 1 AND times = 1 THEN 'exact copy'
                WHEN cities > 1 AND sources = 1 AND times = 1 THEN 'city spelling only'
                WHEN cities = 1 AND sources > 1 AND times > 1 THEN 'source and timestamp only'
                WHEN cities > 1 AND sources > 1 THEN 'city and source'
                ELSE 'other'
            END,
            COUNT(*)
        FROM p
        GROUP BY 1
        ORDER BY 2 DESC
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    gap_rows = con.execute(
        """
        WITH wide AS (
            SELECT
                order_id,
                MAX(CASE WHEN source_system = 'app' THEN created_at END) AS app_ts,
                MAX(CASE WHEN source_system = 'legacy_pos' THEN created_at END) AS leg_ts
            FROM orders
            GROUP BY 1
            HAVING COUNT(DISTINCT source_system) > 1
        )
        SELECT
            date_diff(
                'minute',
                strptime(leg_ts, '%Y-%m-%dT%H:%M:%SZ'),
                strptime(app_ts, '%Y-%m-%d %H:%M:%S')
            ) AS app_minus_legacy_minutes,
            COUNT(*)
        FROM wide
        GROUP BY 1
        ORDER BY 2 DESC
        """
    ).fetchall()
    lines.append("When one order id has both an app timestamp and a legacy_pos timestamp, the gap is:")
    lines.append("")
    lines.append("| app clock minus legacy clock (minutes) | order ids |")
    lines.append("| ---: | ---: |")
    for row in gap_rows:
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("### refund order id suffix")
    lines.append("")
    refund_link = con.execute(
        """
        WITH r AS (
            SELECT
                order_id,
                regexp_replace(order_id, '-R$', '') AS base_id
            FROM orders
            WHERE status = 'REFUNDED'
        )
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE order_id LIKE '%-R'),
            COUNT(*) FILTER (
                WHERE base_id IN (SELECT order_id FROM orders WHERE status = 'DELIVERED')
            )
        FROM r
        """
    ).fetchone()
    lines.append(
        f"Refund rows: **{refund_link[0]}**. "
        f"Ending in `-R`: **{refund_link[1]}**. "
        f"Base id (suffix removed) exists as DELIVERED: **{refund_link[2]}**."
    )
    lines.append("")
    gmv_link = con.execute(
        """
        WITH r AS (
            SELECT
                regexp_replace(order_id, '-R$', '') AS base_id,
                TRY_CAST(gmv AS DOUBLE) AS gmv
            FROM orders
            WHERE status = 'REFUNDED'
        ),
        d AS (
            SELECT order_id, ANY_VALUE(TRY_CAST(gmv AS DOUBLE)) AS gmv
            FROM orders
            WHERE status = 'DELIVERED'
            GROUP BY 1
        )
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE r.gmv = -d.gmv),
            COUNT(*) FILTER (WHERE abs(r.gmv) < d.gmv),
            ROUND(AVG(abs(r.gmv) / d.gmv), 4)
        FROM r
        JOIN d ON r.base_id = d.order_id
        """
    ).fetchone()
    lines.append(
        f"After collapsing duplicate delivered rows, joined refunds: **{gmv_link[0]}**. "
        f"Refund GMV is the exact opposite of delivered GMV: **{gmv_link[1]}**. "
        f"Absolute refund is smaller than delivered GMV: **{gmv_link[2]}**. "
        f"Average abs(refund GMV) / delivered GMV: **{gmv_link[3]}**."
    )
    lines.append("")

    lines.append("### created_at hour, treating the string clock as-is")
    lines.append("")
    lines.append("| source_system | hour in the string | rows |")
    lines.append("| --- | ---: | ---: |")
    for row in con.execute(
        """
        SELECT source_system,
               CAST(substr(created_at, 12, 2) AS INTEGER) AS hour_in_string,
               COUNT(*)
        FROM orders
        GROUP BY 1, 2
        ORDER BY 1, 2
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} |")
    lines.append("")

    text = "\n".join(lines) + "\n"
    OUT.write_text(text, encoding="utf-8")
    print(text)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
