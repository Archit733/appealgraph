# Release guide: changing the assistant safely

How to release a new version of the assistant (new code, new instructions or a new local model) without risking the answers people see.

## The short version

1. **Test it:** your tests first, then `pytest -q`.
2. **Gate it:** run the real-model quality gate, and commit its report.
3. **Shadow it:** run the new version next to the current one; nobody sees its answers.
4. **Compare:** after at least 20 claims, check the shadow report.
5. **Switch:** if ready, make the new version the current one.
6. **Watch:** read the monitoring report.
7. **Roll back:** if anything goes wrong, go back to the last version.

## 1. Test it

- Write the tests for the new behaviour first (team rule), then the code.
- Run `ruff check .` and `pytest -q`. Everything must pass.

## 2. Gate it (laptop, real model)

```bash
python3 scripts/quality_gate.py
```

- This runs the real assistant (local Qwen) on 5 fixed practice cases.
- It **passes** only if there are no made-up citations, similar cases were looked up every time, every recommendation is allowed, and nothing crashed.
- It writes `docs/gate_report.json` (counts only). **Commit that file with your change.**
- GitHub checks the report on every push. If the code changed after the gate ran, GitHub fails: run the gate again.

## 3. Shadow it

Start the service with the new version as the shadow. For example, to try a different local model:

```bash
APPEALGRAPH_SHADOW_MODEL=qwen3.5:4b python3 scripts/serve.py
```

- Every claim goes to **both** versions.
- People **only see the current version's answer.**
- The diary (`data/traces/service.jsonl`) records the shadow's recommendation, its citation check, and whether the two versions agreed.
- If the shadow crashes, people still get the normal answer; the diary notes the crash.
- The shadow doubles the waiting time per claim, so use it only while comparing.

To shadow **new code** rather than a new model, run the new code as the shadow function in `scripts/serve.py` (same idea: `shadow_fn`).

## 4. Compare

```bash
python3 scripts/monitor_report.py
```

The "Shadow" line shows:

| Number | Meaning |
|---|---|
| `compared` | Claims both versions answered |
| `agree_share` | How often they gave the same recommendation |
| `shadow_made_up` | Shadow answers with made-up citations |
| `shadow_errors` | Shadow crashes |

It says **READY to switch** only when:
- at least **20** claims were compared;
- the shadow had **0 made-up citations**;
- the shadow had **0 crashes**.

A low `agree_share` is not automatically bad (the new version may be better), but read some of the disagreements before switching.

## 5. Switch

- Make the new version the current one: change `MODEL` in `scripts/run_assistant.py`, or merge the new code.
- Run the quality gate again and commit the report.
- Bump `VERSION` in `src/appealgraph/service.py`, so the diary shows which version answered.

## 6. Watch

Run `python3 scripts/monitor_report.py` regularly. Act on:

| Report says | What to do |
|---|---|
| Alert: made-up citations | Stop and roll back. The safety net should make this impossible, so something is broken |
| Alert: more than half refused | Check what is being sent (for example test-year dates, or a missing claim date) |
| Drift warning (office, reason or insurer) | Recent claims look different from the training years; the earlier cases and the model may fit less well. Tell users, and consider re-checking the model |

## 7. Roll back

- Go back to the last version in Git (`git revert` the change, or check out the previous release), and restart the service.
- The diary keeps the version of every answer, so you can see which answers came from the bad version.

## Rules that never change

- Everything runs on this laptop: the model, the service (127.0.0.1 only), and the data (read-only in the container).
- Test years stay locked, except in a one-time, logged final run.
- No award text in the diary, the gate report or the shadow comparison.
