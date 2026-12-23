# ICICI Breeze (free) — setup for scalping research data

**Angel One stays the live data source.** Breeze needs a manual browser login every day (no automatic login like Angel's
TOTP), so it cannot run the unattended live feed on the server, and switching the live feed would also restart the order-flow
data collection. Breeze is used only to download past data.

**Purpose:** download free second-by-second history of past NIFTY options from ICICI's Breeze API, so new scalping ideas
can be tested on many past days instead of waiting for live days. This is research data only. The app never places
orders through Breeze, and ATC is not affected.

**Limits:** Breeze has no order-book (buyer/seller depth) history, so the order-flow model still needs our own daily
recording. Whether Breeze really serves 1-second data for *expired* weekly options is **unconfirmed**; the first step
after setup is a small test (the "probe") that answers it.

## Your part (only you can do this — never share passwords or keys in chat)

1. **ICICI Direct account.** You need an ICICI Direct (ICICI Securities) trading account. If you don't have one, open it
   on icicidirect.com. Check their account charges yourself before opening. The Breeze API itself is free.
2. **Register a Breeze app** (one time):
   - Go to `https://api.icicidirect.com/apiuser/home` and log in with your ICICI Direct login.
   - Click **Register an App**. App name: anything (e.g. `nifty-research`). Redirect URL: `http://127.0.0.1`.
   - Open **View Apps** and note your **API Key** and **Secret Key**.
3. **Put the keys in `.env`** (the same file that holds the Angel keys). Open
   `C:\Users\HarshadP\Downloads\Stock\optionscorrectworking2\.env` in Notepad and add three lines at the end:
   ```
   BREEZE_API_KEY=your-api-key
   BREEZE_API_SECRET=your-secret-key
   BREEZE_SESSION_TOKEN=todays-session-token
   ```
4. **Get today's session token** (needed once per day while downloading):
   - Open `https://api.icicidirect.com/apiuser/login?api_key=YOUR_API_KEY` in your browser. If the key contains
     symbols such as `+` or `/`, they must be URL-encoded (`+` → `%2B`, `/` → `%2F`, `=` → `%3D`).
   - Log in (password + OTP). The browser then goes to `http://127.0.0.1/?apisession=12345678` (the page itself may
     show an error; that is normal).
   - Copy the number after `apisession=` into `BREEZE_SESSION_TOKEN=` in `.env` and save.
5. Tell Claude **"Breeze ready"**.

## What happens next (Claude's part)

1. ~~Install the official free SDK~~ — done 25 Nov 2026: `breeze-connect` 1.0.69 in `ml_env_breeze/` (kept apart from the
   live app's packages).
2. **Probe** (about 12 API calls): `python -m ml_pipeline.breeze_history probe`. It checks 1-second and 1-minute data for
   expired NIFTY weekly options on a recent day, a day about 3 months back and the oldest day we have, plus the future
   and the index. Result: `ml_pipeline/models/breeze_probe.json`.
3. **If 1-second data exists:** pre-register the research tests (written and committed before any download is analysed),
   then download, newest days first: `python -m ml_pipeline.breeze_history download`. Breeze allows 5,000 calls a day,
   and one trading day needs about 250 calls (near future + CE/PE of every strike that was ATM). So:
   - about **19 trading days of history per day of downloading**;
   - the newest **60 days in about 4 days**;
   - a full year in about 15 days.

   You'd paste a fresh session token each day it runs. Progress: `python -m ml_pipeline.breeze_history status`.
   Files go to `data/breeze_1s/` (not committed to git).
4. **If 1-second data does not exist:** we stop there. 1-minute data adds little over what Angel already gave us
   (Parts M and N of `docs/SCALP_RESEARCH.md`).
