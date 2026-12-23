"""
Angel One SmartAPI Python Client
Handles TOTP authentication, token caching, historical candle downloading,
and live quote fetching for NIFTY & Options.
"""

import time
import json
import base64
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import requests
import pyotp
import pandas as pd
from .config import API_KEY, CLIENT_CODE, PASSWORD, TOTP_SECRET, BASE_URL

logger = logging.getLogger("AngelClient")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

# Session lifetime. Angel's JWT carries an "exp" claim (seconds since epoch). We reuse the session
# until REFRESH_MARGIN_SEC before that, never longer than MAX_SESSION_SEC, and always log in afresh
# on a new calendar day. If "exp" cannot be read we fall back to the old 10-minute rule.
FALLBACK_SESSION_SEC = 600
REFRESH_MARGIN_SEC = 1800
MAX_SESSION_SEC = 24 * 3600
_TOKEN_ERROR_MARKERS = ("AG8001", "AG8002", "AG8003", "Invalid Token", "Token Expired", "invalid token")


def jwt_exp(token: Optional[str]) -> Optional[float]:
    """Read the "exp" claim from a JWT without verifying it (we only need the time). None if unreadable."""
    try:
        raw = token.split(" ")[-1]
        payload = raw.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        exp = json.loads(base64.urlsafe_b64decode(payload.encode()).decode()).get("exp")
        return float(exp) if exp else None
    except Exception:
        return None


def session_expiry(token: Optional[str], now: float) -> float:
    """Time at which we stop reusing this session."""
    exp = jwt_exp(token)
    if exp is None or exp - REFRESH_MARGIN_SEC <= now:
        return now + FALLBACK_SESSION_SEC
    return min(exp - REFRESH_MARGIN_SEC, now + MAX_SESSION_SEC)


def is_token_error(resp) -> bool:
    """True if an Angel REST response says the session is no longer valid."""
    try:
        if resp.status_code == 401:
            return True
        text = resp.text[:500]
        return any(m in text for m in _TOKEN_ERROR_MARKERS)
    except Exception:
        return False

class AngelClient:
    def __init__(self):
        self.jwt_token: Optional[str] = None
        self.feed_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self.token_expiry: float = 0.0
        self.login_day: Optional[str] = None
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": "192.168.168.96",
            "X-ClientPublicIP": "192.168.168.96",
            "X-MACAddress": "00:00:00:00:00:00",
            "X-PrivateKey": API_KEY,
        }

    def login(self) -> bool:
        """Authenticate with Angel One using TOTP"""
        try:
            totp = pyotp.TOTP(TOTP_SECRET).now()
            payload = {
                "clientcode": CLIENT_CODE,
                "password": PASSWORD,
                "totp": totp
            }
            logger.info("Attempting Angel One login with client: %s", CLIENT_CODE)
            resp = requests.post(
                f"{BASE_URL}/rest/auth/angelbroking/user/v1/loginByPassword",
                headers=self.headers,
                json=payload,
                timeout=15
            )

            res_json = resp.json()
            if res_json.get("status") and res_json.get("data"):
                self.jwt_token = res_json["data"]["jwtToken"]
                self.feed_token = res_json["data"]["feedToken"]
                self.refresh_token = res_json["data"]["refreshToken"]
                now = time.time()
                self.token_expiry = session_expiry(self.jwt_token, now)
                self.login_day = datetime.now().strftime("%Y-%m-%d")
                logger.info("Angel One Login Successful! Session reused until %s",
                            datetime.fromtimestamp(self.token_expiry).strftime("%Y-%m-%d %H:%M"))
                return True
            else:
                logger.error("Login failed: %s (%s)", res_json.get("message"), res_json.get("errorCode"))
                return False
        except Exception as e:
            logger.error("Exception during Angel One login: %s", e)
            return False

    def ensure_token(self) -> bool:
        """Check token freshness and re-authenticate if expired"""
        if (self.jwt_token and time.time() < self.token_expiry
                and self.login_day == datetime.now().strftime("%Y-%m-%d")):
            return True
        return self.login()

    def get_auth_headers(self) -> Dict[str, str]:
        h = self.headers.copy()
        h["Authorization"] = f"Bearer {self.jwt_token}"
        return h

    def fetch_historical_candles(
        self,
        symbol: str,
        symbol_token: str,
        interval: str = "FIVE_MINUTE",
        days: int = 90,
        exchange: str = "NSE"
    ) -> pd.DataFrame:
        """
        Fetch historical candles in chunks (Angel One restricts candle count per request).
        interval options: ONE_MINUTE, FIVE_MINUTE, ONE_DAY
        """
        if not self.ensure_token():
            logger.error("Cannot fetch candles without active session")
            return pd.DataFrame()

        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        chunk_days = 25 if interval == "FIVE_MINUTE" else (5 if interval == "ONE_MINUTE" else 90)

        all_candles = []
        cur_start = start_date

        while cur_start < end_date:
            cur_end = min(cur_start + timedelta(days=chunk_days), end_date)
            from_str = cur_start.strftime("%Y-%m-%d 09:15")
            to_str = cur_end.strftime("%Y-%m-%d 15:30")

            payload = {
                "exchange": exchange,
                "symboltoken": symbol_token,
                "interval": interval,
                "fromdate": from_str,
                "todate": to_str
            }

            for attempt in range(4):
                try:
                    logger.info("Fetching %s candles (%s) from %s to %s (attempt %d)", symbol, interval, from_str, to_str, attempt + 1)
                    resp = requests.post(
                        f"{BASE_URL}/rest/secure/angelbroking/historical/v1/getCandleData",
                        headers=self.get_auth_headers(),
                        json=payload,
                        timeout=20
                    )

                    if is_token_error(resp):
                        logger.warning("Token rejected during fetch, re-authenticating...")
                        self.jwt_token = None
                        if self.ensure_token():
                            time.sleep(1.0)
                            continue

                    if resp.status_code == 403 or "exceeding access rate" in resp.text:
                        cooldown = 5.0 * (attempt + 1)  # V9: backoff 5s,10s,15s,20s
                        logger.warning("Rate limit hit, cooling down %.0fs (attempt %d)...", cooldown, attempt + 1)
                        time.sleep(cooldown)
                        continue

                    res_json = resp.json()
                    if res_json.get("status") and res_json.get("data"):
                        for c in res_json["data"]:
                            if len(c) >= 6:
                                all_candles.append({
                                    "timestamp": c[0],
                                    "open": float(c[1]),
                                    "high": float(c[2]),
                                    "low": float(c[3]),
                                    "close": float(c[4]),
                                    "volume": float(c[5]) if len(c) > 5 else 0.0,
                                    "oi": float(c[6]) if len(c) > 6 else 0.0
                                })
                        break
                    else:
                        logger.warning("No data for period %s - %s: %s", from_str, to_str, res_json.get("message"))
                        break

                except Exception as e:
                    logger.error("Failed to fetch chunk %s - %s: %s", from_str, to_str, e)
                    time.sleep(2.0)

            cur_start = cur_end + timedelta(days=1)
            time.sleep(3.0)  # V9: 3s between chunks to avoid rate limits

        if not all_candles:
            return pd.DataFrame()

        df = pd.DataFrame(all_candles)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df = df.drop_duplicates(subset=['timestamp']).sort_values('timestamp').reset_index(drop=True)
        logger.info("Total %d historical candles retrieved for %s (%s)", len(df), symbol, interval)
        return df

    def fetch_nifty_futures_volume(self, days: int = 5) -> pd.DataFrame:
        """
        V5/V6: Fetch NIFTY Futures candles from NFO for real volume data.
        NIFTY index (NSE:99926000) always has 0 volume.
        NIFTY Futures (NFO) has real traded volume.
        """
        from .config import NIFTY_FUT_TOKEN, NIFTY_FUT_SYMBOL
        logger.info("Fetching NIFTY Futures volume data (%s, %d days)", NIFTY_FUT_SYMBOL, days)
        return self.fetch_historical_candles(
            symbol=NIFTY_FUT_SYMBOL,
            symbol_token=NIFTY_FUT_TOKEN,
            interval="FIVE_MINUTE",
            days=days,
            exchange="NFO",
        )

    def fetch_full_futures_history(self, days: int = 90) -> pd.DataFrame:
        """V6: Backfill up to 90 days of NIFTY Futures 5-minute candles."""
        return self.fetch_nifty_futures_volume(days=days)

    @staticmethod
    def get_active_nifty_futures_token() -> tuple:
        """
        V5: Download Angel One ScripMaster and find current active NIFTY Futures token.
        Returns (token, symbol) for the nearest-expiry contract.
        """
        import datetime
        try:
            url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
            resp = requests.get(url, timeout=30)
            data = resp.json()
            df = pd.DataFrame(data)
            nifty_fut = df[
                (df['exch_seg'] == 'NFO') &
                (df['name'] == 'NIFTY') &
                (df['instrumenttype'] == 'FUTIDX')
            ].copy()
            nifty_fut['expiry_dt'] = pd.to_datetime(nifty_fut['expiry'], format='%d%b%Y', errors='coerce')
            today = datetime.datetime.now()
            active = nifty_fut[nifty_fut['expiry_dt'] >= today].sort_values('expiry_dt')
            if not active.empty:
                row = active.iloc[0]
                logger.info("Active NIFTY Futures: %s (token=%s, expiry=%s)", row['symbol'], row['token'], row['expiry'])
                return str(row['token']), str(row['symbol'])
        except Exception as e:
            logger.error("ScripMaster fetch failed: %s", e)
        return "61471", "NIFTY23NOV26FUT"  # Fallback

    def get_ltp(self, exchange: str, tradingsymbol: str, symbol_token: str) -> Optional[float]:
        """Fetch real-time LTP quote"""
        if not self.ensure_token():
            return None

        payload = {
            "exchange": exchange,
            "tradingsymbols": tradingsymbol,
            "symboltoken": symbol_token
        }

        try:
            resp = requests.post(
                f"{BASE_URL}/rest/secure/angelbroking/order/v1/getLTPData",
                headers=self.get_auth_headers(),
                json=payload,
                timeout=8
            )
            if is_token_error(resp):
                self.jwt_token = None
                return None
            data = resp.json()
            if data.get("status") and data.get("data"):
                item = data["data"]
                if isinstance(item, list) and len(item) > 0:
                    return float(item[0].get("ltp", 0.0))
                elif isinstance(item, dict):
                    return float(item.get("ltp", 0.0))
        except Exception as e:
            logger.error("Error fetching LTP for %s: %s", tradingsymbol, e)

        return None

