/**
 * ScripMaster lookup - Finds option tokens from Angel One ScripMaster JSON.
 * Uses locally cached file at download/ScripMaster.json
 */

import * as fs from "fs";
import * as path from "path";

interface ScripMasterEntry {
  token: string;
  symbol: string;
  name: string;
  expiry: string;
  strike: string;
  lotsize: string;
  instrumenttype: string;
  exch_seg: string;
}

let allInstruments: ScripMasterEntry[] | null = null;
let lastLoadTime = 0;

// ─── V12: daily auto-refresh ──────────────────────────────────────────────────
// New strikes/expiries are listed every day. A stale file made the app pick a strike
// hundreds of points away from ATM (e.g. 24650 with NIFTY at 25349).
const SCRIP_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json";
const MAX_AGE_MS = 18 * 3600_000;
let refreshInFlight: Promise<void> | null = null;
let lastRefreshAttempt = 0;

export async function ensureFreshScripMaster(): Promise<void> {
  const filePath = path.join(process.cwd(), "download", "ScripMaster.json");
  let age = Infinity;
  try { age = Date.now() - fs.statSync(filePath).mtimeMs; } catch { /* missing */ }
  if (age < MAX_AGE_MS) return;
  if (refreshInFlight) return refreshInFlight;
  if (Date.now() - lastRefreshAttempt < 30 * 60_000) return;   // don't hammer on failure
  lastRefreshAttempt = Date.now();
  refreshInFlight = (async () => {
    try {
      console.log("[ScripMaster] File is stale — downloading fresh copy...");
      const resp = await fetch(SCRIP_URL, { signal: AbortSignal.timeout(240_000) }); // ~42 MB, can take 75s+
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const text = await resp.text();
      const parsed = JSON.parse(text);
      if (!Array.isArray(parsed) || parsed.length < 10_000) throw new Error("unexpected ScripMaster content");
      const tmp = filePath + ".tmp";
      fs.writeFileSync(tmp, text, "utf8");
      fs.renameSync(tmp, filePath);
      allInstruments = parsed;
      lastLoadTime = Date.now();
      console.log(`[ScripMaster] Refreshed: ${parsed.length} instruments`);
    } catch (e) {
      console.error("[ScripMaster] Refresh failed:", e instanceof Error ? e.message : e);
    } finally {
      refreshInFlight = null;
    }
  })();
  // Refresh in the BACKGROUND when a file already exists (don't block a request for ~75s);
  // findATMOptions refuses far-from-ATM strikes until the new file is in place.
  return Number.isFinite(age) ? undefined : refreshInFlight;
}

function loadScripMaster(): ScripMasterEntry[] {
  // Reload if cache is empty or older than 1 hour
  if (allInstruments && Date.now() - lastLoadTime < 3600_000) {
    return allInstruments;
  }
  try {
    const filePath = path.join(process.cwd(), "download", "ScripMaster.json");
    if (!fs.existsSync(filePath)) {
      console.error("[ScripMaster] File not found at:", filePath);
      return [];
    }
    const raw = fs.readFileSync(filePath, "utf8");
    allInstruments = JSON.parse(raw);
    lastLoadTime = Date.now();
    console.log(`[ScripMaster] Loaded ${allInstruments?.length} instruments`);
    return allInstruments!;
  } catch (e) {
    console.error("[ScripMaster] Failed to load:", e);
    return [];
  }
}

export interface OptionToken {
  token: string;
  symbol: string;
  strike: number;       // in rupees (not paisa)
  expiry: string;
  lotsize: number;
  type: "CE" | "PE";
}

export interface OptionPair {
  expiry: string;
  expiryLabel: string;
  atmStrike: number;
  lotsize: number;
  ce: OptionToken | null;
  pe: OptionToken | null;
}

export function findATMOptions(
  indexName: "NIFTY" | "BANKNIFTY",
  currentPrice: number
): OptionPair | null {
  const data = loadScripMaster();
  const step = indexName === "NIFTY" ? 50 : 100;
  const atmStrike = Math.round(currentPrice / step) * step;
  const atmPaisa = atmStrike * 100;

  // Filter NFO OPTIDX for this index
  const opts = data.filter(
    (i) =>
      i.exch_seg === "NFO" &&
      i.name === indexName &&
      i.instrumenttype === "OPTIDX"
  );

  if (opts.length === 0) {
    console.error(`[ScripMaster] No options found for ${indexName}`);
    return null;
  }

  // Get unique expiries sorted CHRONOLOGICALLY (not alphabetically!)
  const expirySet = [...new Set(opts.map((i) => i.expiry))];
  const expiries = expirySet.sort((a, b) => parseExpiry(a).getTime() - parseExpiry(b).getTime());
  const now = new Date();
  const ist = new Date(now.toLocaleString("en-US", { timeZone: "Asia/Kolkata" }));

  // Find nearest future expiry (chronologically)
  let bestExpiry: string | null = null;
  for (const exp of expiries) {
    const expDate = parseExpiry(exp);
    if (expDate >= ist) {
      bestExpiry = exp;
      break;
    }
  }
  // V12: never fall back to an EXPIRED contract (old code used expiries[0])
  if (!bestExpiry) {
    console.error(`[ScripMaster] No valid expiry found for ${indexName}`);
    return null;
  }

  // Find CE and PE at ATM strike for this expiry
  const expiryOpts = opts.filter((i) => i.expiry === bestExpiry);
  let ceEntry: ScripMasterEntry | null = null;
  let peEntry: ScripMasterEntry | null = null;

  for (const o of expiryOpts) {
    const strikePaisa = parseInt(o.strike);
    if (strikePaisa === atmPaisa) {
      if (o.symbol.endsWith("CE")) ceEntry = o;
      else if (o.symbol.endsWith("PE")) peEntry = o;
    }
  }

  // If exact ATM not found, try closest
  if (!ceEntry || !peEntry) {
    const strikes = expiryOpts
      .map((i) => ({ ...i, strikeNum: parseInt(i.strike) }))
      .sort((a, b) => Math.abs(a.strikeNum - atmPaisa) - Math.abs(b.strikeNum - atmPaisa));

    for (const s of strikes) {
      if (!ceEntry && s.symbol.endsWith("CE")) ceEntry = s;
      if (!peEntry && s.symbol.endsWith("PE")) peEntry = s;
    }
  }

  // V12: refuse a "closest" strike that is not actually near ATM (stale instrument file)
  const foundStrike = ceEntry ? parseInt(ceEntry.strike) / 100 : peEntry ? parseInt(peEntry.strike) / 100 : 0;
  if (!foundStrike || Math.abs(foundStrike - atmStrike) > step * 2) {
    console.error(`[ScripMaster] No strike near ATM ${atmStrike} for ${bestExpiry} (closest ${foundStrike}) — instrument file stale`);
    return null;
  }

  const lotsize = ceEntry ? parseInt(ceEntry.lotsize) : peEntry ? parseInt(peEntry.lotsize) : (indexName === "NIFTY" ? 75 : 30);
  const actualStrike = ceEntry ? parseInt(ceEntry.strike) / 100 : peEntry ? parseInt(peEntry.strike) / 100 : atmStrike;

  const formatExpiry = (exp: string) => {
    // "03NOV2026" -> "03 Nov 2026"
    const months = ["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"];
    const dd = exp.slice(0, 2);
    const mon = exp.slice(2, 5);
    const yr = exp.slice(5, 9);
    const mi = months.indexOf(mon);
    const monthNames = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
    return `${dd} ${monthNames[mi]} ${yr}`;
  };

  console.log(`[ScripMaster] ${indexName}: price=${currentPrice}, ATM=${actualStrike}, expiry=${bestExpiry} (${formatExpiry(bestExpiry)}), lotsize=${lotsize}`);
  if (ceEntry) console.log(`[ScripMaster]   CE: ${ceEntry.symbol} token=${ceEntry.token}`);
  if (peEntry) console.log(`[ScripMaster]   PE: ${peEntry.symbol} token=${peEntry.token}`);

  return {
    expiry: bestExpiry,
    expiryLabel: formatExpiry(bestExpiry),
    atmStrike: actualStrike,
    lotsize,
    ce: ceEntry
      ? { token: ceEntry.token, symbol: ceEntry.symbol, strike: parseInt(ceEntry.strike) / 100, expiry: bestExpiry, lotsize, type: "CE" }
      : null,
    pe: peEntry
      ? { token: peEntry.token, symbol: peEntry.symbol, strike: parseInt(peEntry.strike) / 100, expiry: bestExpiry, lotsize, type: "PE" }
      : null,
  };
}

function parseExpiry(exp: string): Date {
  const dd = parseInt(exp.slice(0, 2));
  const mon = exp.slice(2, 5);
  const yr = parseInt(exp.slice(5, 9));
  const months: Record<string, number> = { JAN: 0, FEB: 1, MAR: 2, APR: 3, MAY: 4, JUN: 5, JUL: 6, AUG: 7, SEP: 8, OCT: 9, NOV: 10, DEC: 11 };
  // 3:30 PM market close
  return new Date(yr, months[mon] || 0, dd, 15, 30, 0);
}

/**
 * V12: CE+PE tokens for ATM ± n strikes on the nearest live expiry
 * (used for the real-time OI chain via the Market Quote API).
 */
export function findChainTokens(
  indexName: "NIFTY" | "BANKNIFTY",
  atmStrike: number,
  n: number = 4
): Array<{ token: string; symbol: string; strike: number; type: "CE" | "PE" }> {
  const data = loadScripMaster();
  const step = indexName === "NIFTY" ? 50 : 100;
  const opts = data.filter((i) => i.exch_seg === "NFO" && i.name === indexName && i.instrumenttype === "OPTIDX");
  const ist = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata" }));
  const expiry = [...new Set(opts.map((i) => i.expiry))]
    .sort((a, b) => parseExpiry(a).getTime() - parseExpiry(b).getTime())
    .find((e) => parseExpiry(e) >= ist);
  if (!expiry) return [];
  const wanted = new Set<number>();
  for (let k = -n; k <= n; k++) wanted.add((atmStrike + k * step) * 100);
  return opts
    .filter((o) => o.expiry === expiry && wanted.has(parseInt(o.strike)))
    .map((o) => ({
      token: o.token, symbol: o.symbol, strike: parseInt(o.strike) / 100,
      type: (o.symbol.endsWith("CE") ? "CE" : "PE") as "CE" | "PE",
    }))
    .sort((a, b) => a.strike - b.strike);
}
