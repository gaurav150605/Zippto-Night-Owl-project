"""Rebuild the profile, the cleaned tables, and the answer table from raw files."""

import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent

if __name__ == "__main__":
    runpy.run_path(str(ROOT / "sql" / "01_profile.py"), run_name="__main__")
    runpy.run_path(str(ROOT / "sql" / "02_clean_answers.py"), run_name="__main__")
