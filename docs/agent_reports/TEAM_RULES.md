# Team rules for the five-agent mission (Project Owner: main Claude session; written 16 Dec 2026, 01:45)

Every agent reads this file and `DATA_ACCESS_RULES.md` before doing anything else.

## The objective (owner's mission, 16 Dec 2026)
NIFTY 50 **nearest ATM** options **buying** only (CE and PE), holding **2–20 minutes**. Identify significant moves,
predict UP or DOWN, buy the matching ATM CE / PE, set target / stop, decide HOLD or EXIT, and show **positive net
expectancy after all costs** on unseen data. Direction accuracy is not profit: judge every idea on the ATM premium's
net result in ₹ per 65 units (one lot) after charges, spread and slippage.

## Scope (do not change)
- Only nearest ATM NIFTY 50 CE / PE. No ITM / OTM, no futures, **no NIFTY futures or futures-derived features**, no Bank
  NIFTY, no stock options, no straddles or any selling (the owner is a buyer only and has forbidden selling even as
  research).
- ATC (Afternoon Trend Continuation) stays independent and unchanged. Keep the Scalping Dashboard simple.
- Zero additional spending: no paid data, APIs or subscriptions; no downloads and no broker / Breeze / Angel API calls.
- Paper trading only. Nothing goes live and nothing is added to the app by an agent: agents write reports; the Project
  Owner decides, implements and commits.

## Hard rules
- Never read or print `.env`. Never handle credentials.
- Never start, stop or restart any process or server (ports 3000 / 3001, watchdog, recorder). Read-only HTTP GET to
  `http://localhost:3001/...` or `http://localhost:3000/api/...` is allowed; never POST.
- Never run `git commit`, `push`, `branch`, `tag`, `stash`, `reset`, `checkout` or anything that changes the repository
  state. Never edit existing files. Create only your own report files in `docs/agent_reports/` (names in your brief)
  and scratch files under `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\<your id>\`.
- Never touch another session's uncommitted files: `ml_pipeline/live_data_feeder.py`, `ml_pipeline/option_pricing.py`,
  `ml_pipeline/models/*.json`, `ml_pipeline/research/data_audit/recorder_audit.json`, `docs/REVIEW_2026-12-10.md`,
  `tests/test_review_fixes.py`, `power_settings_backup.txt` (reading is fine).
- Never modify frozen models, forward tests (Parts AE, AH, BE, order-flow, Part X, Trade Gate), their data folders or
  the database. Open `db/custom.db` read-only: `sqlite3.connect('file:db/custom.db?mode=ro', uri=True)`.
- Python: from the live project root run `PYTHONPATH="ml_env/Lib/site-packages;." python ...` (system Python 3.11).
  **Never run `ml_env\Scripts\python.exe`** (Windows Smart App Control blocks it and alarms the owner).
- Time and load: the market opens at 09:15 IST and the laptop records it. Heavy computation is allowed only until
  **08:45 IST** (check with the shell `date`). Prefix long Python jobs with `nice -n 10`, load only the days you need, and
  keep memory modest. If it is past 08:45, stop computing and write up what you have.
- Use the shell `date` for any clock time you write; never guess times.

## Honesty and evidence (mandatory)
- Every claim needs evidence: the exact command and its key output, or `file:line`, or a source link.
- Anything you could not check is marked **UNVERIFIED**. Never fill a gap with a confident explanation.
- Never fabricate or round numbers into something they are not. Report failures and null results plainly; "nothing
  qualifies" is an acceptable result. Do not pad the report.
- Work independently: do not assume another agent's conclusions; the Project Owner cross-checks everything.

## Report format (your report file)
1. Summary (at most 10 lines).
2. Findings, each with evidence.
3. Verdict table where your brief asks for one: CONFIRMED / REFUTED / UNVERIFIED.
4. Recommendations, ranked, each with expected value, cost and risk.
5. Exactly which days / files of data you read.
6. Limitations.

Your final message to the Project Owner: at most 15 lines, the most important findings first, and the path of your
report.
