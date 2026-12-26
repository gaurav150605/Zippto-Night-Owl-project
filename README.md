# Zippto Night Owl

Are late-night orders making or losing money?

Zippto launched 00:00–04:00 delivery in four cities and waived the delivery fee for a random half of users. This repo cleans the raw orders and answers the 12 business questions.

## Rebuild

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python build.py
```

`build.py` rebuilds the profile, the cleaned tables, and the answer table from `data/raw`.

## Results

- Profile: `reports/01_profile.md`
- Cleaning log: `reports/02_cleaning.md`
- Answer table, with the SQL for each question: `reports/03_answers.md`
- What was checked, and one real mistake: `AI_LOG.md`

Night is 00:00–03:59 IST. 04:00 is day. Since launch is 28 September 2026, 00:00 IST. Answers use cleaned delivered orders. Refund rows are linked by `order_id`, not counted as orders.
