# NIFTY 50 options app: notes for Claude

**OWNER'S MASTER GOAL (14 Dec 2026): "baba tu na application la profit denara banav" — make the application give profit.** Recall it in every plan and report. The APP must make the trade decisions (the owner does not want to trade on their own judgment). Stay honest: nothing is called profitable until it passes its pre-registered test on unseen data.

A NIFTY 50 options-buying decision-support app. It has three parts:
- a Next.js dashboard on port 3000;
- a FastAPI ML backend on port 3001 (`ml_pipeline/`);
- a SQLite database (`db/custom.db`).

**Paper trading only.**

## Owner's rules (always)
- **What gets traded:** only NIFTY 50 index options, CE/PE **buying**. Futures data is an input only. No Bank Nifty, no
  stocks, no futures trading.
- **Orders:** no live broker orders; paper mode only. The user paper-trades any validated signal before real money.
- **Honesty:** never fabricate prices, signals or results, and never show stale data as live.
- **Pre-registration:** every research test is written in `docs/SCALP_RESEARCH.md` and committed **before** it is run.
- **Credentials:**
  - Never handle them. The user edits `.env` (Angel MPIN/TOTP, ICICI Breeze keys and token) themselves.
  - Never print `.env` values.
- **Paid things:** never buy or activate paid APIs or services without the user's explicit approval.
- **ATC (Afternoon Trend Continuation):** do not change its rules, dashboard logic or paper-validation records. It runs
  by itself.
- **Focus:** the **scalping model** is the main agenda.
- **Scope:** improve this app only; never build a new app.
- **GitHub:**
  - **Do not push to the old public GitHub repo** (harshya333/optionscorrectworking2); its history contains old
    credentials.
  - Commit locally with `git -c user.name=HarshadP -c user.email=<your-email> commit ...`.

## Machines
**Since 26 Nov 2026 the MAIN laptop runs everything.** The owner chose this after the spare PC gave too many problems.
- Paths: `C:\Users\HarshadP\Downloads\Stock\optionscorrectworking2` (live), mirror `C:\Stock\optionscorrectworking2`.
- Live jobs: Angel login at about 09:00, tick stream, per-second order-flow recording, scalping engine and practice
  trades, ATC paper trades, evening order-flow training (after 15:35).
- Also the ICICI Breeze history download (this laptop's IP is registered with ICICI).
- Autostart: the Startup-folder file `NIFTY-Trading-Stack.cmd` runs `start_stack.ps1` at logon.

The spare home PC is **not used**; its scheduled task must stay disabled. Only ONE machine may run live jobs at a time.
**Never run `deploy\switch_laptop_to_viewer.ps1` on the main laptop** unless the owner sets up a server again, and never
during market hours (09:15 to 15:30).

### Setting up a home server PC (optional; not in use)
1. The project folder was copied from the main laptop. It contains `ml_env/`, `node_modules/` and `.env`, and has the
   `tools/` folder (bundled Node) next to it.
2. Python **3.11** must be installed (python.org, "Add to PATH").
3. In an **Administrator** PowerShell inside the project folder, run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\deploy\setup_home_server.ps1
   ```
   It checks everything, sets India time and never-sleep power settings, registers the power-on task, starts the app and
   verifies it.
4. Check: `http://127.0.0.1:3001/data/flow-status` (recorder) and `http://127.0.0.1:3001/scalp/signal` (scalping
   decision). Logs: `watchdog.log` and `ml_server.log`.
5. Tell the user to run `deploy\switch_laptop_to_viewer.ps1` on the MAIN laptop.

## Running things
- **Python:** run with the copied packages, e.g. `PYTHONPATH=ml_env/Lib/site-packages python -m ml_pipeline.<module>`.
- **Start the stack:** `start_stack.ps1`. It is idempotent and finds Python via `local_python.txt` / `py -3.11`.
- **Research and status docs:**
  - `docs/SCALP_RESEARCH.md`: all pre-registrations and results, Parts A–O.
  - `docs/SCALPING_DASHBOARD.md`
  - `docs/BREEZE_SETUP.md`: ICICI history.
  - `docs/ORACLE_DEPLOY.md`: cloud option, not used because there is no credit card.

## Scalping status (25 Nov 2026)
- **Price history:** every idea tested on it has failed:
  - 9 rules;
  - the minute ML model (Part M), whose skill is volatility only;
  - the straddle (Part N).
- **The open route is the order-flow model** (`ml_pipeline/orderflow_features.py`, Parts I–L + O):
  - per-second Angel order-book data since 25 Nov;
  - trains on ATM ±2 strikes, tests and trades ATM only;
  - ₹10 / ₹15 / ₹20 targets;
  - verdict looks after 10 / 20 / 30 test sessions, about 15 Dec / 30 Dec / 13 Jan if no trading day is missed.
- **Practice mode P1** is visible on `/scalping`, labelled "NOT PROVEN", paper only.
- **ICICI Breeze** (`ml_pipeline/breeze_history.py`) has 1-second history of expired NIFTY options. It is being
  downloaded on the main laptop, newest days first, about 19 days per day of downloading. New tests on it must be
  pre-registered before any analysis.
