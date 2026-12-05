"""
Phase 7: start the assistant web service with the real data and the local model.

Usage (from the repo root):
    python3 scripts/serve.py              # http://127.0.0.1:8000 (this laptop only)

Same assistant as scripts/run_assistant.py: 2004-12 awards only, the clause table, the Phase 3 model, qwen3.5:9b
through Ollama on this laptop. Claims dated in the test years are refused (status 400).
Every request is traced to data/traces/service.jsonl (no facts text).
Shadow rollout: APPEALGRAPH_SHADOW_MODEL=qwen3.5:4b python3 scripts/serve.py runs that model as a shadow
(see docs/release_guide.md).
"""

import importlib.util
import os
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[1]
TRACE = ROOT / "data" / "traces" / "service.jsonl"
BIND = os.environ.get("APPEALGRAPH_BIND", "127.0.0.1")  # the container sets 0.0.0.0 (allowed only inside it)
SHADOW_MODEL = os.environ.get("APPEALGRAPH_SHADOW_MODEL", "")  # e.g. qwen3.5:4b; empty = no shadow


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_app():
    ra = load(ROOT / "scripts" / "run_assistant.py", "run_assistant")
    s = load(ROOT / "src" / "appealgraph" / "service.py", "service")
    awards = pd.read_csv(ROOT / ra.DATA, dtype=str, keep_default_na=False)
    awards = ra.c.add_clause_columns(awards[awards["group"].isin(["train", "val"]) & ra.lc.is_split(awards)])  # 2004-12 only
    table = pd.read_csv(ROOT / ra.TABLE, dtype=str, keep_default_na=False)
    predict = ra.make_predict(awards)
    tools = {"similar_cases": lambda claim: ra.t.similar_cases(claim, awards, k=5),
             "clause_info": lambda claim: ra.t.clause_info(claim, table),
             "outcome_chance": lambda claim: ra.t.outcome_chance(claim, predict)}
    llm = ra.a.ollama_llm(ra.MODEL)
    shadow_fn = None
    if SHADOW_MODEL:  # a new version to try in the shadow: same tools and rules, another local model
        shadow_llm = ra.a.ollama_llm(SHADOW_MODEL)
        shadow_fn = lambda claim: ra.a.answer_claim(claim, tools, shadow_llm)  # noqa: E731
    return s, s.create_app(answer_fn=lambda claim: ra.a.answer_claim(claim, tools, llm), trace_path=TRACE, shadow_fn=shadow_fn)


if __name__ == "__main__":
    s, app = build_app()
    s.serve(app, host=BIND, port=8000)
