"""
Phase 5: start the MCP server with the real data, for an MCP client on this laptop (for example Claude Desktop with a
local model setup, or the MCP Inspector).

Usage (from the repo root):
    python3 scripts/mcp_serve.py            # serves over stdio only

Same data as scripts/run_assistant.py: 2004-12 awards only, the clause table, and the Phase 3 model.
The server never runs as a web service (mcp_server.serve refuses anything but stdio).
Nothing is printed to standard output, because stdio carries the MCP messages.
"""

import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[1]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build():
    ra = load(ROOT / "scripts" / "run_assistant.py", "run_assistant")
    m = load(ROOT / "src" / "appealgraph" / "mcp_server.py", "mcp_server")
    awards = pd.read_csv(ROOT / ra.DATA, dtype=str, keep_default_na=False)
    awards = ra.c.add_clause_columns(awards[awards["group"].isin(["train", "val"]) & ra.lc.is_split(awards)])  # 2004-12 only
    table = pd.read_csv(ROOT / ra.TABLE, dtype=str, keep_default_na=False)
    return m, m.build_server(awards, table, ra.make_predict(awards), money_history=ra.load_history())


if __name__ == "__main__":
    m, server = build()
    m.serve(server, "stdio")
