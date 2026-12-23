"""
ML Server Watchdog — Auto-restarts ML server if it crashes or gets killed.
Run this ONCE and it keeps the server alive permanently.

Usage:
  python ml_server_watchdog.py

It will:
1. Start the ML API server on port 3001
2. Monitor it every 10 seconds
3. Auto-restart if it dies (with 15s cooldown)
4. Log all restarts to watchdog.log
"""

import gzip
import shutil
import subprocess
import sys
import os
import time
import signal
import logging
from datetime import datetime
from pathlib import Path

# Setup
PROJECT_ROOT = Path(__file__).resolve().parent
LOG_FILE = PROJECT_ROOT / "watchdog.log"
# Python 3.11 that runs the server: local_python.txt (written by deploy/setup_home_server.ps1) > the Python running
# this watchdog. Portable across PCs (no hard-coded user folder).
_lp = PROJECT_ROOT / "local_python.txt"
PYTHON_EXE = _lp.read_text(encoding="utf-8").strip() if _lp.exists() else sys.executable
ML_ENV_PACKAGES = str(PROJECT_ROOT / "ml_env" / "Lib" / "site-packages")

# Logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] WATCHDOG: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger("Watchdog")

# Globals
server_process = None
restart_count = 0
MAX_RESTARTS_PER_HOUR = 20
restart_timestamps = []

# ml_server.log rotation. The server writes to an inherited file handle, so the file can only be rotated while no
# server is running: at every (re)start, and by one planned restart on a weekend day when the file is too big.
SERVER_LOG = PROJECT_ROOT / "ml_server.log"
LOG_ARCHIVE_DIR = PROJECT_ROOT / "logs"
ROTATE_BYTES = 10 * 1024 * 1024
log_handle = None
weekend_rotation_day = None


def rotate_server_log():
    """Gzip ml_server.log into logs/ml_server_<time>.log.gz when it is over ROTATE_BYTES (nothing is deleted)."""
    global log_handle
    try:
        if log_handle is not None:
            log_handle.close()
            log_handle = None
        if not SERVER_LOG.exists() or SERVER_LOG.stat().st_size < ROTATE_BYTES:
            return
        LOG_ARCHIVE_DIR.mkdir(exist_ok=True)
        dest = LOG_ARCHIVE_DIR / f"ml_server_{datetime.now():%Y%m%d-%H%M%S}.log.gz"
        with open(SERVER_LOG, "rb") as src, gzip.open(dest, "wb") as out:
            shutil.copyfileobj(src, out)
        SERVER_LOG.unlink()
        logger.info("Rotated ml_server.log -> %s", dest.name)
    except Exception as e:
        logger.warning("ml_server.log rotation failed (server continues): %s", e)


def weekend_rotation_due() -> bool:
    """One planned restart on a Saturday/Sunday (market closed) if ml_server.log is over the limit."""
    now = datetime.now()
    try:
        big = SERVER_LOG.exists() and SERVER_LOG.stat().st_size >= ROTATE_BYTES
    except OSError:
        big = False
    return now.weekday() >= 5 and big and weekend_rotation_day != now.date()


def start_server():
    """Start the ML API server as a subprocess."""
    global server_process, restart_count, log_handle, server_started_at
    
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{ML_ENV_PACKAGES};{PROJECT_ROOT}"
    
    logger.info("Starting ML server (restart #%d)...", restart_count)
    
    # V10: Don't capture stdout — let ML server log freely to console
    # Capturing stdout with PIPE can cause buffer deadlock and block the server
    rotate_server_log()
    log_file = open(SERVER_LOG, "a", encoding="utf-8")
    log_handle = log_file
    
    # V10: Set a larger buffer and flush immediately to prevent hangs
    env["PYTHONUNBUFFERED"] = "1"
    # Laptop VIEWER MODE (after the switch to the Oracle server, deploy/upload_data.ps1): no live jobs here,
    # so the laptop never records or paper-trades in parallel with the server.
    if (PROJECT_ROOT / "LAPTOP_VIEWER_MODE").exists():
        env["ML_DISABLE_FEEDER"] = "1"
        logger.info("Viewer mode: live jobs disabled on this laptop (the Oracle server runs them)")
    
    server_process = subprocess.Popen(
        [PYTHON_EXE, "-m", "ml_pipeline.api_server"],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    
    server_started_at = time.time()
    restart_count += 1
    restart_timestamps.append(time.time())
    
    # Clean old timestamps (keep last hour only)
    cutoff = time.time() - 3600
    restart_timestamps[:] = [t for t in restart_timestamps if t > cutoff]
    
    logger.info("ML server started (PID=%d)", server_process.pid)
    return server_process


# ── recording guard (22 Dec 2026) ────────────────────────────────────────────
BOOT_GRACE_SEC = 240          # a cold start took 60-100 s: no "unresponsive" kill before this
RECORDING_STALL_SEC = 300     # server answers but no price has arrived for this long in the session -> restart it
STALL_RESTART_GAP_SEC = 900   # at most one such restart per 15 minutes
MAX_STALL_RESTARTS_PER_DAY = 6
WAKE_GAP_SEC = 60             # a 10 s wait that took this long means the laptop slept
server_started_at = 0.0
last_wake_at = 0.0
last_stall_restart = 0.0
stall_restarts = {"day": None, "n": 0}
keeping_awake = False


def keep_awake(now: datetime) -> bool:
    """Ask Windows not to idle-sleep on weekdays 09:00-15:35. A closed lid or an empty battery still wins."""
    global keeping_awake
    want = now.weekday() < 5 and (9, 0) <= (now.hour, now.minute) < (15, 35)
    if sys.platform == "win32" and want != keeping_awake:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(
            ctypes.c_uint(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if want else 0)))
        logger.info("Keep-awake %s", "ON (market hours)" if want else "OFF")
        keeping_awake = want
    return want


def recording_stalled(now: datetime, st: dict, quiet_since: float) -> bool:
    """Pure rule (unit-tested): in the session, the stream should be live, yet no price for RECORDING_STALL_SEC.
    `quiet_since` = the latest of server start and wake-up, so a fresh start always gets its full time."""
    if not (now.weekday() < 5 and (9, 16) <= (now.hour, now.minute) <= (15, 28)):
        return False
    if not st.get("market_window"):               # exchange holiday, recognised by the stream itself
        return False
    session_open = now.replace(hour=9, minute=15, second=0, microsecond=0).timestamp()
    last = max(float(st.get("last_tick_at") or 0), quiet_since, session_open)
    return now.timestamp() - last > RECORDING_STALL_SEC


def internet_up() -> bool:
    import socket
    try:
        socket.create_connection(("smartapisocket.angelone.in", 443), timeout=5).close()
        return True
    except OSError:
        return False


def needs_recording_restart(now: datetime) -> bool:
    """A restart cannot help without internet, so the connection is checked last."""
    if stall_restarts["day"] != now.date():
        stall_restarts.update(day=now.date(), n=0)
    if stall_restarts["n"] >= MAX_STALL_RESTARTS_PER_DAY:
        return False
    if (PROJECT_ROOT / "LAPTOP_VIEWER_MODE").exists() or now.timestamp() - last_stall_restart < STALL_RESTART_GAP_SEC:
        return False
    try:
        import json
        import urllib.request
        with urllib.request.urlopen("http://127.0.0.1:3001/stream/status", timeout=10) as resp:
            st = json.loads(resp.read())
    except Exception:
        return False
    return recording_stalled(now, st, max(server_started_at, last_wake_at)) and internet_up()


def stop_leftover_server():
    """A server left behind by an earlier watchdog still holds port 3001: the new one would start its recorder, fail
    to open the port and exit, again and again. Only a process running ml_pipeline.api_server is stopped."""
    if sys.platform != "win32":
        return
    cmd = ("Get-NetTCPConnection -LocalPort 3001 -State Listen -ErrorAction SilentlyContinue | "
           "Select-Object -Expand OwningProcess -Unique | ForEach-Object { "
           "$p = Get-CimInstance Win32_Process -Filter \"ProcessId=$_\"; "
           "if ($p.CommandLine -like '*ml_pipeline.api_server*') { Stop-Process -Id $_ -Force; $_ } }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=60,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
        if out:
            logger.info("Stopped a leftover ML server (PID %s)", out)
            time.sleep(3)
    except Exception as e:
        logger.warning("Leftover-server check failed: %s", e)


def stop_server():
    if server_process and server_process.poll() is None:
        server_process.terminate()
        try:
            server_process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server_process.kill()


def check_restart_limit():
    """Prevent restart storm — max 20 restarts per hour."""
    cutoff = time.time() - 3600
    recent = [t for t in restart_timestamps if t > cutoff]
    if len(recent) >= MAX_RESTARTS_PER_HOUR:
        logger.error("TOO MANY RESTARTS (%d in last hour) — waiting 5 minutes, then trying again", len(recent))
        return False
    return True


def is_server_alive():
    """Check if the server process is still running."""
    if server_process is None:
        return False
    return server_process.poll() is None


def health_check():
    """HTTP health check on port 3001."""
    try:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:3001/health", method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                return True
    except Exception:
        pass
    return False


def graceful_shutdown(signum, frame):
    """Handle Ctrl+C gracefully."""
    global server_process
    logger.info("Watchdog shutting down (signal=%d)...", signum)
    if server_process and server_process.poll() is None:
        server_process.terminate()
        try:
            server_process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server_process.kill()
    logger.info("Watchdog stopped.")
    sys.exit(0)


def only_instance() -> bool:
    """Two watchdogs would stop each other's server. Windows frees the mutex when this process ends."""
    if sys.platform != "win32":
        return True
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    only_instance.handle = k.CreateMutexW(None, False, "Local\\NIFTY-ML-Watchdog")
    return ctypes.get_last_error() != 183            # ERROR_ALREADY_EXISTS


def main():
    global server_process, weekend_rotation_day, last_wake_at, last_stall_restart
    
    signal.signal(signal.SIGINT, graceful_shutdown)
    signal.signal(signal.SIGTERM, graceful_shutdown)
    
    logger.info("=" * 60)
    logger.info("ML Server Watchdog started at %s", datetime.now().isoformat())
    logger.info("Python: %s", PYTHON_EXE)
    logger.info("Project: %s", PROJECT_ROOT)
    logger.info("=" * 60)
    
    if not only_instance():
        logger.info("Another watchdog is already running — this one stops")
        return
    # Initial start
    stop_leftover_server()
    keep_awake(datetime.now())
    start_server()
    
    # Give server time to boot (ML model loading + first Angel One fetch can take 30s+)
    logger.info("Waiting 30s for ML server to boot...")
    time.sleep(30)
    
    # Monitor loop
    consecutive_failures = 0
    
    while True:
        try:
            keep_awake(datetime.now())
            if not is_server_alive():
                exit_code = server_process.returncode if server_process else "unknown"
                logger.warning("ML server DIED (exit_code=%s) — restarting...", exit_code)
                
                if not check_restart_limit():
                    time.sleep(300)          # never give up for the day (it used to exit here)
                    continue
                
                time.sleep(15)  # Cooldown before restart
                start_server()
                time.sleep(30)  # Wait for boot (model load + API login)
                consecutive_failures = 0
                
            elif not health_check():
                consecutive_failures += 1
                logger.warning("Health check failed (%d consecutive)", consecutive_failures)
                
                if consecutive_failures >= 6 and time.time() - server_started_at > BOOT_GRACE_SEC:
                    logger.warning("Server unresponsive for 60s — force restarting...")
                    if server_process and server_process.poll() is None:
                        server_process.terminate()
                        try:
                            server_process.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            server_process.kill()
                    
                    if not check_restart_limit():
                        time.sleep(300)
                        continue
                    
                    time.sleep(15)
                    start_server()
                    time.sleep(30)
                    consecutive_failures = 0
            else:
                if consecutive_failures > 0:
                    logger.info("Health check recovered after %d failures", consecutive_failures)
                consecutive_failures = 0
                if needs_recording_restart(datetime.now()):
                    last_stall_restart = time.time()
                    stall_restarts["n"] += 1
                    logger.warning("No prices for %d min in market hours although the internet works — restarting the "
                                   "ML server", RECORDING_STALL_SEC // 60)
                    stop_server()
                    start_server()
                    time.sleep(30)
                elif weekend_rotation_due():
                    weekend_rotation_day = datetime.now().date()
                    logger.info("Planned weekend restart to rotate ml_server.log")
                    server_process.terminate()
                    try:
                        server_process.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        server_process.kill()
                        server_process.wait(timeout=10)
                    start_server()
                    time.sleep(30)
            
            t0 = time.time()
            time.sleep(10)  # Check every 10 seconds
            if time.time() - t0 > WAKE_GAP_SEC:                 # the laptop slept during this wait
                last_wake_at = time.time()
                consecutive_failures = 0
                logger.info("Laptop woke up after %.0f min", (last_wake_at - t0) / 60)
            
        except KeyboardInterrupt:
            graceful_shutdown(2, None)
        except Exception as e:
            logger.error("Watchdog error: %s", e)
            time.sleep(10)


if __name__ == "__main__":
    main()

