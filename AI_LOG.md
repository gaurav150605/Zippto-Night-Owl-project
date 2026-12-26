# AI log — Zippto Night Owl

## 2026-12-26 — cleaning and the 12 answers

What I did: cleaned in `sql/02_clean_answers.py` (UTC to IST, city map, then dedup), split refunds on the `-R` suffix, and wrote `reports/02_cleaning.md` and `reports/03_answers.md`. Each answer is the result of the SQL in that report. Cross-checks recompute question 1 by distinct id, question 2 as GMV plus refund GMV and as GMV minus the absolute refund, question 4 with AVG, question 6 from the night margin total minus 2,097,600 of store cost over 29,343 orders, questions 10 and 11 by a second count, and question 12 by joining orders onto users instead of aggregating first.

How it was checked: duplicate pairs match on IST time, city, status and amounts (the script stops if they do not). Every refund links to a delivered non-test order. Night margin (1,429,286.57 - 2,097,600) / 29,343 = -22.78. Repeat rate 7,687 / 8,968 = 85.72. Free-delivery night orders all have delivery fee 0; control night orders have none at 0.

Real mistake: the first cleaning log said 0 city rows changed. The counter read `orders_prepared.city`, which is already mapped, so it compared the clean name to itself. Counted again on the raw `city` string: 102,359 rows. The answers did not use that counter.

## 2026-12-26 — phase 1 profile

What I did: unpacked `1797833337810-zippto_night_owl_v1.1.zip` into `data/raw` and profiled every file with `sql/01_profile.py` (DuckDB, all columns read as text). Output is `reports/01_profile.md`.

How it was checked: row counts, distinct keys, nulls, status, city spellings, timestamp shape, orphan keys, and duplicate payloads all come from that script. A follow-up query checked duplicate patterns, the 330-minute app-vs-legacy gap, and the `-R` refund suffix. Those queries were then added to the same script so the report includes them.

Real mistake: the first run crashed because `DESCRIBE` returns more than two columns and the script unpacked only two. Fixed by reading the column name and type by position, then re-ran. Second miss, caught before cleaning: an exact `order_id` join found zero refund rows on a delivered order. A sample showed refund ids end in `-R` (`O0306630-R` -> `O0306630`). All 10,128 refund rows match a delivered base id that way.

## 2026-12-26 — start

What I did: listed the workspace (`C:\Users\Gaura\Desktop\ACCI PROJECT`) including hidden files, and checked Desktop, Documents, and OneDrive Desktop for a `data/raw` folder or Zippto files.

How it was checked: `Get-ChildItem -Force` on the workspace returned 0 files. A recursive listing of the workspace also returned nothing. OneDrive path `Desktop\ACCI PROJECT` does not exist. A separate Data Science project under Documents is a different codebase and was not used.

Result: no raw orders, cost sheet, or `questions.md` are in this project. Phase 1 (profiling) is blocked until those files are here. No figures were computed. No cleaning rules were assumed.

Mistake: none yet. I did not invent a schema or sample numbers.
