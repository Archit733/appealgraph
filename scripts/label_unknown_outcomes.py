"""
Label the training awards whose outcome the parser could not guess, using the local model only.

Usage (from the repo root):
    python3 scripts/label_unknown_outcomes.py   # -> data/audit/ai_labels_train_unknown.csv (continues where it stopped)

Picks health awards from the training years (2004-2010) with outcome_guess UNKNOWN that the parser did split.
All labelling logic is in label_with_local_llm.py (tested there); this file only chooses the rows.
Writes text_sha1 and labels only, no award text. Prints counts only.
"""

import importlib.util
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
OUT = Path("data/audit/ai_labels_train_unknown.csv")


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    lab, lc = load("label_with_local_llm"), load("leakage_checks")
    lab.check_local(lab.MODEL, lab.HOST)
    d = lc.load()
    rows = d[d["group"].eq("train") & d["outcome_guess"].eq("UNKNOWN") & lc.is_split(d)]
    print(f"{len(rows)} training awards to label")
    t = time.time()
    lab.run(rows, OUT, lab.ask_ollama)
    res = pd.read_csv(OUT, dtype=str)
    print(f"{len(res)} labelled; this run took {time.time() - t:.0f} s")
    for c in ("outcome_ai", "reason_ai", "split_ok_ai"):
        print(c, res[c].value_counts().to_dict())


if __name__ == "__main__":
    main()
