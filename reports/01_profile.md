# Phase 1 profile — raw data

## Row counts

| table | rows |
| --- | ---: |
| orders | 340249 |
| customers | 42000 |
| experiment_assignment | 42000 |
| stores | 28 |
| riders | 240 |
| cost_rider_by_hour | 24 |

## Schema (all columns read as text)

### orders

| column | duckdb type |
| --- | --- |
| order_id | VARCHAR |
| customer_id | VARCHAR |
| store_id | VARCHAR |
| rider_id | VARCHAR |
| city | VARCHAR |
| created_at | VARCHAR |
| source_system | VARCHAR |
| status | VARCHAR |
| gmv | VARCHAR |
| discount | VARCHAR |
| delivery_fee | VARCHAR |
| promo_code | VARCHAR |
| promised_minutes | VARCHAR |
| delivered_minutes | VARCHAR |
| is_test | VARCHAR |

### customers

| column | duckdb type |
| --- | --- |
| customer_id | VARCHAR |
| city | VARCHAR |
| signup_date | VARCHAR |

### experiment_assignment

| column | duckdb type |
| --- | --- |
| customer_id | VARCHAR |
| experiment_group | VARCHAR |
| assigned_at | VARCHAR |

### stores

| column | duckdb type |
| --- | --- |
| store_id | VARCHAR |
| city | VARCHAR |
| night_enabled | VARCHAR |

### riders

| column | duckdb type |
| --- | --- |
| rider_id | VARCHAR |
| city | VARCHAR |

### cost_rider_by_hour

| column | duckdb type |
| --- | --- |
| hour | VARCHAR |
| rider_cost_per_order | VARCHAR |

## Nulls and blanks

| table | column | nulls | blanks |
| --- | --- | ---: | ---: |
| orders | promo_code | 280899 | 0 |
| orders | delivered_minutes | 18921 | 0 |

## Keys

| table | key | rows | distinct keys |
| --- | --- | ---: | ---: |
| orders | order_id | 340249 | 336547 |
| customers | customer_id | 42000 | 42000 |
| experiment_assignment | customer_id | 42000 | 42000 |
| stores | store_id | 28 | 28 |
| riders | rider_id | 240 | 240 |
| cost_rider_by_hour | hour | 24 | 24 |

Order ids that appear more than once: **3702**. Extra rows beyond the first copy: **3702**.

## Orders: value counts

### orders.status

| value | rows |
| --- | ---: |
| `DELIVERED` | 321328 |
| `REFUNDED` | 10128 |
| `CANCELLED` | 8793 |

### orders.source_system

| value | rows |
| --- | ---: |
| `app` | 238025 |
| `legacy_pos` | 102224 |

### orders.is_test

| value | rows |
| --- | ---: |
| `False` | 339332 |
| `True` | 917 |

### orders.city

| value | rows |
| --- | ---: |
| `Bengaluru` | 80300 |
| `Mumbai` | 72839 |
| `Gurugram` | 42640 |
| `Hyderabad` | 42111 |
| `Bombay` | 15687 |
| `mumbai` | 15577 |
| `bengaluru ` | 11624 |
| `Bangalore` | 11578 |
| `BLR` | 11501 |
| `Gurgaon` | 9228 |
| `gurugram` | 9088 |
| `hyderabad ` | 9041 |
| `Hyd` | 9035 |

## Timestamp shape

| source_system | rows | ends with Z | has T | has space | min created_at | max created_at |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| app | 238025 | 0 | 0 | 238025 | 2026-08-03 06:00:31 | 2026-11-23 04:33:26 |
| legacy_pos | 102224 | 102224 | 102224 | 0 | 2026-08-03T00:30:34Z | 2026-11-22T23:33:47Z |

## Numeric-looking fields (still text)

| check | rows |
| --- | ---: |
| gmv not numeric | 0 |
| gmv < 0 | 10128 |
| gmv = 0 | 0 |
| discount not numeric | 0 |
| discount < 0 | 0 |
| delivery_fee not numeric | 0 |
| delivery_fee < 0 | 0 |
| promised_minutes not numeric | 0 |
| delivered_minutes blank or null | 18921 |
| delivered_minutes not numeric | 0 |
| promo_code blank | 280899 |

### status vs sign of gmv

| status | gmv sign | rows |
| --- | --- | ---: |
| CANCELLED | positive | 8793 |
| DELIVERED | positive | 321328 |
| REFUNDED | negative | 10128 |

## Orphan keys

| check | rows |
| --- | ---: |
| order customer not in customers | 917 |
| order store not in stores | 0 |
| order rider not in riders | 0 |
| customer not in experiment | 0 |
| experiment customer not in customers | 0 |

## Other dimensions

### customers.city

| c1 | c2 |
| --- | --- |
| Bengaluru | 14374 |
| Mumbai | 12641 |
| Gurugram | 7527 |
| Hyderabad | 7458 |

### stores.city and night_enabled

| c1 | c2 |
| --- | --- |
| Bengaluru | False | 3 |
| Bengaluru | True | 4 |
| Gurugram | False | 3 |
| Gurugram | True | 4 |
| Hyderabad | False | 3 |
| Hyderabad | True | 4 |
| Mumbai | False | 3 |
| Mumbai | True | 4 |

### riders.city

| c1 | c2 |
| --- | --- |
| Bengaluru | 60 |
| Gurugram | 60 |
| Hyderabad | 60 |
| Mumbai | 60 |

### experiment_group

| c1 | c2 |
| --- | --- |
| free_delivery | 21098 |
| control | 20902 |

### assigned_at

| c1 | c2 |
| --- | --- |
| 2026-09-28 | 42000 |

### promo_code

| c1 | c2 |
| --- | --- |
| <blank> | 280899 |
| SAVE15 | 53726 |
| NIGHT15 | 5624 |

### delivery_fee values

| c1 | c2 |
| --- | --- |
| 15.0 | 299102 |
| 0.0 | 26806 |
| 25.0 | 14341 |

### signup_date range

| c1 | c2 | c3 |
| --- | --- | --- |
| 2025-06-30 | 2026-08-03 | 42000 |

## Duplicate order rows: are copies identical?

| identical on all columns | order ids |
| --- | ---: |
| no | 2569 |
| yes | 1133 |

## Anomaly checks

### delivered_minutes null by status

| status | null delivered_minutes | rows |
| --- | ---: | ---: |
| CANCELLED | 8793 | 8793 |
| DELIVERED | 0 | 321328 |
| REFUNDED | 10128 | 10128 |

### is_test vs customer present

| is_test | customer in customers | rows |
| --- | --- | ---: |
| False | yes | 339332 |
| True | no | 917 |

### copies per duplicated order_id

| copies | order ids |
| ---: | ---: |
| 2 | 3702 |

### columns that differ inside a duplicated order_id

| column | order ids where the two rows differ |
| --- | ---: |
| customer_id | 0 |
| store_id | 0 |
| rider_id | 0 |
| city | 1794 |
| created_at | 1547 |
| source_system | 1547 |
| status | 0 |
| gmv | 0 |
| discount | 0 |
| delivery_fee | 0 |
| promo_code | 0 |
| promised_minutes | 0 |
| delivered_minutes | 0 |
| is_test | 0 |

### status pairs on duplicated order_id

| statuses | order ids |
| --- | ---: |
| DELIVERED | 3477 |
| REFUNDED | 123 |
| CANCELLED | 102 |

### refund order_id also present as DELIVERED

Refunded order ids that also have a DELIVERED row: **0**. Refunded order ids with no DELIVERED row: **10005**.

### duplicate pair pattern

| pattern | order ids |
| --- | ---: |
| exact copy | 1133 |
| city spelling only | 1022 |
| source and timestamp only | 775 |
| city and source | 772 |

When one order id has both an app timestamp and a legacy_pos timestamp, the gap is:

| app clock minus legacy clock (minutes) | order ids |
| ---: | ---: |
| 330 | 1547 |

### refund order id suffix

Refund rows: **10128**. Ending in `-R`: **10128**. Base id (suffix removed) exists as DELIVERED: **10128**.

After collapsing duplicate delivered rows, joined refunds: **10128**. Refund GMV is the exact opposite of delivered GMV: **66**. Absolute refund is smaller than delivered GMV: **10062**. Average abs(refund GMV) / delivered GMV: **0.5999**.

### created_at hour, treating the string clock as-is

| source_system | hour in the string | rows |
| --- | ---: | ---: |
| app | 0 | 9502 |
| app | 1 | 7134 |
| app | 2 | 4461 |
| app | 3 | 2697 |
| app | 4 | 396 |
| app | 5 | 239 |
| app | 6 | 2506 |
| app | 7 | 4496 |
| app | 8 | 6409 |
| app | 9 | 8790 |
| app | 10 | 10559 |
| app | 11 | 12658 |
| app | 12 | 12750 |
| app | 13 | 10580 |
| app | 14 | 10822 |
| app | 15 | 10702 |
| app | 16 | 13098 |
| app | 17 | 15245 |
| app | 18 | 16989 |
| app | 19 | 19431 |
| app | 20 | 19219 |
| app | 21 | 17246 |
| app | 22 | 13219 |
| app | 23 | 8877 |
| legacy_pos | 0 | 549 |
| legacy_pos | 1 | 1535 |
| legacy_pos | 2 | 2289 |
| legacy_pos | 3 | 3131 |
| legacy_pos | 4 | 4123 |
| legacy_pos | 5 | 4960 |
| legacy_pos | 6 | 5436 |
| legacy_pos | 7 | 5034 |
| legacy_pos | 8 | 4533 |
| legacy_pos | 9 | 4630 |
| legacy_pos | 10 | 5174 |
| legacy_pos | 11 | 6003 |
| legacy_pos | 12 | 7107 |
| legacy_pos | 13 | 7966 |
| legacy_pos | 14 | 8331 |
| legacy_pos | 15 | 7908 |
| legacy_pos | 16 | 6525 |
| legacy_pos | 17 | 4688 |
| legacy_pos | 18 | 3962 |
| legacy_pos | 19 | 3581 |
| legacy_pos | 20 | 2401 |
| legacy_pos | 21 | 1572 |
| legacy_pos | 22 | 650 |
| legacy_pos | 23 | 136 |

