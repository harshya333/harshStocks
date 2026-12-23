"""
Daily backup of the data that cannot be downloaded again.

What: data/flow_1s (per-second order book, our own recording), data/breeze_1s (finished ICICI days),
      data/live_shadow (Part U), a daily compressed snapshot of the small database tables that cannot be rebuilt
      (paper trades, per-minute flow, predictions, news, participant OI, option snapshots), and once a week a
      compressed snapshot of the whole db/custom.db (about 620 MB raw), kept as db/custom_full_latest.db.gz.
Where: every folder listed in backup_targets.json (project root), e.g. a OneDrive folder or a pen drive:
      {"targets": ["C:\\\\Users\\\\me\\\\OneDrive\\\\NIFTY_backup"]}
How: copy to a temporary name, verify size + SHA-256, then rename. A file already backed up with the same size and hash
     is skipped. Nothing is deleted at the destination; only the weekly full-database file is replaced by the next
     verified one. Runs after the close (EOD job) and on demand:
         python -m ml_pipeline.data_backup run | status
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from .config import PROJECT_ROOT

logger = logging.getLogger("DataBackup")

CONFIG = PROJECT_ROOT / "backup_targets.json"
STATE = PROJECT_ROOT / "data" / "backup_state.json"
DB = PROJECT_ROOT / "db" / "custom.db"
BIG_TABLES = ("option_candles", "option_eod", "candles", "futures_candles")   # re-downloadable, too big for daily copies
FULL_EVERY_DAYS = 7
GIT_MAX_FILE_MB = 95          # GitHub refuses files over 100 MB: such files go only to plain-folder targets
GIT_BRANCH = "data-backup"
SOURCES = [("flow_1s", PROJECT_ROOT / "data" / "flow_1s", "*.csv.gz"),
           ("live_shadow", PROJECT_ROOT / "data" / "live_shadow", "*.pkl")]
BREEZE = PROJECT_ROOT / "data" / "breeze_1s"


def _specs() -> Dict[str, List[str]]:
    """{folder: patterns}. A target is a folder path, or {"path": folder, "only": ["db/custom_full_*"]} to take only
    the files whose backup path matches one of the patterns (fnmatch)."""
    try:
        out = {}
        for t in json.loads(CONFIG.read_text(encoding="utf-8")).get("targets", []):
            if isinstance(t, str):
                out[t] = ["*"]
            else:
                out[t["path"]] = list(t.get("only") or ["*"])
        return out
    except Exception:
        return {}


def targets() -> List[Path]:
    return [Path(t) for t in _specs()]


def _accepts(t: Path, rel: str) -> bool:
    import fnmatch
    return any(fnmatch.fnmatch(rel, pat) for pat in _specs().get(str(t), ["*"]))


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _files(today: str) -> List[tuple]:
    """(relative path, source file). Today's recording is included only after the close (it is still growing)."""
    out = []
    after_close = datetime.now().strftime("%H:%M") >= "15:35" or datetime.now().weekday() >= 5
    for name, d, pat in SOURCES:
        for p in sorted(d.glob(pat)) if d.exists() else []:
            if p.name.startswith(today) and not after_close:
                continue
            out.append((f"{name}/{p.name}", p))
    if BREEZE.exists():
        for day in sorted(BREEZE.iterdir()):
            if day.is_dir() and (day / "_complete").exists():
                for p in sorted(day.iterdir()):
                    if p.is_file():
                        out.append((f"breeze_1s/{day.name}/{p.name}", p))
    return out


def _copy_verified(src: Path, dest: Path, sha: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    shutil.copyfile(src, tmp)
    if tmp.stat().st_size != src.stat().st_size or _sha(tmp) != sha:
        raise IOError(f"verification failed for {dest}")
    tmp.replace(dest)


def _db_snapshot(full: bool) -> Path:
    """Consistent copy of the live SQLite database (sqlite backup API, safe while the server writes), gzipped.
    full=False drops the big re-downloadable tables first."""
    import gzip
    d = Path(tempfile.mkdtemp())
    out = d / "custom.db"
    src = sqlite3.connect(str(DB), timeout=30)
    dst = sqlite3.connect(str(out))
    with dst:
        src.backup(dst)
    src.close()
    if not full:
        for t in BIG_TABLES:
            dst.execute(f'DROP TABLE IF EXISTS "{t}"')
        dst.commit()
        dst.execute("VACUUM")
    dst.close()
    gz = d / "custom.db.gz"
    with open(out, "rb") as f, gzip.open(gz, "wb", compresslevel=6) as g:
        shutil.copyfileobj(f, g)
    out.unlink()
    return gz


def _full_due(tg: List[Path]) -> bool:
    for t in tg:
        if (t / ".git").exists() or not _accepts(t, "db/custom_full_latest.db.gz"):
            continue                       # too big for GitHub: only plain-folder targets take the full database
        try:
            man = json.loads((t / "_manifest.json").read_text(encoding="utf-8"))
            at = man.get("db/custom_full_latest.db.gz", {}).get("copied_at")
            if not at or (datetime.now() - datetime.fromisoformat(at)).days >= FULL_EVERY_DAYS:
                return True
        except Exception:
            return True
    return False


def run() -> Dict:
    tg = targets()
    res = {"at": datetime.now().isoformat(timespec="seconds"), "targets": [str(t) for t in tg], "copied": 0,
           "skipped": 0, "mb": 0.0, "ok": True, "error": None}
    if not tg:
        res.update(ok=None, error="no backup target configured (backup_targets.json)")
        _save_state(res)
        return res
    today = datetime.now().date().isoformat()
    try:
        files = _files(today)
        snaps = []
        if DB.exists():
            snaps.append(_db_snapshot(full=False))
            files.append((f"db/small_{datetime.now():%Y%m%d}.db.gz", snaps[-1]))
            if _full_due(tg):
                snaps.append(_db_snapshot(full=True))
                files.append(("db/custom_full_latest.db.gz", snaps[-1]))
        for t in tg:
            if not t.exists():
                t.mkdir(parents=True, exist_ok=True)
            mpath = t / "_manifest.json"
            man = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}
            is_git = (t / ".git").exists()
            for rel, src in files:
                if not _accepts(t, rel):
                    continue
                size = src.stat().st_size
                if is_git and size > GIT_MAX_FILE_MB * 1e6:
                    res.setdefault("too_big_for_git", []).append(rel)
                    continue
                known = man.get(rel)
                dest = t / rel
                if known and known["size"] == size and dest.exists() and dest.stat().st_size == size \
                        and known.get("mtime") == src.stat().st_mtime:
                    res["skipped"] += 1
                    continue
                sha = _sha(src)
                if known and known["size"] == size and known["sha256"] == sha and dest.exists():
                    man[rel] = {**known, "mtime": src.stat().st_mtime}
                    res["skipped"] += 1
                    continue
                if dest.exists() and known is None:          # never overwrite a file this backup did not write
                    dest = dest.with_name(dest.name + f".{datetime.now():%Y%m%d%H%M%S}")
                _copy_verified(src, dest, sha)
                man[rel] = {"size": size, "sha256": sha, "mtime": src.stat().st_mtime,
                            "copied_at": datetime.now().isoformat(timespec="seconds")}
                res["copied"] += 1
                res["mb"] += size / 1e6
                mpath.write_text(json.dumps(man, indent=0), encoding="utf-8")     # progress survives a crash
            mpath.write_text(json.dumps(man, indent=0), encoding="utf-8")
            if is_git:
                try:
                    res.setdefault("git", {})[str(t)] = _git_publish(t)
                except Exception as e:                   # other targets still run; reported as failed
                    res.setdefault("git", {})[str(t)] = {"error": str(e)[:300]}
                    res.update(ok=False, error=str(e)[:300])
                    logger.warning("backup push failed: %s", e)
    except Exception as e:
        res.update(ok=False, error=str(e)[:300])
        logger.warning("backup failed: %s", e)
    finally:
        for sp in locals().get("snaps", []):
            shutil.rmtree(sp.parent, ignore_errors=True)
    res["mb"] = round(res["mb"], 1)
    _save_state(res)
    logger.info("backup: %s copied, %s already there, %.1f MB, ok=%s", res["copied"], res["skipped"], res["mb"], res["ok"])
    return res


def _git(t: Path, *args: str, timeout: int = 120):
    import os
    import subprocess
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    return subprocess.run(["git", "-C", str(t), "-c", "user.name=NIFTY backup", "-c", "user.email=backup@localhost",
                           *args], capture_output=True, text=True, timeout=timeout, env=env,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _git_publish(t: Path) -> Dict:
    """Commit the backup folder and push its branch. Never forces, never rewrites history; a failed push raises so
    the backup is reported as failed (the files stay committed locally and go up with the next push)."""
    _git(t, "add", "-A")
    st = _git(t, "status", "--porcelain")
    committed = False
    if st.stdout.strip():
        c = _git(t, "commit", "-q", "-m", f"backup {datetime.now():%Y-%m-%d %H:%M}")
        if c.returncode != 0:
            raise IOError(f"git commit failed: {(c.stderr or c.stdout)[:200]}")
        committed = True
    p = _git(t, "push", "-q", "origin", GIT_BRANCH, timeout=1800)
    if p.returncode != 0:
        raise IOError(f"git push failed (sign in to GitHub once in a terminal?): {(p.stderr or p.stdout).strip()[:200]}")
    return {"committed": committed, "pushed": True}


def _save_state(res: Dict) -> None:
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(res, indent=1), encoding="utf-8")
    except Exception:
        pass


def status() -> Dict:
    tg = targets()
    try:
        last = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        last = {}
    behind = 0
    if tg:
        sessions = sorted(p.name[:10] for p in (PROJECT_ROOT / "data" / "flow_1s").glob("*.csv.gz"))
        today = datetime.now().date().isoformat()
        for t in tg:
            if not _accepts(t, "flow_1s/x.csv.gz"):
                continue
            try:
                man = json.loads((t / "_manifest.json").read_text(encoding="utf-8"))
            except Exception:
                man = {}
            missing = [d for d in sessions if d < today and f"flow_1s/{d}.csv.gz" not in man]
            behind = max(behind, len(missing))
    return {"configured": bool(tg), "targets": [str(t) for t in tg], "last_run": last.get("at"),
            "last_ok": last.get("ok"), "last_error": last.get("error"), "last_copied": last.get("copied"),
            "days_behind": behind}


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    print(json.dumps(run() if cmd == "run" else status(), indent=1))
