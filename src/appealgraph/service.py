"""
The assistant as a small web service (Phase 7), on this laptop only.

Rules (pinned by tests/test_human_service.py, written by Archit first):
- GET /health says whether the service is running.
- POST /claim takes a claim form and returns only: answer, recommendation, citations_ok, tool_calls, version,
  request_id. Raw tool results are never sent back.
- A claim the assistant refuses (for example a test-year date) gets status 400 with the reason.
  A claim without a claim_date is refused before the assistant runs.
- Every request adds one line to the trace file (JSON): time, request id, version, the claim's date, insurer, office,
  reason and clauses, the tools used, the recommendation, the citation check and how long it took.
  The facts text is never written to the trace.
- disputed_inr (optional) is passed to the money tool; it must be above 0 (else status 422). It is not traced.
- shadow_fn (optional): a new version that answers every claim too. Users only ever see the current answer; the
  diary records the shadow's recommendation, its citation check and whether the two agreed. If the shadow crashes,
  the user still gets the current answer and the diary notes the crash.
- serve() only listens on this laptop (127.0.0.1, localhost or ::1); inside our container (APPEALGRAPH_IN_CONTAINER=1)
  also 0.0.0.0, which docker-compose.yml opens on 127.0.0.1 only.
"""

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

VERSION = "assistant-1.0"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
PUBLIC_KEYS = ("answer", "recommendation", "citations_ok", "tool_calls")
TRACE_CLAIM_FIELDS = ("claim_date", "insurer", "office", "reason", "clauses", "policy_category")  # never "facts"


class Claim(BaseModel):
    claim_date: str
    insurer: str = ""
    office: str = ""
    reason: str = ""
    clauses: str = ""
    facts: str = ""
    policy_category: str = ""
    disputed_inr: float | None = Field(default=None, gt=0)  # optional; used by the money tool


def create_app(answer_fn, trace_path, shadow_fn=None):
    trace_path = Path(trace_path)
    app = FastAPI(title="AppealGraph assistant", version=VERSION)

    def trace(entry):
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        with trace_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    @app.get("/health")
    def health():
        return {"status": "ok", "version": VERSION}

    @app.post("/claim")
    def claim(form: Claim):
        request_id, start = uuid.uuid4().hex, time.perf_counter()
        claim = form.model_dump()
        entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "request_id": request_id, "version": VERSION,
                 **{k: claim[k] for k in TRACE_CLAIM_FIELDS}}
        try:
            result = answer_fn(claim)
        except ValueError as error:
            trace({**entry, "status": "refused", "reason": str(error), "ms": round((time.perf_counter() - start) * 1000)})
            raise HTTPException(status_code=400, detail=str(error)) from error
        entry.update({"status": "answered", "tool_calls": result.get("tool_calls", []),
                      "recommendation": result.get("recommendation"), "citations_ok": result.get("citations_ok"),
                      "ms": round((time.perf_counter() - start) * 1000)})
        if shadow_fn is not None:  # the new version answers too; only the diary sees its answer
            try:
                other = shadow_fn(claim)
                entry.update({"shadow_recommendation": other.get("recommendation"),
                              "shadow_citations_ok": other.get("citations_ok"),
                              "agree": other.get("recommendation") == result.get("recommendation")})
            except Exception as error:  # a broken new version must never break the service
                entry["shadow_error"] = type(error).__name__
        trace(entry)
        return {**{k: result.get(k) for k in PUBLIC_KEYS}, "version": VERSION, "request_id": request_id}

    return app


def check_host(host):
    """Only this laptop. Inside our container the service must listen on 0.0.0.0 so Docker can pass requests in;
    docker-compose.yml then opens it on 127.0.0.1 of the laptop only."""
    if host in LOCAL_HOSTS:
        return
    if host == "0.0.0.0" and os.environ.get("APPEALGRAPH_IN_CONTAINER") == "1":
        return
    raise ValueError(f"the service listens only on this laptop (local addresses {LOCAL_HOSTS}), not {host!r}")


def serve(app, host="127.0.0.1", port=8000):
    check_host(host)
    import uvicorn

    uvicorn.run(app, host=host, port=port)
