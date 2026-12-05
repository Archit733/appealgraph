#!/usr/bin/env python3
"""Check the money tool's history: how many 2004-12 awards it can use, and their typical share.

Prints counts and the median share only (no award IDs, no text). Test years (2013 on) are never read into the
check: only train and validation awards are joined. It uses the money tool's own code (load_money_history and
earlier_shares), so the numbers are exactly what the tool uses for a claim dated 2013-01-01, the last practice day.
The finance file must have been built from the current awards file (same md5), or the check refuses.

Usage (from the repo root):
    python3 scripts/money_history_check.py
    python3 scripts/money_history_check.py AWARDS.csv FINANCE.csv
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AWARDS = ROOT / "data" / "awards_v4.csv"
FINANCE = ROOT / "data" / "finance" / "finance_amounts.csv"
FIRST_TEST_DAY = "2013-01-01"  # strictly earlier awards only = 2004-12


def load_money():
    spec = importlib.util.spec_from_file_location("money", ROOT / "src" / "appealgraph" / "money.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("awards_csv", type=Path, nargs="?", default=AWARDS)
    parser.add_argument("finance_csv", type=Path, nargs="?", default=FINANCE)
    args = parser.parse_args()

    money = load_money()
    awards = pd.read_csv(args.awards_csv, dtype=str, keep_default_na=False)
    practice = awards[awards["group"].isin(["train", "val"])]  # 2004-12; test years never joined
    history = money.load_money_history(practice, args.finance_csv, awards_md5=file_md5(args.awards_csv))
    shares = money.earlier_shares(history, FIRST_TEST_DAY)

    print(f"Practice awards (2004-12) joined with finance rows: {len(history)}")
    print(f"Usable for the money tool (won, both amounts above 0, not flagged, dated): {len(shares)}")
    if shares.empty:
        print("Median share: unavailable (no usable awards)")
    else:
        print(f"Median share (awarded / disputed): {shares.median():.3f}")
        print(f"Share exactly 1 (paid in full): {int((shares.round(3) == 1).sum())}; "
              f"below 1: {int((shares < 1).sum())}; above 1: {int((shares > 1).sum())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
