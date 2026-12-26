# Phase 2 cleaning

Rules are applied in this order: convert UTC to IST, standardise city, then deduplicate. Night flags and the launch filter use the IST clock.

## How UTC rows are identified

`legacy_pos` timestamps end in `Z` and use a `T` separator (102,224 raw rows). `app` timestamps have a space and no zone. Where the same `order_id` has both, the app clock is exactly 330 minutes ahead of the legacy clock. 330 minutes is UTC+5:30, so the `Z` rows are UTC and the app rows are already IST. UTC rows are counted on the raw file, before any row is dropped.

## Issue log

| issue | rows affected | fix | rows before | rows after |
| --- | ---: | --- | ---: | ---: |
| UTC timestamps | 102224 | add 5 hours 30 minutes | 340249 | 340249 |
| city spellings | 102359 | map Bombay/Bangalore/BLR/Gurgaon/Hyd and spacing to four cities | 340249 | 340249 |
| duplicate order_id | 3702 extra rows (3702 ids, two copies each) | keep the app row; the other copy matches on IST time, city, status and amounts | 340249 | 336547 |
| test orders | 900 | drop `is_test` after dedup | 336547 | 335647 |
| refund rows | 10005 | not orders; link `order_id` ending `-R` to the delivered order | 335647 | kept in `refunds`, excluded from delivered orders |
| cancelled orders | 8661 | excluded from the delivered set |  | 316981 delivered orders |

## Checks

- Delivered orders in the analysis set: 316981
- Store-night calendar: 912 rows, 57 nights, 2026-09-28 through 2026-11-23
- Store-nights with no delivered night order: 16
- Night orders at stores that are not night-enabled: 0
- Every refund parent matches one cleaned delivered order.
- After the IST conversion and the city map, no duplicate `order_id` still disagrees on time, city, status or amounts.

Night store cost uses this calendar because `stores.csv` has no launch column, and every store already has orders on 3 August 2026. Night cost starts on 28 September 2026 for all 16 night-enabled stores.
