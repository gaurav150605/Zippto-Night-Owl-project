"""One-off checks before cleaning rules are locked. Prints query results."""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = (ROOT / "data" / "raw").as_posix()

con = duckdb.connect()
con.execute(
    f"""
    CREATE VIEW orders AS
    SELECT * FROM read_csv_auto('{RAW}/orders.csv', header=true, all_varchar=true)
    """
)
con.execute(
    f"""
    CREATE VIEW stores AS
    SELECT * FROM read_csv_auto('{RAW}/stores.csv', header=true, all_varchar=true)
    """
)
con.execute(
    f"""
    CREATE VIEW exp AS
    SELECT * FROM read_csv_auto('{RAW}/experiment_assignment.csv', header=true, all_varchar=true)
    """
)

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
  ELSE 'UNMAPPED:' || city
END
"""

print("DEDUP")
print(
    con.execute(
        f"""
        WITH base AS (
          SELECT order_id, customer_id, store_id, rider_id, status, gmv, discount,
                 delivery_fee, promo_code, promised_minutes, delivered_minutes,
                 is_test, source_system,
                 {IST} AS created_ist,
                 {CITY} AS city_std
          FROM orders
        ),
        dups AS (
          SELECT order_id FROM base GROUP BY 1 HAVING COUNT(*) > 1
        ),
        pair AS (
          SELECT b.order_id,
                 COUNT(*) AS n,
                 COUNT(DISTINCT created_ist) AS n_ts,
                 COUNT(DISTINCT city_std) AS n_city,
                 COUNT(DISTINCT status) AS n_status,
                 COUNT(DISTINCT gmv) AS n_gmv,
                 COUNT(DISTINCT discount) AS n_disc,
                 COUNT(DISTINCT delivery_fee) AS n_fee,
                 COUNT(DISTINCT customer_id) AS n_cust,
                 COUNT(DISTINCT store_id) AS n_store,
                 COUNT(DISTINCT rider_id) AS n_rider,
                 COUNT(DISTINCT COALESCE(promo_code, '')) AS n_promo,
                 COUNT(DISTINCT promised_minutes) AS n_prom,
                 COUNT(DISTINCT COALESCE(delivered_minutes, '~')) AS n_del,
                 COUNT(DISTINCT is_test) AS n_test,
                 COUNT(DISTINCT source_system) AS n_src
          FROM base b
          JOIN dups d USING (order_id)
          GROUP BY 1
        )
        SELECT
          COUNT(*) AS dup_ids,
          SUM(n) AS dup_rows,
          SUM(CASE WHEN n_ts=1 AND n_city=1 AND n_status=1 AND n_gmv=1 AND n_disc=1
                    AND n_fee=1 AND n_cust=1 AND n_store=1 AND n_rider=1
                    AND n_promo=1 AND n_prom=1 AND n_del=1 AND n_test=1
                   THEN 1 ELSE 0 END) AS identical_after_ist_city,
          SUM(CASE WHEN n_ts>1 THEN 1 ELSE 0 END) AS still_ts_differ,
          SUM(CASE WHEN n_city>1 THEN 1 ELSE 0 END) AS still_city_differ,
          SUM(CASE WHEN n_src>1 THEN 1 ELSE 0 END) AS src_differ
        FROM pair
        """
    ).fetchall()
)

print("UTC")
print(
    con.execute(
        """
        SELECT
          COUNT(*) FILTER (
            WHERE source_system = 'legacy_pos' AND ends_with(created_at, 'Z')
          ) AS utc_legacy,
          COUNT(*) FILTER (WHERE ends_with(created_at, 'Z')) AS ends_z,
          COUNT(*) FILTER (
            WHERE source_system = 'app' AND ends_with(created_at, 'Z')
          ) AS app_z,
          COUNT(*) AS raw_rows
        FROM orders
        """
    ).fetchall()
)

print("CITIES")
print(
    con.execute(
        f"""
        SELECT {CITY} AS city_std, COUNT(*)
        FROM orders
        GROUP BY 1
        ORDER BY 2 DESC
        """
    ).fetchall()
)

print("REFUND MONEY")
print(
    con.execute(
        """
        SELECT
          COUNT(*) AS n,
          COUNT(*) FILTER (WHERE TRY_CAST(discount AS DOUBLE) <> 0) AS disc_nz,
          COUNT(*) FILTER (WHERE TRY_CAST(delivery_fee AS DOUBLE) <> 0) AS fee_nz,
          MIN(TRY_CAST(gmv AS DOUBLE)) AS min_gmv,
          MAX(TRY_CAST(gmv AS DOUBLE)) AS max_gmv,
          MIN(TRY_CAST(discount AS DOUBLE)) AS min_disc,
          MAX(TRY_CAST(discount AS DOUBLE)) AS max_disc,
          MIN(TRY_CAST(delivery_fee AS DOUBLE)) AS min_fee,
          MAX(TRY_CAST(delivery_fee AS DOUBLE)) AS max_fee
        FROM orders
        WHERE status = 'REFUNDED'
        """
    ).fetchall()
)

print("RANGE")
print(
    con.execute(
        f"""
        SELECT MIN({IST}) AS min_ist, MAX({IST}) AS max_ist
        FROM orders
        """
    ).fetchall()
)

print("STORE SPAN")
print(
    con.execute(
        f"""
        WITH base AS (
          SELECT store_id, {IST} AS created_ist
          FROM orders
          WHERE is_test = 'False'
        )
        SELECT s.store_id, s.city, s.night_enabled,
               MIN(b.created_ist) AS first_order,
               MAX(b.created_ist) AS last_order,
               COUNT(b.store_id) AS rows
        FROM stores s
        LEFT JOIN base b USING (store_id)
        GROUP BY 1, 2, 3
        ORDER BY 1
        """
    ).fetchall()
)

print("STATUS X TEST")
print(
    con.execute(
        """
        SELECT status, is_test, COUNT(*)
        FROM orders
        GROUP BY 1, 2
        ORDER BY 1, 2
        """
    ).fetchall()
)

print("DUP X TEST")
print(
    con.execute(
        """
        WITH d AS (
          SELECT order_id FROM orders GROUP BY 1 HAVING COUNT(*) > 1
        )
        SELECT o.is_test, COUNT(*) AS rows, COUNT(DISTINCT o.order_id) AS ids
        FROM orders o
        JOIN d USING (order_id)
        GROUP BY 1
        """
    ).fetchall()
)

print("DISC VS GMV delivered")
print(
    con.execute(
        """
        SELECT
          COUNT(*) FILTER (
            WHERE TRY_CAST(discount AS DOUBLE) > TRY_CAST(gmv AS DOUBLE)
          ) AS disc_gt_gmv,
          COUNT(*) FILTER (WHERE TRY_CAST(discount AS DOUBLE) < 0) AS disc_neg,
          MAX(TRY_CAST(discount AS DOUBLE)) AS max_disc
        FROM orders
        WHERE status = 'DELIVERED'
        """
    ).fetchall()
)
