# Data access rules (Project Owner, 16 Dec 2026, 01:45; measured on disk at 01:40)

Purpose: keep never-seen data never-seen, so that any future PASS is judged on data nobody has looked at.

## Allowed for exploration and development (already analysed by earlier Parts)
- `data/history_bench/*.pkl`: 132 Breeze 1-second days, 2026-05-14 .. 2026-11-23 (Parts AI, AW–AZ, BF, BK and others).
- `data/breeze_1s/<day>/` folders dated **2026-05-14 or later** (84 complete "other" days to 2026-12-04, plus the 57
  Reserve-A days 2026-09-01 .. 2026-11-23, which Parts BF, BK and BQ already opened).
- Recorder data from the live app (`data/flow_raw/<day>.csv.gz` and the recorder tables), 25 Nov – 15 Dec 2026.
- Daily tables in `db/custom.db` (option_eod bhavcopy from Jul 2024, candles, VIX, participant_oi, scalp_paper_trades)
  and `data/index_history/` (Yahoo daily 2007–2026): already used by Parts BL, BN, BO.
- Paper-trade records (`scalp_paper_trades`), forward-test running files (`data/lgb_shadow`, `data/day_memory`,
  `data/ae_money`, `data/candle_range`): read-only.

## Protected: never open or load the contents (listing names, sizes and `_complete` markers is fine)
- `data/breeze_1s/<day>/` folders dated **before 2026-05-14**. They are:
  - the Part BA extension days (2025-06-02 .. 2026-05-12 without Jan–Mar 2026; 30 complete today): the untouched
    validation set of the pre-registered BC-2 re-check, which runs once at 100 days;
  - the 2024–25 history days (2024-07-08 .. 2025-05-30; downloading, 0 complete): the future clean validation set for
    any new 2–20 minute hypothesis;
  - any other early folder.
- `data/history_bench_ext/` (BC-2's bench) and `data/breeze_bm/` (2024–25 expiry-day bars).
- Reserve-B (1 Jan – 31 Mar 2026): never download, never read (none is on disk).
- Anything recorded from 16 Dec 2026 on: the live forward-test period.

## Record what you read
List every day / file you loaded in your report (section 5). If a check needs protected data, stop and write what you
would need instead: the Project Owner decides.

## Correction (Project Owner, 16 Dec 2026, after A4's cycle-2 review)
The 2024–25 history set is not entirely unseen: on its **47 expiry days** Part BP read the index files and Part BM
read next-week ATM prices for 15:00–15:25. The **1-second option files of the non-expiry 2024–25 days** were never used
and are the clean validation set. Any test on 2024–25 must state which of the two it uses.
