"""
The assistant's tools served over MCP (Phase 5), using the official MCP library (version 2).

Rules (pinned by tests/test_human_mcp.py, written by Archit first):
- Exactly four tools: similar_cases, clause_info, outcome_chance, money_at_stake. Each calls the same code as tools.py
  and money.py, so every safety rule there still applies (earlier cases only, no award text, test years locked,
  wording only from the right period, a weak-evidence warning).
- It takes no meaning (embedding) model, so nothing can plug in one that runs off this laptop; similar_cases uses
  graph search only (from Harsha's review).
- The server runs only over stdio, a direct connection on this laptop. Web transports (sse, http) are refused, so
  award data cannot be reached over the network.
- call(server, name, claim) is a small helper for tests and scripts: it returns the tool's result as plain Python, and
  turns a refused call into a ValueError with the tool's own reason.
"""

import asyncio
import importlib.util
import json
from pathlib import Path

from mcp.server.mcpserver import MCPServer

HERE = Path(__file__).parent
LIST_TOOLS = ("similar_cases", "clause_info")


def _load(name):
    spec = importlib.util.spec_from_file_location(f"appealgraph_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tools = _load("tools")
money = _load("money")


def build_server(awards, clause_table, predict, money_history=None):
    server = MCPServer("appealgraph", instructions="Tools for rejected health-insurance claims, using earlier Indian "
                       "Insurance Ombudsman decisions. All results are evidence for a person to weigh, not decisions.")

    def claim_of(claim_date, insurer, office, reason, clauses, facts, policy_category):
        return {"claim_date": claim_date, "insurer": insurer, "office": office, "reason": reason, "clauses": clauses,
                "facts": facts, "policy_category": policy_category}

    @server.tool()
    def similar_cases(claim_date: str, insurer: str = "", office: str = "", reason: str = "", clauses: str = "",
                      facts: str = "", policy_category: str = "") -> list:
        """Up to 5 earlier Ombudsman cases like this claim, with their outcome and why each was picked."""
        claim = claim_of(claim_date, insurer, office, reason, clauses, facts, policy_category)
        return tools.similar_cases(claim, awards, k=5)

    @server.tool()
    def clause_info(claim_date: str, insurer: str = "", office: str = "", reason: str = "", clauses: str = "",
                    facts: str = "", policy_category: str = "") -> list:
        """What each policy clause named in the claim said on the claim date, or its general meaning."""
        return tools.clause_info(claim_of(claim_date, insurer, office, reason, clauses, facts, policy_category), clause_table)

    @server.tool()
    def outcome_chance(claim_date: str, insurer: str = "", office: str = "", reason: str = "", clauses: str = "",
                       facts: str = "", policy_category: str = "") -> dict:
        """A statistical model's chance that the patient wins, with a range. Weak evidence only."""
        claim = claim_of(claim_date, insurer, office, reason, clauses, facts, policy_category)
        tools._check_date(claim, allow_test=False)
        return tools.outcome_chance(claim, predict)

    @server.tool()
    def money_at_stake(claim_date: str, insurer: str = "", office: str = "", reason: str = "", clauses: str = "",
                       facts: str = "", policy_category: str = "", disputed_inr: float | None = None) -> dict:
        """Roughly how much money is at stake: chance x disputed amount x typical share paid in earlier won awards."""
        claim = claim_of(claim_date, insurer, office, reason, clauses, facts, policy_category)
        if disputed_inr is not None:
            claim["disputed_inr"] = disputed_inr
        return money.money_at_stake(claim, money_history, predict)

    return server


def tool_names(server):
    return sorted(t.name for t in asyncio.run(server.list_tools()))


def call(server, name, claim):
    try:
        result = asyncio.run(server.call_tool(name, dict(claim)))
    except Exception as error:  # the library wraps the tool's own error; pass on its reason
        raise ValueError(str(error.__cause__ or error)) from error
    parsed = [json.loads(block.text) for block in result.content]
    return parsed if name in LIST_TOOLS else (parsed[0] if parsed else None)


def serve(server, transport="stdio"):
    if transport != "stdio":
        raise ValueError(f"the server runs only over stdio (on this laptop), not {transport!r}")
    server.run("stdio")
