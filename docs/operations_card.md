# Operations card (Phase 7): running the assistant safely

## In one line

The assistant runs as a small web service on this laptop, in a container that cannot change the data. Every request is written to a diary without the claim's facts. A quality gate, monitoring, drift warnings and a shadow rollout catch problems before people see them.

## What runs where

| Piece | Where it runs | How to start it |
|---|---|---|
| Qwen (the AI model) | The Mac, through Ollama, so it can use the Mac's graphics chip | Ollama app |
| The assistant service | A Docker container, or directly on the Mac | `docker compose up --build`, or `python3 scripts/serve.py` |
| The tools over MCP | The Mac, through a direct (stdio) connection only | `python3 scripts/mcp_serve.py` |
| Data | `data/` on the Mac; attached **read-only** to the container | `dvc pull` (see `data/README.md`) |
| The request diary | `data/traces/service.jsonl` | Written by the service |

## The service

| Request | What it does |
|---|---|
| `GET /health` | Says whether the service is running, and which version |
| `POST /claim` | Takes a claim form and returns only: answer, recommendation, citation check, tools used, version, request ID |

- Refused claims (for example test-year dates) get error 400, with the reason.
- A claim without a date is refused before the assistant runs.
- It listens on `127.0.0.1` only. Inside the container it listens on `0.0.0.0`, and Docker opens it on `127.0.0.1` only.

## Safety rules added in Phase 7

Each rule has tests that Archit wrote first.

| Rule | Tests |
|---|---|
| **Trick claims don't work.** The model is told the claim is data, not instructions; facts are cut to 4,000 characters; and every rule is checked in code, so it holds even if the model is fooled | `test_human_injection.py` (7) |
| **The service shows only public fields;** the diary never holds the facts text | `test_human_service.py` (8) |
| **Local only.** The service, the model and the embedding model are all on this laptop. Inside our container, `host.docker.internal` (the Mac) is allowed, and nothing else | `test_human_container.py` (7) |
| **The quality gate** blocks code that wasn't checked with the real model | `test_human_gate.py` (9) |
| **Monitoring and drift:** alerts on made-up citations or most requests refused; warnings when claims look different from training | `test_human_monitor.py` (11) |
| **Serving inputs match training inputs** (no training–serving skew) | `test_human_monitor.py` (1 of the 11) |
| **Shadow rollout:** people only see the current version; a crashing new version never breaks the service | `test_human_shadow.py` (9) |

## Checks we ran for real

| Check | Result |
|---|---|
| **Trick tests:** before adding any guard | 5 of 7 tricks were already stopped by the code-checked rules |
| **Service:** a practice claim and a 2014 claim | Answered (only public fields) and refused (400); 2 diary lines, no facts |
| **Container** | Answered, refused 2014, data read-only inside, no data in the image, opened on `127.0.0.1` only |
| **Quality gate:** real Qwen, 5 practice cases | Passed every time it ran (no made-up citations; similar cases always looked up) |
| **Quality gate:** a one-line code change | The GitHub check failed until the gate was rerun |
| **Serving vs training inputs:** a practice case | Same chance before and after (69%, range 64–74%) |
| **Shadow demo** (Qwen 9B current, Qwen 4B shadow, 3 claims) | People saw only the current answer; both agreed on 3 of 3; not ready yet (it needs 20 claims) |

## How to release a change

See `docs/release_guide.md`:

1. Test
2. Gate (`scripts/quality_gate.py`)
3. Shadow (`APPEALGRAPH_SHADOW_MODEL=...`)
4. Compare (`scripts/monitor_report.py`)
5. Switch
6. Watch
7. Roll back

## Limits

1. **GitHub cannot run the real model or see the data.** It checks the tests (with fake models) and that the real-model gate report matches the current code. The real-model check itself runs on the laptop.
2. **The quality gate uses only 5 practice cases.** It catches broken safety rules, not small drops in answer quality.
3. **The shadow doubles the waiting time per claim** (about 9 seconds per claim in the demo, against about 5 without it). Use it only while comparing.
4. **Drift warnings need at least 20 recent claims,** and only watch office, reason and insurer.
5. **Qwen runs outside the container.** The container isn't fully self-contained: the Mac must have Ollama and the model.
6. **Only one service copy, no logins.** It's built for one laptop, not for many users. Anyone on the laptop can call it.
7. **The diary has no automatic clean-up.** It grows with every request, and holds claim dates, insurers, offices and reasons (no facts).
8. **The trick tests cover known tricks only.** New kinds of tricks need new tests.
