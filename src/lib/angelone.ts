/**
 * Angel One SmartAPI Client for Next.js API routes
 * Handles authentication, historical data, intraday data, and live LTP.
 * Enhanced with intraday 5-min data for real-time option signals.
 */

import { authenticator } from "otplib";

// ─── Config ──────────────────────────────────────────────────────────────────

// Credentials come ONLY from .env (never hard-code them in source).
const API_KEY = process.env.API_KEY ?? "";
const CLIENT_CODE = process.env.CLIENT_CODE ?? "";
const PASSWORD = process.env.PASSWORD ?? "";
const TOTP_SECRET = process.env.TOTP_SECRET ?? "";
const BASE_URL = process.env.BASE_URL || "https://apiconnect.angelone.in";
if (!API_KEY || !CLIENT_CODE || !PASSWORD || !TOTP_SECRET) {
  console.error("[AngelOne] Missing API_KEY / CLIENT_CODE / PASSWORD / TOTP_SECRET in .env");
}

const HEADERS_BASE: Record<string, string> = {
  "Content-Type": "application/json",
  Accept: "application/json",
  "X-UserType": "USER",
  "X-SourceID": "WEB",
  "X-ClientLocalIP": "192.168.168.96",
  "X-ClientPublicIP": "192.168.168.96",
  "X-MACAddress": "00:00:00:00:00:00",
  "X-PrivateKey": API_KEY,
};

// ─── Instrument Tokens ───────────────────────────────────────────────────────

export interface Instrument {
  exchange: string;
  symboltoken: string;
  tradingsymbol: string;
  name: string;
  lotsize: number;
  optionSymbol?: string;
  isIndex: boolean;
}

export const INSTRUMENTS: Record<string, Instrument> = {
  NIFTY: {
    exchange: "NSE",
    symboltoken: "99926000",
    tradingsymbol: "Nifty 50",
    name: "NIFTY 50",
    lotsize: 1,
    optionSymbol: "NIFTY",
    isIndex: true,
  },
  BANKNIFTY: {
    exchange: "NSE",
    symboltoken: "99926009",
    tradingsymbol: "Nifty Bank",
    name: "Bank Nifty",
    lotsize: 1,
    optionSymbol: "BANKNIFTY",
    isIndex: true,
  },
  RELIANCE: {
    exchange: "NSE",
    symboltoken: "2885",
    tradingsymbol: "RELIANCE-EQ",
    name: "Reliance Industries",
    lotsize: 250,
    isIndex: false,
  },
  TCS: {
    exchange: "NSE",
    symboltoken: "11536",
    tradingsymbol: "TCS-EQ",
    name: "Tata Consultancy Services",
    lotsize: 150,
    isIndex: false,
  },
  INFY: {
    exchange: "NSE",
    symboltoken: "1594",
    tradingsymbol: "INFY-EQ",
    name: "Infosys",
    lotsize: 300,
    isIndex: false,
  },
  HDFCBANK: {
    exchange: "NSE",
    symboltoken: "1333",
    tradingsymbol: "HDFCBANK-EQ",
    name: "HDFC Bank",
    lotsize: 550,
    isIndex: false,
  },
  ICICIBANK: {
    exchange: "NSE",
    symboltoken: "4963",
    tradingsymbol: "ICICIBANK-EQ",
    name: "ICICI Bank",
    lotsize: 700,
    isIndex: false,
  },
  SBIN: {
    exchange: "NSE",
    symboltoken: "3045",
    tradingsymbol: "SBIN-EQ",
    name: "State Bank of India",
    lotsize: 750,
    isIndex: false,
  },
  WIPRO: {
    exchange: "NSE",
    symboltoken: "3787",
    tradingsymbol: "WIPRO-EQ",
    name: "Wipro",
    lotsize: 1500,
    isIndex: false,
  },
  ITC: {
    exchange: "NSE",
    symboltoken: "1660",
    tradingsymbol: "ITC-EQ",
    name: "ITC",
    lotsize: 1600,
    isIndex: false,
  },
  HINDUNILVR: {
    exchange: "NSE",
    symboltoken: "1394",
    tradingsymbol: "HINDUNILVR-EQ",
    name: "Hindustan Unilever",
    lotsize: 300,
    isIndex: false,
  },
  BAJFINANCE: {
    exchange: "NSE",
    symboltoken: "317",
    tradingsymbol: "BAJFINANCE-EQ",
    name: "Bajaj Finance",
    lotsize: 125,
    isIndex: false,
  },
};

export const SYMBOL_MAP = Object.keys(INSTRUMENTS);

// ─── OHLCV Data Type ─────────────────────────────────────────────────────────

export interface OHLCVRow {
  date: Date;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

// ─── Data Cache (reduced TTL for faster updates) ─────────────────────────────

const DAILY_CACHE_TTL = 30_000; // 30 seconds for daily data (was 60s)
const INTRADAY_CACHE_TTL = 8_000; // 8 seconds for intraday data
const dataCache = new Map<string, { timestamp: number; data: OHLCVRow[] }>();
const intradayCache = new Map<string, { timestamp: number; data: OHLCVRow[] }>();

// ─── Angel One Client ────────────────────────────────────────────────────────

let jwtToken: string | null = null;
let refreshToken: string | null = null;
let feedToken: string | null = null;
let tokenExpiry = 0;
let loggedIn = false;
let loginLock = false;
let loginAttempt = 0;
let lastError: string | null = null;

async function login(): Promise<boolean> {
  if (loginLock) {
    for (let i = 0; i < 30; i++) {
      await new Promise((r) => setTimeout(r, 500));
      if (!loginLock) return loggedIn;
    }
    return loggedIn;
  }

  loginLock = true;
  try {
    loginAttempt++;
    const totp = authenticator.generate(TOTP_SECRET);
    const headers = { ...HEADERS_BASE, Authorization: "" };
    const body = { clientcode: CLIENT_CODE, password: PASSWORD, totp };

    console.log(`[AngelOne] Login attempt #${loginAttempt}, TOTP generated`);

    const resp = await fetch(`${BASE_URL}/rest/auth/angelbroking/user/v1/loginByPassword`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(15_000),
    });

    const text = await resp.text();
    if (!text) {
      lastError = "Empty response from login API";
      loggedIn = false;
      console.error("[AngelOne] Login failed: empty response");
      return false;
    }

    let data: any;
    try {
      data = JSON.parse(text);
    } catch {
      lastError = `Non-JSON login response: ${text.slice(0, 100)}`;
      loggedIn = false;
      console.error("[AngelOne] Login failed: non-JSON response", text.slice(0, 200));
      return false;
    }

    if (data.status && data.data) {
      jwtToken = data.data.jwtToken;
      refreshToken = data.data.refreshToken;
      feedToken = data.data.feedToken;
      tokenExpiry = Date.now() + 600_000;
      loggedIn = true;
      lastError = null;
      console.log("[AngelOne] Login successful! Token expires in 10 min");
      return true;
    } else {
      lastError = data.message || "Login failed";
      loggedIn = false;
      console.error("[AngelOne] Login failed:", data.message || "Unknown error", data.errorCode || "");
      return false;
    }
  } catch (e) {
    lastError = e instanceof Error ? e.message.slice(0, 100) : String(e).slice(0, 100);
    loggedIn = false;
    console.error("[AngelOne] Login exception:", lastError);
    return false;
  } finally {
    loginLock = false;
  }
}

async function ensureToken(): Promise<boolean> {
  if (loggedIn && Date.now() < tokenExpiry) return true;
  return login();
}

function authHeaders(): Record<string, string> {
  return { ...HEADERS_BASE, Authorization: `Bearer ${jwtToken}` };
}

export function getStatus() {
  return {
    logged_in: loggedIn,
    token_valid: jwtToken ? Date.now() < tokenExpiry : false,
    last_error: lastError,
    login_attempts: loginAttempt,
  };
}

// ─── Historical Daily Data ──────────────────────────────────────────────────

export async function getHistorical(
  symbol: string,
  days: number = 90
): Promise<{ data: OHLCVRow[]; error: string | null }> {
  if (!(await ensureToken())) {
    return { data: [], error: "Angel One login failed: " + lastError };
  }

  const inst = INSTRUMENTS[symbol];
  if (!inst) return { data: [], error: `Unknown symbol: ${symbol}` };

  const cacheKey = `daily:${symbol}`;
  const cached = dataCache.get(cacheKey);
  if (cached && Date.now() - cached.timestamp < DAILY_CACHE_TTL) {
    return { data: cached.data, error: null };
  }

  try {
    const toDate = new Date();
    const fromDate = new Date(toDate);
    fromDate.setDate(fromDate.getDate() - days);

    const fmt = (d: Date) => {
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const dd = String(d.getDate()).padStart(2, "0");
      return `${y}-${m}-${dd}`;
    };

    const body = {
      exchange: inst.exchange,
      symboltoken: inst.symboltoken,
      interval: "ONE_DAY",
      fromdate: `${fmt(fromDate)} 09:00`,
      todate: `${fmt(toDate)} 15:30`,
    };

    console.log(`[AngelOne] Fetching daily ${symbol} from ${fmt(fromDate)} to ${fmt(toDate)}`);

    const resp = await fetch(
      `${BASE_URL}/rest/secure/angelbroking/historical/v1/getCandleData`,
      { method: "POST", headers: authHeaders(), body: JSON.stringify(body), signal: AbortSignal.timeout(30_000) }
    );

    if (resp.status === 401) {
      loggedIn = false;
      if (await ensureToken()) return getHistorical(symbol, days);
      return { data: [], error: "Re-authentication failed" };
    }

    const text = await resp.text();
    if (!text || resp.status !== 200) {
      return { data: [], error: `HTTP ${resp.status}, body=${text.slice(0, 200)}` };
    }

    let json: any;
    try { json = JSON.parse(text); } catch { return { data: [], error: `Non-JSON response` }; }

    if (!json.status || !json.data || !Array.isArray(json.data)) {
      return { data: [], error: `No data from Angel One` };
    }

    const rows = parseCandles(json.data, false);
    const deduped = deduplicateDaily(rows);
    const sorted = deduped.sort((a, b) => a.date.getTime() - b.date.getTime());

    if (sorted.length < 5) return { data: [], error: `Insufficient candles: ${sorted.length}` };

    if (inst.isIndex && sorted.every((r) => r.volume === 0)) {
      generateSyntheticVolume(sorted);
    }

    dataCache.set(cacheKey, { timestamp: Date.now(), data: sorted });
    return { data: sorted, error: null };
  } catch (e) {
    const msg = e instanceof Error ? e.message.slice(0, 80) : String(e).slice(0, 80);
    return { data: [], error: `Request error: ${msg}` };
  }
}

// ─── Intraday 5-Min Data (for live momentum detection) ──────────────────────

export async function getIntradayHistorical(
  symbol: string,
  minutes: number = 60
): Promise<{ data: OHLCVRow[]; error: string | null }> {
  if (!(await ensureToken())) {
    return { data: [], error: "Angel One login failed: " + lastError };
  }

  const inst = INSTRUMENTS[symbol];
  if (!inst) return { data: [], error: `Unknown symbol: ${symbol}` };

  const cacheKey = `intraday:${symbol}`;
  const cached = intradayCache.get(cacheKey);
  if (cached && Date.now() - cached.timestamp < INTRADAY_CACHE_TTL) {
    return { data: cached.data, error: null };
  }

  try {
    const fmt = (d: Date) => {
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const dd = String(d.getDate()).padStart(2, "0");
      return `${y}-${m}-${dd}`;
    };

    const toDate = new Date();
    const fromDate = new Date(toDate);
    fromDate.setDate(fromDate.getDate() - 5); // fetch up to 5 days for market continuity

    const body = {
      exchange: inst.exchange,
      symboltoken: inst.symboltoken,
      interval: "FIVE_MINUTE",
      fromdate: `${fmt(fromDate)} 09:15`,
      todate: `${fmt(toDate)} 15:30`,
    };

    console.log(`[AngelOne] Fetching 5-min intraday ${symbol}`);

    const resp = await fetch(
      `${BASE_URL}/rest/secure/angelbroking/historical/v1/getCandleData`,
      { method: "POST", headers: authHeaders(), body: JSON.stringify(body), signal: AbortSignal.timeout(15_000) }
    );

    if (resp.status === 401) {
      loggedIn = false;
      if (await ensureToken()) return getIntradayHistorical(symbol, minutes);
      return { data: [], error: "Re-auth failed" };
    }

    const text = await resp.text();
    if (!text || resp.status !== 200) {
      return { data: [], error: `HTTP ${resp.status}` };
    }

    let json: any;
    try { json = JSON.parse(text); } catch { return { data: [], error: "Non-JSON response" }; }

    if (!json.status || !json.data || !Array.isArray(json.data)) {
      return { data: [], error: "No data" };
    }

    const rows = parseCandles(json.data, true);

    // Filter to only keep recent candles (last N minutes worth)
    const filtered = rows.slice(-Math.min(rows.length, Math.ceil(minutes / 5)));

    // Generate synthetic volume for indices
    if (inst.isIndex && filtered.every((r) => r.volume === 0)) {
      generateSyntheticIntradayVolume(filtered);
    }

    intradayCache.set(cacheKey, { timestamp: Date.now(), data: filtered });
    return { data: filtered, error: null };
  } catch (e) {
    const msg = e instanceof Error ? e.message.slice(0, 80) : String(e).slice(0, 80);
    return { data: [], error: `Request error: ${msg}` };
  }
}

// ─── Market Quote API (V12) ─────────────────────────────────────────────────
// The old code called /order/v1/getLTPData, which Angel One answers with 404
// ("no Route matched") — every live price silently fell back to daily closes,
// candle data, or invented values. /market/v1/quote/ returns LTP, OHLC, change
// and open interest for up to 50 instruments in ONE request.

export interface QuoteItem {
  exchange: string; tradingSymbol: string; symbolToken: string;
  ltp: number; open: number; high: number; low: number; close: number;
  netChange: number; percentChange: number; opnInterest: number; tradeVolume: number;
  exchFeedTime?: string;
}

export async function marketQuote(
  exchangeTokens: Record<string, string[]>,
  mode: "LTP" | "OHLC" | "FULL" = "FULL"
): Promise<{ data: Map<string, QuoteItem>; error: string | null }> {
  const out = new Map<string, QuoteItem>();
  if (!(await ensureToken())) return { data: out, error: "Angel One login failed: " + lastError };
  try {
    const resp = await fetch(`${BASE_URL}/rest/secure/angelbroking/market/v1/quote/`, {
      method: "POST", headers: authHeaders(),
      body: JSON.stringify({ mode, exchangeTokens }),
      signal: AbortSignal.timeout(8_000),
    });
    if (resp.status === 401) {
      loggedIn = false;
      if (await ensureToken()) return marketQuote(exchangeTokens, mode);
      return { data: out, error: "Re-auth failed" };
    }
    const json: any = await resp.json().catch(() => null);
    if (!resp.ok || !json?.status) return { data: out, error: json?.message || `HTTP ${resp.status}` };
    const n = (v: any) => parseFloat(String(v ?? 0)) || 0;
    for (const f of json.data?.fetched || []) {
      out.set(String(f.symbolToken), {
        exchange: f.exchange, tradingSymbol: f.tradingSymbol, symbolToken: String(f.symbolToken),
        ltp: n(f.ltp), open: n(f.open), high: n(f.high), low: n(f.low), close: n(f.close),
        netChange: n(f.netChange), percentChange: n(f.percentChange),
        opnInterest: n(f.opnInterest), tradeVolume: n(f.tradeVolume), exchFeedTime: f.exchFeedTime,
      });
    }
    return { data: out, error: out.size ? null : "No instruments fetched" };
  } catch (e) {
    return { data: out, error: e instanceof Error ? e.message.slice(0, 80) : String(e).slice(0, 80) };
  }
}

// ─── Live Index LTP (real-time price) ──────────────────────────────────────

export interface IndexLTP {
  ltp: number;
  change: number;
  changePercent: number;
  open: number;
  high: number;
  low: number;
  prevClose: number;
}

const ltpCache = new Map<string, { timestamp: number; data: IndexLTP }>();

export async function getIndexLTP(symbol: string = "NIFTY"): Promise<{ data: IndexLTP | null; error: string | null }> {
  const cached = ltpCache.get(symbol);
  if (cached && Date.now() - cached.timestamp < 2_000) return { data: cached.data, error: null };
  const inst = INSTRUMENTS[symbol];
  if (!inst) return { data: null, error: `Unknown symbol: ${symbol}` };

  const { data, error } = await marketQuote({ [inst.exchange]: [inst.symboltoken] }, "FULL");
  const q = data.get(inst.symboltoken);
  if (!q || q.ltp <= 0) return { data: null, error: error || "Invalid LTP" };
  const r2 = (v: number) => Math.round(v * 100) / 100;
  const result: IndexLTP = {
    ltp: r2(q.ltp), change: r2(q.netChange), changePercent: r2(q.percentChange),
    open: q.open, high: q.high, low: q.low, prevClose: q.close,
  };
  ltpCache.set(symbol, { timestamp: Date.now(), data: result });
  return { data: result, error: null };
}

// ─── Get Batch LTP for multiple instruments ────────────────────────────────

export interface LTPResult {
  ltp: number;
  netChange: number;
  percentChange: number;
}

export async function getLTPBatch(
  instruments: Array<{ exchange: string; tradingsymbol: string; symboltoken: string }>
): Promise<Map<string, LTPResult>> {
  const results = new Map<string, LTPResult>();
  const byExchange: Record<string, string[]> = {};
  for (const i of instruments) (byExchange[i.exchange] ||= []).push(i.symboltoken);
  const { data } = await marketQuote(byExchange, "FULL");
  for (const i of instruments) {
    const q = data.get(i.symboltoken);
    if (q && q.ltp > 0) results.set(i.tradingsymbol, { ltp: q.ltp, netChange: q.netChange, percentChange: q.percentChange });
  }
  return results;
}

// ─── Option Price (1-min candle) ────────────────────────────────────────────

const optionPriceCache = new Map<string, { timestamp: number; ltp: number; source: string }>();
let optionFetchLock = false;

export async function getOptionPrice(
  symboltoken: string,
  exchange: string,
  tradingsymbol?: string
): Promise<{ ltp: number; error: string | null; source: string }> {
  if (!(await ensureToken())) {
    return { ltp: 0, error: "Login failed", source: "error" };
  }

  // 5-second cache for faster updates
  const cacheKey = `${exchange}:${symboltoken}`;
  const cached = optionPriceCache.get(cacheKey);
  if (cached && Date.now() - cached.timestamp < 5_000) {
    return { ltp: cached.ltp, error: null, source: cached.source };
  }

  while (optionFetchLock) {
    await new Promise((r) => setTimeout(r, 300));
  }
  optionFetchLock = true;

  const label = tradingsymbol || `token=${symboltoken}`;

  // V12: live price from the Market Quote API first; 1-min candles only as a fallback.
  {
    const { data } = await marketQuote({ [exchange]: [symboltoken] }, "LTP");
    const q = data.get(symboltoken);
    if (q && q.ltp > 0) {
      const ltp = Math.round(q.ltp * 100) / 100;
      optionPriceCache.set(cacheKey, { timestamp: Date.now(), ltp, source: "angel_one" });
      optionFetchLock = false;
      return { ltp, error: null, source: "angel_one" };
    }
  }

  try {
    const fmt = (d: Date) => {
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const dd = String(d.getDate()).padStart(2, "0");
      return `${y}-${m}-${dd}`;
    };

    const toDate = new Date();
    const fromDate = new Date(toDate);
    fromDate.setDate(fromDate.getDate() - 5);

    // 1-min candle for live option price
    const minBody = {
      exchange,
      symboltoken,
      interval: "ONE_MINUTE",
      fromdate: `${fmt(fromDate)} 09:15`,
      todate: `${fmt(toDate)} 15:30`,
    };

    const minResp = await fetch(
      `${BASE_URL}/rest/secure/angelbroking/historical/v1/getCandleData`,
      { method: "POST", headers: authHeaders(), body: JSON.stringify(minBody), signal: AbortSignal.timeout(10_000) }
    );

    if (minResp.status === 401) {
      loggedIn = false;
      if (await ensureToken()) return getOptionPrice(symboltoken, exchange, tradingsymbol);
      return { ltp: 0, error: "Re-auth failed", source: "error" };
    }

    const minText = await minResp.text();
    if (minText && minResp.status === 200) {
      let minJson: any;
      try { minJson = JSON.parse(minText); } catch { /* ignore */ }
      if (minJson?.status && minJson?.data && Array.isArray(minJson.data) && minJson.data.length > 0) {
        const lastCandle = minJson.data[minJson.data.length - 1];
        const ltp = Math.round(Number(lastCandle[4]) * 100) / 100;
        optionPriceCache.set(cacheKey, { timestamp: Date.now(), ltp, source: "1min_candle" });
        return { ltp, error: null, source: "1min_candle" };
      }
    }

    // Daily fallback
    const dailyBody = {
      exchange, symboltoken,
      interval: "ONE_DAY",
      fromdate: `${fmt(fromDate)} 09:15`,
      todate: `${fmt(toDate)} 15:30`,
    };

    const dailyResp = await fetch(
      `${BASE_URL}/rest/secure/angelbroking/historical/v1/getCandleData`,
      { method: "POST", headers: authHeaders(), body: JSON.stringify(dailyBody), signal: AbortSignal.timeout(10_000) }
    );

    const dailyText = await dailyResp.text();
    if (dailyText && dailyResp.status === 200) {
      let dailyJson: any;
      try { dailyJson = JSON.parse(dailyText); } catch { /* ignore */ }
      if (dailyJson?.status && dailyJson?.data && Array.isArray(dailyJson.data) && dailyJson.data.length > 0) {
        const lastDaily = dailyJson.data[dailyJson.data.length - 1];
        const ltp = Math.round(Number(lastDaily[4]) * 100) / 100;
        optionPriceCache.set(cacheKey, { timestamp: Date.now(), ltp, source: "angel_one_daily" });
        return { ltp, error: null, source: "angel_one_daily" };
      }
    }

    return { ltp: 0, error: "No data from Angel One", source: "error" };
  } catch (e) {
    const msg = e instanceof Error ? e.message.slice(0, 80) : String(e).slice(0, 80);
    return { ltp: 0, error: msg, source: "error" };
  } finally {
    optionFetchLock = false;
  }
}

// ─── Helper: Get daily data ────────────────────────────────────────────────

export async function getData(symbol: string, period: string = "90d"): Promise<{ data: OHLCVRow[]; error: string | null }> {
  let days = 90;
  if (period === "30d") days = 30;
  else if (period === "180d") days = 180;
  else if (period === "1y") days = 365;

  const { data, error } = await getHistorical(symbol, days);
  if (data && data.length >= 10) return { data, error: null };

  return { data: [], error: `No data for ${symbol}: ${error || "unknown"}` };
}

// ─── Parse Candles Helper ──────────────────────────────────────────────────

function parseCandles(candles: any[], isTimestamp: boolean): OHLCVRow[] {
  const rows: OHLCVRow[] = [];
  for (const c of candles) {
    if (c.length < 6) continue;
    const date = new Date(c[0]);
    if (isNaN(date.getTime())) continue;
    rows.push({
      date,
      open: Number(c[1]),
      high: Number(c[2]),
      low: Number(c[3]),
      close: Number(c[4]),
      volume: Number(c[5]),
    });
  }
  return rows;
}

function deduplicateDaily(rows: OHLCVRow[]): OHLCVRow[] {
  const deduped = new Map<string, OHLCVRow>();
  for (const r of rows) {
    deduped.set(r.date.toISOString().slice(0, 10), r);
  }
  return Array.from(deduped.values());
}

// ─── Synthetic Volume ──────────────────────────────────────────────────────

function generateSyntheticVolume(rows: OHLCVRow[]) {
  const baseVolume = 3_000_000;
  for (let i = 0; i < rows.length; i++) {
    if (i === 0) {
      rows[i].volume = baseVolume;
    } else {
      const pctChange = Math.abs(rows[i].close - rows[i - 1].close) / rows[i - 1].close;
      const moveVol = Math.floor(pctChange * 1_000_000_000);
      rows[i].volume = Math.max(500_000, Math.min(15_000_000, moveVol));
      const noise = Math.floor(rows[i].volume * 0.15 * (Math.sin(i * 7.3) * 0.5));
      rows[i].volume = Math.max(500_000, rows[i].volume + noise);
    }
  }
}

function generateSyntheticIntradayVolume(rows: OHLCVRow[]) {
  for (let i = 0; i < rows.length; i++) {
    if (i === 0) {
      rows[i].volume = 500_000;
    } else {
      const pctChange = Math.abs(rows[i].close - rows[i - 1].close) / rows[i - 1].close;
      rows[i].volume = Math.max(200_000, Math.min(5_000_000, Math.floor(pctChange * 500_000_000)));
    }
  }
}

// ─── Real-Time OI Data From Angel One API (v3.7) ───────────────────────────
// Fetches live option quotes with OI data for enhanced signal accuracy

export interface OptionQuote {
  symboltoken: string;
  tradingsymbol: string;
  ltp: number;
  volume: number;
  openInterest: number;
  openInterestChange: number;
  bid: number;
  bidQty: number;
  ask: number;
  askQty: number;
  iv: number;
  greeks?: {
    delta: number;
    gamma: number;
    theta: number;
    vega: number;
  };
  timestamp: number;
}

const oiQuoteCache = new Map<string, { timestamp: number; quote: OptionQuote }>();
const oiChainCache = new Map<string, { timestamp: number; options: OptionQuote[] }>();

/**
 * Fetch real-time option quote (LTP, volume, OI) via the Market Quote API
 */
export async function getOptionQuote(
  symboltoken: string,
  tradingsymbol: string
): Promise<{ quote: OptionQuote | null; error: string | null }> {
  const cached = oiQuoteCache.get(symboltoken);
  if (cached && Date.now() - cached.timestamp < 3_000) return { quote: cached.quote, error: null };
  const { data, error } = await marketQuote({ NFO: [symboltoken] }, "FULL");
  const q = data.get(symboltoken);
  if (!q || q.ltp <= 0) return { quote: null, error: error || "Invalid LTP" };
  const quote = toOptionQuote(q, tradingsymbol);
  oiQuoteCache.set(symboltoken, { timestamp: Date.now(), quote });
  return { quote, error: null };
}

function toOptionQuote(q: QuoteItem, tradingsymbol?: string): OptionQuote {
  return {
    symboltoken: q.symbolToken, tradingsymbol: tradingsymbol || q.tradingSymbol,
    ltp: Math.round(q.ltp * 100) / 100, volume: q.tradeVolume,
    openInterest: q.opnInterest, openInterestChange: 0,   // quote API has no OI change
    bid: 0, bidQty: 0, ask: 0, askQty: 0, iv: 0, timestamp: Date.now(),
  };
}

/**
 * Real-time NIFTY / BANKNIFTY option chain around ATM (ATM ± 4 strikes, CE+PE)
 * using ScripMaster tokens + ONE Market Quote request.
 * (The old version sent made-up symbols with an empty token — it never returned data,
 *  so the OI panel always fell back to a synthetic estimate.)
 */
export async function getNiftyOptionChain(
  atmStrike: number,
  indexName: "NIFTY" | "BANKNIFTY" = "NIFTY"
): Promise<{ ceOptions: OptionQuote[]; peOptions: OptionQuote[]; error: string | null }> {
  const cacheKey = `${indexName}_chain_${atmStrike}`;
  const cached = oiChainCache.get(cacheKey);
  if (cached && Date.now() - cached.timestamp < 15_000) {
    return {
      ceOptions: cached.options.filter((o) => o.tradingsymbol.endsWith("CE")),
      peOptions: cached.options.filter((o) => o.tradingsymbol.endsWith("PE")),
      error: null,
    };
  }
  const { findChainTokens } = await import("./scripmaster");
  const tokens = findChainTokens(indexName, atmStrike, 4);
  if (tokens.length === 0) return { ceOptions: [], peOptions: [], error: "No option tokens near ATM (ScripMaster)" };
  const { data, error } = await marketQuote({ NFO: tokens.map((t) => t.token) }, "FULL");
  const all: OptionQuote[] = [];
  for (const t of tokens) {
    const q = data.get(t.token);
    if (q && q.ltp > 0) all.push(toOptionQuote(q, t.symbol));
  }
  if (all.length === 0) return { ceOptions: [], peOptions: [], error: error || "No option data fetched" };
  oiChainCache.set(cacheKey, { timestamp: Date.now(), options: all });
  return {
    ceOptions: all.filter((o) => o.tradingsymbol.endsWith("CE")),
    peOptions: all.filter((o) => o.tradingsymbol.endsWith("PE")),
    error: null,
  };
}

/**
 * Calculate aggressive OI flow analysis for signal confirmation
 * Used to validate and boost confidence in generated signals
 */
export function analyzeOIFlow(
  ceQuotes: OptionQuote[],
  peQuotes: OptionQuote[],
  currentPrice: number
): {
  bullishScore: number;
  bearishScore: number;
  pcr: number;
  smartMoneyDirection: "bullish" | "bearish" | "neutral";
  confidence: number;
} {
  const totalCeOi = ceQuotes.reduce((s, q) => s + q.openInterest, 0);
  const totalPeOi = peQuotes.reduce((s, q) => s + q.openInterest, 0);
  const pcr = totalCeOi > 0 ? totalPeOi / totalCeOi : 0;

  const ceChg = ceQuotes.reduce((s, q) => s + q.openInterestChange, 0);
  const peChg = peQuotes.reduce((s, q) => s + q.openInterestChange, 0);

  let bullishScore = 0;
  let bearishScore = 0;

  // Fresh PE writing (bullish)
  if (peChg > 50000) bullishScore += 25;
  else if (peChg > 20000) bullishScore += 15;

  // Fresh CE writing (bearish)
  if (ceChg > 50000) bearishScore += 25;
  else if (ceChg > 20000) bearishScore += 15;

  // PCR analysis
  if (pcr > 1.5) bullishScore += 15; // Extreme bullish
  else if (pcr > 1.2) bullishScore += 10;
  else if (pcr < 0.7) bearishScore += 15; // Extreme bearish
  else if (pcr < 0.85) bearishScore += 10;

  // ATM CE/PE ratio
  const atmCe = ceQuotes.find((q) => q.tradingsymbol.includes(Math.round(currentPrice / 50) * 50 + "CE"));
  const atmPe = peQuotes.find((q) => q.tradingsymbol.includes(Math.round(currentPrice / 50) * 50 + "PE"));

  if (atmCe && atmPe) {
    const atmRatio = atmPe.openInterest / atmCe.openInterest;
    if (atmRatio > 1.1) bullishScore += 12;
    else if (atmRatio < 0.9) bearishScore += 12;
  }

  const netScore = bullishScore - bearishScore;
  const confidence = Math.min(100, Math.abs(netScore) * 2);

  return {
    bullishScore,
    bearishScore,
    pcr: Math.round(pcr * 100) / 100,
    smartMoneyDirection: netScore > 15 ? "bullish" : netScore < -15 ? "bearish" : "neutral",
    confidence,
  };
}
