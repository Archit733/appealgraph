"""
Phase 7: the quality gate, GitHub half. Fails if docs/gate_report.json did not pass, or was made for different code.

Usage (from the repo root; GitHub runs it on every push):
    python3 scripts/check_gate.py

It needs no data and no model: it only compares the report's code fingerprint with src/appealgraph as it is now.
If it fails, run scripts/quality_gate.py on the laptop (real Qwen) and commit the new report.
"""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
REPORT = ROOT / "docs" / "gate_report.json"
SRC = ROOT / "src" / "appealgraph"


def main():
    spec = importlib.util.spec_from_file_location("gate", SRC / "gate.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    if not REPORT.exists():
        sys.exit(f"No quality gate report at {REPORT}: run scripts/quality_gate.py on the laptop and commit the report")
    try:
        g.check_report(json.loads(REPORT.read_text()), current=g.fingerprint(SRC))
    except ValueError as error:
        sys.exit(f"Quality gate check failed: {error}")
    print("Quality gate report is current and passed.")


if __name__ == "__main__":
    main()
