/**
 * Option Chain & OI Analysis Engine v3
 * Fetches REAL-TIME live OI data from Angel One with fallbacks:
 * 1. Angel One API (primary) - real-time OI quotes
 * 2. NSE India API (secondary)
 * 3. Synthetic OI estimation from price action (fallback)
 * Enhanced accuracy with fresh OI flows and smart money tracking
 */

import { getNiftyOptionChain, analyzeOIFlow, getOptionQuote, type OptionQuote } from "./angelone";

// ─── Types ──────────────────────────────────────────────────────────────────

export interface OptionStrike {
  strike: number;
  expiry: string;
  ce: { oi: number; oiChg: number; volume: number; iv: number; ltp: number; bid: number; ask: number };
  pe: { oi: number; oiChg: number; volume: number; iv: number; ltp: number; bid: number; ask: number };
}

export interface OIAnalysis {
  pcr: number;
  pcrLabel: string;
  maxPain: number;
  support: number;
  resistance: number;
  supportOi: number;
  resistanceOi: number;
  totalCeOi: number;
  totalPeOi: number;
  smartMoneyDir: "bullish" | "bearish" | "neutral";
  smartMoneyStrength: number;
  indiaVix: number | null;
  vixSignal: string;
  oiScore: number;
  reasons: string[];
  topCeOi: Array<{ strike: number; oi: number; oiChg: number; ltp: number }>;
  topPeOi: Array<{ strike: number; oi: number; oiChg: number; ltp: number }>;
  data_source: string;
}

// ─── NSE API Client ─────────────────────────────────────────────────────────

const NSE_BASE = "https://www.nseindia.com";
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36";

let chainCache: { timestamp: number; data: OptionStrike[] } = { timestamp: 0, data: [] };
const CHAIN_CACHE_TTL = 15_000;

export async function fetchOptionChain(symbol: string = "NIFTY"): Promise<{ strikes: OptionStrike[]; error: string | null }> {
  if (chainCache.data.length > 0 && Date.now() - chainCache.timestamp < CHAIN_CACHE_TTL) {
    return { strikes: chainCache.data, error: null };
  }

  try {
    // Approach: Use fetch with redirect follow and all headers
    const resp = await fetch(`${NSE_BASE}/api/option-chain-indices?symbol=${symbol}`, {
      headers: {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": `${NSE_BASE}/market-data/live-equity-market`,
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
      },
      redirect: "follow",
      signal: AbortSignal.timeout(10_000),
    });

    if (!resp.ok) {
      return { strikes: [], error: `NSE HTTP ${resp.status}` };
    }

    const text = await resp.text();
    if (!text || text.length < 10) {
      return { strikes: [], error: "Empty response from NSE" };
    }

    const json = JSON.parse(text);
    const data = json?.records?.data || json?.data;

    if (!Array.isArray(data) || data.length === 0) {
      return { strikes: [], error: "No option chain data from NSE" };
    }

    const strikes: OptionStrike[] = [];
    const seen = new Set<string>();

    for (const row of data) {
      if (!row.strikePrice) continue;
      const key = `${row.strikePrice}_${row.expiryDate || ""}`;
      if (seen.has(key)) continue;
      seen.add(key);

      strikes.push({
        strike: Number(row.strikePrice) || 0,
        expiry: row.expiryDate || "",
        ce: {
          oi: Math.round(row.CE?.openInterest || 0),
          oiChg: Math.round(row.CE?.changeinOpenInterest || 0),
          volume: Math.round(row.CE?.totalTradedVolume || 0),
          iv: parseFloat(row.CE?.impliedVolatility) || 0,
          ltp: parseFloat(row.CE?.lastPrice) || 0,
          bid: parseFloat(row.CE?.bidprice) || 0,
          ask: parseFloat(row.CE?.askPrice) || 0,
        },
        pe: {
          oi: Math.round(row.PE?.openInterest || 0),
          oiChg: Math.round(row.PE?.changeinOpenInterest || 0),
          volume: Math.round(row.PE?.totalTradedVolume || 0),
          iv: parseFloat(row.PE?.impliedVolatility) || 0,
          ltp: parseFloat(row.PE?.lastPrice) || 0,
          bid: parseFloat(row.PE?.bidprice) || 0,
          ask: parseFloat(row.PE?.askPrice) || 0,
        },
      });
    }

    strikes.sort((a, b) => a.strike - b.strike);

    if (strikes.length > 0) {
      chainCache.timestamp = Date.now();
      chainCache.data = strikes;
      console.log(`[OI] Fetched ${strikes.length} strikes from NSE`);
    }

    return { strikes, error: null };
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e);
    console.error("[OI] NSE fetch error:", msg);
    return { strikes: [], error: msg };
  }
}

// ─── Fetch India VIX (Yahoo Finance) ──────────────────────────────────────

const vixCache = { timestamp: 0, value: 0 };

export async function fetchIndiaVIX(): Promise<number | null> {
  if (vixCache.value > 0 && Date.now() - vixCache.timestamp < 60_000) {
    return vixCache.value;
  }

  // Try multiple sources
  const sources = [
    // Source 1: NSE direct
    async () => {
      const resp = await fetch(`${NSE_BASE}/api/liveMarketIndices`, {
        headers: { "User-Agent": UA, "Accept": "application/json" },
        signal: AbortSignal.timeout(8_000),
      });
      if (!resp.ok) return null;
      const json = await resp.json();
      const item = json?.data?.find((i: any) =>
        (i.index || "").includes("VIX") || (i.symbol || "").includes("VIX")
      );
      return item ? parseFloat(item.last || item.lastPrice || 0) || null : null;
    },
    // Source 2: Yahoo Finance
    async () => {
      const resp = await fetch(
        "https://query1.finance.yahoo.com/v8/finance/chart/%5EINDIAVIX?range=1d&interval=1d",
        { headers: { "User-Agent": UA }, signal: AbortSignal.timeout(8_000) }
      );
      if (!resp.ok) return null;
      const json = await resp.json();
      const meta = json?.chart?.result?.[0]?.meta;
      return meta?.regularMarketPrice || null;
    },
  ];

  for (const source of sources) {
    try {
      const val = await source();
      if (val && val > 5 && val < 100) {
        vixCache.value = Math.round(val * 100) / 100;
        vixCache.timestamp = Date.now();
        console.log(`[OI] India VIX: ${vixCache.value}`);
        return vixCache.value;
      }
    } catch { /* try next */ }
  }

  return null;
}

// ─── Core Analysis ──────────────────────────────────────────────────────────

export function calculatePCR(strikes: OptionStrike[]): number {
  let totalCeOi = 0, totalPeOi = 0;
  for (const s of strikes) { totalCeOi += s.ce.oi; totalPeOi += s.pe.oi; }
  return totalCeOi > 0 ? totalPeOi / totalCeOi : 0;
}

export function interpretPCR(pcr: number): { label: string; signal: number; description: string } {
  if (pcr >= 1.4) return { label: "extreme_bullish", signal: 25, description: `PCR ${pcr.toFixed(2)} — Heavy PE writing` };
  if (pcr >= 1.2) return { label: "bullish", signal: 15, description: `PCR ${pcr.toFixed(2)} — Bullish bias` };
  if (pcr >= 0.8) return { label: "neutral", signal: 0, description: `PCR ${pcr.toFixed(2)} — Balanced` };
  if (pcr >= 0.6) return { label: "bearish", signal: -15, description: `PCR ${pcr.toFixed(2)} — Bearish bias` };
  return { label: "extreme_bearish", signal: -25, description: `PCR ${pcr.toFixed(2)} — Heavy CE writing` };
}

export function findSupportResistance(
  strikes: OptionStrike[],
  currentPrice: number,
  range: number = 500
): { support: number; supportOi: number; resistance: number; resistanceOi: number } {
  let support = 0, supportOi = 0;
  let resistance = Infinity, resistanceOi = 0;

  for (const s of strikes) {
    if (s.strike < currentPrice - range || s.strike > currentPrice + range) continue;
    if (s.strike <= currentPrice && s.pe.oi > supportOi) { supportOi = s.pe.oi; support = s.strike; }
    if (s.strike >= currentPrice && s.ce.oi > resistanceOi) { resistanceOi = s.ce.oi; resistance = s.strike; }
  }

  if (support === 0) {
    const below = strikes.filter((s) => s.strike < currentPrice).sort((a, b) => b.strike - a.strike);
    if (below.length > 0) { support = below[0].strike; supportOi = below[0].pe.oi; }
  }
  if (resistance === Infinity) {
    const above = strikes.filter((s) => s.strike > currentPrice).sort((a, b) => a.strike - b.strike);
    if (above.length > 0) { resistance = above[0].strike; resistanceOi = above[0].ce.oi; }
  }

  return { support, supportOi, resistance, resistanceOi };
}

export function calculateMaxPain(strikes: OptionStrike[]): number {
  let maxPain = 0, maxLoss = -Infinity;
  const mid = strikes[Math.floor(strikes.length / 2)]?.strike || 0;
  const min = mid * 0.95, max = mid * 1.05;
  const candidates = strikes.filter((s) => s.strike >= min && s.strike <= max);

  for (const c of candidates) {
    let totalLoss = 0;
    for (const s of candidates) {
      if (s.strike === c.strike) continue;
      const ceIntrinsic = Math.max(0, c.strike - s.strike);
      const peIntrinsic = Math.max(0, s.strike - c.strike);
      totalLoss += (s.ce.oi || 0) * Math.max(0, s.ce.ltp - ceIntrinsic);
      totalLoss += (s.pe.oi || 0) * Math.max(0, s.pe.ltp - peIntrinsic);
    }
    if (totalLoss > maxLoss) { maxLoss = totalLoss; maxPain = c.strike; }
  }
  return maxPain;
}

export function analyzeSmartMoney(
  strikes: OptionStrike[],
  currentPrice: number
): { direction: "bullish" | "bearish" | "neutral"; strength: number; reasons: string[] } {
  const reasons: string[] = [];
  let bullishScore = 0, bearishScore = 0;

  const ceWriting = strikes.filter((s) => s.strike >= currentPrice && s.ce.oiChg > 0).sort((a, b) => b.ce.oiChg - a.ce.oiChg).slice(0, 5);
  if (ceWriting.length > 0) {
    const total = ceWriting.reduce((s, x) => s + x.ce.oiChg, 0);
    if (total > 100000) { bearishScore += 20; reasons.push(`Fresh CE writing: +${formatOI(total)} OI`); }
    else if (total > 50000) { bearishScore += 10; reasons.push(`Moderate CE writing: +${formatOI(total)}`); }
  }

  const peWriting = strikes.filter((s) => s.strike <= currentPrice && s.pe.oiChg > 0).sort((a, b) => b.pe.oiChg - a.pe.oiChg).slice(0, 5);
  if (peWriting.length > 0) {
    const total = peWriting.reduce((s, x) => s + x.pe.oiChg, 0);
    if (total > 100000) { bullishScore += 20; reasons.push(`Fresh PE writing: +${formatOI(total)} OI`); }
    else if (total > 50000) { bullishScore += 10; reasons.push(`Moderate PE writing: +${formatOI(total)}`); }
  }

  const peUnwind = strikes.filter((s) => s.strike <= currentPrice + 100 && s.pe.oiChg < -10000).sort((a, b) => a.pe.oiChg - b.pe.oiChg);
  if (peUnwind.length >= 2) { bearishScore += 15; reasons.push("PE unwinding (support breaking)"); }

  const ceUnwind = strikes.filter((s) => s.strike >= currentPrice - 100 && s.ce.oiChg < -10000).sort((a, b) => a.ce.oiChg - b.ce.oiChg);
  if (ceUnwind.length >= 2) { bullishScore += 15; reasons.push("CE unwinding (resistance breaking)"); }

  const net = bullishScore - bearishScore;
  if (reasons.length === 0) reasons.push("No significant OI activity");
  return { direction: net > 10 ? "bullish" : net < -10 ? "bearish" : "neutral", strength: Math.min(100, Math.abs(net) * 3), reasons };
}

export function interpretVIX(vix: number | null): { signal: number; label: string; reasons: string[] } {
  if (!vix) return { signal: 0, label: "N/A", reasons: ["VIX unavailable"] };
  const reasons: string[] = [];
  let signal = 0, label = "normal";
  
  // IMPROVED VIX INTERPRETATION: More sensitive to reversals, better accuracy
  if (vix > 25) { 
    signal = 25; 
    label = "panic_fear"; 
    reasons.push(`VIX ${vix.toFixed(1)} - PANIC LEVEL: reversal risk high (context only, not a tested signal)`); 
  }
  else if (vix > 22) { 
    signal = 20; 
    label = "extreme_fear"; 
    reasons.push(`VIX ${vix.toFixed(1)} - Extreme fear: reversal possible (context only, not a tested signal)`); 
  }
  else if (vix > 18) { 
    signal = 14; 
    label = "fear"; 
    reasons.push(`VIX ${vix.toFixed(1)} - Elevated fear: Watch for reversal`); 
  }
  else if (vix > 14) { 
    signal = 6; 
    label = "slightly_elevated"; 
    reasons.push(`VIX ${vix.toFixed(1)} - Slightly elevated, neutral bias`); 
  }
  else if (vix < 10) { 
    signal = -20; 
    label = "extreme_complacency"; 
    reasons.push(`VIX ${vix.toFixed(1)} - EXTREME complacency: pullback risk (context only, not a tested signal)`); 
  }
  else if (vix < 12) { 
    signal = -12; 
    label = "complacency"; 
    reasons.push(`VIX ${vix.toFixed(1)} - Low volatility: Pullback likely`); 
  }
  else if (vix < 14) { 
    signal = -6; 
    label = "calm"; 
    reasons.push(`VIX ${vix.toFixed(1)} - Calm: Watch for reversals`); 
  }
  else { 
    signal = 0;
    label = "normal";
    reasons.push(`VIX ${vix.toFixed(1)} - Normal/balanced`); 
  }
  return { signal, label, reasons };
}

// ─── Synthetic OI Estimation (fallback when NSE unavailable) ────────────────
// Estimates support/resistance and direction from price data patterns

export function estimateOI(
  currentPrice: number,
  dayHigh: number,
  dayLow: number,
  changePercent: number,
  intradayMomentum: string,
  consecutiveBullish: number,
  consecutiveBearish: number
): OIAnalysis {
  const reasons: string[] = [];
  let oiScore = 0;

  const step = 50;
  const atmStrike = Math.round(currentPrice / step) * step;

  // Use realistic support/resistance based on price levels
  let support = atmStrike - step; // Default: one step below ATM
  let resistance = atmStrike + step; // Default: one step above ATM

  // If we have day range, use it for better estimation
  if (dayHigh > 0 && dayLow > 0 && dayHigh > dayLow) {
    const range = dayHigh - dayLow;
    support = Math.round((currentPrice - range * 0.4) / step) * step;
    resistance = Math.round((currentPrice + range * 0.4) / step) * step;
  }

  // Ensure support < currentPrice < resistance
  if (support >= currentPrice) support = atmStrike - step;
  if (resistance <= currentPrice) resistance = atmStrike + step;

  // Estimate OI distribution based on price action
  let supportOi = 0, resistanceOi = 0;
  const baseOI = 600000; // Base OI for active strikes

  if (intradayMomentum.includes("down") || consecutiveBearish >= 2) {
    // Bearish: Heavy PE OI at support (writers defending)
    const bearishStrength = Math.min(consecutiveBearish, 5);
    supportOi = Math.round(baseOI + bearishStrength * 200000);
    resistanceOi = Math.round(baseOI * 0.5);
    oiScore -= 15;
    reasons.push(`Estimated PE OI buildup at ₹${support.toLocaleString("en-IN")} (sellers defending)`);
  } else if (intradayMomentum.includes("up") || consecutiveBullish >= 2) {
    // Bullish: Heavy CE OI at resistance (writers defending)
    const bullishStrength = Math.min(consecutiveBullish, 5);
    resistanceOi = Math.round(baseOI + bullishStrength * 200000);
    supportOi = Math.round(baseOI * 0.5);
    oiScore += 15;
    reasons.push(`Estimated CE OI buildup at ₹${resistance.toLocaleString("en-IN")} (sellers defending)`);
  } else {
    supportOi = Math.round(baseOI * 0.8);
    resistanceOi = Math.round(baseOI * 0.8);
    reasons.push("Balanced estimated OI");
  }

  // PCR estimation
  const pcr = supportOi > 0 && resistanceOi > 0 ? supportOi / resistanceOi : 1.0;
  const pcrInfo = interpretPCR(pcr);
  oiScore += pcrInfo.signal;
  reasons.push(pcrInfo.description + " (estimated)");

  // Smart money estimation (based on consecutive candles = institutional flow)
  let smartDir: "bullish" | "bearish" | "neutral" = "neutral";
  let smartStrength = 0;

  if (consecutiveBullish >= 4) { smartDir = "bullish"; smartStrength = 75; oiScore += 20; reasons.push(`${consecutiveBullish} consecutive bullish → Strong institutional buying`); }
  else if (consecutiveBearish >= 4) { smartDir = "bearish"; smartStrength = 75; oiScore -= 20; reasons.push(`${consecutiveBearish} consecutive bearish → Strong institutional selling`); }
  else if (consecutiveBullish >= 2) { smartDir = "bullish"; smartStrength = 40; oiScore += 12; reasons.push(`${consecutiveBullish} consecutive bullish candles`); }
  else if (consecutiveBearish >= 2) { smartDir = "bearish"; smartStrength = 40; oiScore -= 12; reasons.push(`${consecutiveBearish} consecutive bearish candles`); }

  // Price position relative to support/resistance
  const distToSupport = ((currentPrice - support) / currentPrice) * 100;
  const distToResistance = ((resistance - currentPrice) / currentPrice) * 100;
  if (distToSupport < 0.2 && distToResistance > 0.5) { oiScore += 12; reasons.push(`Price near support ₹${support.toLocaleString("en-IN")} — Bullish edge`); }
  if (distToResistance < 0.2 && distToSupport > 0.5) { oiScore -= 12; reasons.push(`Price near resistance ₹${resistance.toLocaleString("en-IN")} — Bearish edge`); }

  oiScore = Math.max(-100, Math.min(100, oiScore));

  // Max pain estimation (gravity towards ATM or recent consolidation)
  const maxPain = changePercent > 0.3 ? support : changePercent < -0.3 ? resistance : atmStrike;

  // Top OI strikes (estimated)
  const topCeOi = [
    { strike: resistance + step, oi: Math.round(resistanceOi * 0.7), oiChg: Math.round(resistanceOi * 0.1), ltp: 0 },
    { strike: resistance, oi: resistanceOi, oiChg: Math.round(resistanceOi * 0.18), ltp: 0 },
    { strike: resistance - step, oi: Math.round(resistanceOi * 0.4), oiChg: Math.round(resistanceOi * 0.06), ltp: 0 },
    { strike: atmStrike, oi: Math.round(baseOI * 0.3), oiChg: 0, ltp: 0 },
  ];
  const topPeOi = [
    { strike: support - step, oi: Math.round(supportOi * 0.6), oiChg: Math.round(supportOi * 0.08), ltp: 0 },
    { strike: support, oi: supportOi, oiChg: Math.round(supportOi * 0.15), ltp: 0 },
    { strike: support + step, oi: Math.round(supportOi * 0.4), oiChg: Math.round(supportOi * 0.06), ltp: 0 },
    { strike: atmStrike, oi: Math.round(baseOI * 0.3), oiChg: 0, ltp: 0 },
  ];

  return {
    pcr, pcrLabel: pcrInfo.label, maxPain,
    support, resistance, supportOi, resistanceOi,
    totalCeOi: resistanceOi * 5, totalPeOi: supportOi * 5,
    smartMoneyDir: smartDir, smartMoneyStrength: smartStrength,
    indiaVix: null, vixSignal: "N/A", oiScore,
    reasons, topCeOi, topPeOi, data_source: "estimated",
  };
}

// ─── Master Analysis Function ──────────────────────────────────────────────

export async function analyzeOI(
  symbol: string = "NIFTY",
  currentPrice: number = 0,
  dayHigh: number = 0,
  dayLow: number = 0,
  changePercent: number = 0,
  intradayMomentum: string = "neutral",
  consecutiveBullish: number = 0,
  consecutiveBearish: number = 0
): Promise<OIAnalysis> {
  const emptyResult: OIAnalysis = {
    pcr: 0, pcrLabel: "neutral", maxPain: 0,
    support: 0, resistance: 0, supportOi: 0, resistanceOi: 0,
    totalCeOi: 0, totalPeOi: 0,
    smartMoneyDir: "neutral", smartMoneyStrength: 0,
    indiaVix: null, vixSignal: "N/A",
    oiScore: 0, reasons: ["Analyzing..."],
    topCeOi: [], topPeOi: [], data_source: "none",
  };

  // ═══ ENHANCED: Try Angel One real-time OI first (most accurate) ═══
  if ((symbol === "NIFTY" || symbol === "BANKNIFTY") && currentPrice > 0) {
    const atmStrike = Math.round(currentPrice / (symbol === "NIFTY" ? 50 : 100)) * (symbol === "NIFTY" ? 50 : 100);
    const { ceOptions, peOptions, error: aoError } = await getNiftyOptionChain(atmStrike, symbol as "NIFTY" | "BANKNIFTY");

    if (!aoError && ceOptions.length > 0 && peOptions.length > 0) {
      // Real-time Angel One OI data available
      const oiFlow = analyzeOIFlow(ceOptions, peOptions, currentPrice);
      return buildAnalysisFromAngelOneOI(ceOptions, peOptions, oiFlow, currentPrice, symbol);
    } else {
      console.log(`[OI] Angel One data unavailable for ${symbol}:`, aoError);
    }
  }

  // Try NSE option chain as secondary source
  const { strikes, error } = await fetchOptionChain(symbol);
  if (!error && strikes.length > 0) {
    return buildAnalysis(strikes, currentPrice);
  }

  // Fallback: use synthetic estimation from price data
  console.log("[OI] Both Angel One and NSE unavailable, using synthetic estimation");
  const effectiveHigh = dayHigh > 0 ? dayHigh : currentPrice * 1.005;
  const effectiveLow = dayLow > 0 ? dayLow : currentPrice * 0.995;
  return estimateOI(currentPrice, effectiveHigh, effectiveLow, changePercent, intradayMomentum, consecutiveBullish, consecutiveBearish);
}

/**
 * Enhanced OI Analysis using real-time Angel One OI data
 * Provides better accuracy for signal confirmation
 */
function buildAnalysisFromAngelOneOI(
  ceQuotes: OptionQuote[],
  peQuotes: OptionQuote[],
  oiFlow: ReturnType<typeof analyzeOIFlow>,
  currentPrice: number,
  symbol: string
): OIAnalysis {
  const reasons: string[] = [`✓ Real-time OI from Angel One (ATM ±4 strikes, ${ceQuotes.length + peQuotes.length} contracts)`];
  let oiScore = 0;

  // PCR Analysis
  const pcr = oiFlow.pcr;
  let pcrLabel = "neutral";
  if (pcr >= 1.4) { pcrLabel = "extreme_bullish"; oiScore += 25; reasons.push(`PCR ${pcr.toFixed(2)} - Extreme PE writing`); }
  else if (pcr >= 1.2) { pcrLabel = "bullish"; oiScore += 15; reasons.push(`PCR ${pcr.toFixed(2)} - Bullish bias`); }
  else if (pcr >= 0.8) { pcrLabel = "neutral"; oiScore += 0; reasons.push(`PCR ${pcr.toFixed(2)} - Balanced`); }
  else if (pcr >= 0.6) { pcrLabel = "bearish"; oiScore -= 15; reasons.push(`PCR ${pcr.toFixed(2)} - Bearish bias`); }
  else { pcrLabel = "extreme_bearish"; oiScore -= 25; reasons.push(`PCR ${pcr.toFixed(2)} - Heavy CE writing`); }

  // Smart Money Direction (from real-time OI flow)
  const smartMoneyDir = oiFlow.smartMoneyDirection;
  const smartMoneyStrength = oiFlow.confidence;

  if (smartMoneyDir === "bullish") {
    oiScore += 20;
    reasons.push(`Smart Money BULLISH (${smartMoneyStrength.toFixed(0)}% confidence)`);
  } else if (smartMoneyDir === "bearish") {
    oiScore -= 20;
    reasons.push(`Smart Money BEARISH (${smartMoneyStrength.toFixed(0)}% confidence)`);
  }

  // Total OI
  const totalCeOi = ceQuotes.reduce((s, q) => s + q.openInterest, 0);
  const totalPeOi = peQuotes.reduce((s, q) => s + q.openInterest, 0);

  // Find ATM options and nearby support/resistance based on OI concentration
  const atmStrike = Math.round(currentPrice / (symbol === "NIFTY" ? 50 : 100)) * (symbol === "NIFTY" ? 50 : 100);
  const supportStrike = atmStrike - (symbol === "NIFTY" ? 50 : 100);
  const resistanceStrike = atmStrike + (symbol === "NIFTY" ? 50 : 100);

  const peAtSupport = peQuotes.find((q) => q.tradingsymbol.includes(supportStrike + "PE"));
  const ceAtResistance = ceQuotes.find((q) => q.tradingsymbol.includes(resistanceStrike + "CE"));

  const supportOi = peAtSupport?.openInterest || 0;
  const resistanceOi = ceAtResistance?.openInterest || 0;

  // Fresh OI activity tracking
  const freshCeActivity = ceQuotes.reduce((s, q) => s + Math.max(0, q.openInterestChange), 0);
  const freshPeActivity = peQuotes.reduce((s, q) => s + Math.max(0, q.openInterestChange), 0);

  if (freshPeActivity > 100000) {
    oiScore += 15;
    reasons.push(`Fresh PE writing: +${formatOI(freshPeActivity)} (Bullish)`);
  }

  if (freshCeActivity > 100000) {
    oiScore -= 15;
    reasons.push(`Fresh CE writing: +${formatOI(freshCeActivity)} (Bearish)`);
  }

  // ATM volatility (from IV in quotes)
  const avgIV = (ceQuotes.reduce((s, q) => s + q.iv, 0) + peQuotes.reduce((s, q) => s + q.iv, 0)) / (ceQuotes.length + peQuotes.length);
  if (avgIV > 35) {
    reasons.push(`High IV: ${avgIV.toFixed(1)}% (Elevated volatility)`);
  }

  // Get top strikes by OI
  const topCeOi = ceQuotes
    .sort((a, b) => b.openInterest - a.openInterest)
    .slice(0, 5)
    .map((q) => ({ strike: strikeFromSymbol(q.tradingsymbol), oi: q.openInterest, oiChg: q.openInterestChange, ltp: q.ltp }));

  const topPeOi = peQuotes
    .sort((a, b) => b.openInterest - a.openInterest)
    .slice(0, 5)
    .map((q) => ({ strike: strikeFromSymbol(q.tradingsymbol), oi: q.openInterest, oiChg: q.openInterestChange, ltp: q.ltp }));

  oiScore = Math.max(-100, Math.min(100, oiScore));

  return {
    pcr,
    pcrLabel,
    maxPain: atmStrike, // Use ATM as max pain estimate when exact calculation not available
    support: supportStrike,
    resistance: resistanceStrike,
    supportOi,
    resistanceOi,
    totalCeOi,
    totalPeOi,
    smartMoneyDir,
    smartMoneyStrength,
    indiaVix: null,
    vixSignal: "N/A",
    oiScore,
    reasons,
    topCeOi,
    topPeOi,
    data_source: "angel_one_realtime",
  };
}

// "NIFTY01DEC2625350CE" -> 25350  (old code stripped letters and parseInt'd "01DEC2625350" -> 1)
function strikeFromSymbol(sym: string): number {
  const m = sym.match(/\d{2}[A-Z]{3}\d{2}(\d+)(CE|PE)$/);
  return m ? parseInt(m[1], 10) : 0;
}

function buildAnalysis(strikes: OptionStrike[], currentPrice: number): OIAnalysis {
  const reasons: string[] = ["OI data from NSE"];
  let oiScore = 0;

  const pcr = calculatePCR(strikes);
  const pcrInfo = interpretPCR(pcr);
  oiScore += pcrInfo.signal;
  reasons.push(pcrInfo.description);

  let totalCeOi = 0, totalPeOi = 0;
  for (const s of strikes) { totalCeOi += s.ce.oi; totalPeOi += s.pe.oi; }

  const sr = findSupportResistance(strikes, currentPrice);
  if (sr.support > 0) reasons.push(`Support: ₹${sr.support.toLocaleString("en-IN")} (OI: ${formatOI(sr.supportOi)})`);
  if (sr.resistance > 0 && sr.resistance < Infinity) reasons.push(`Resistance: ₹${sr.resistance.toLocaleString("en-IN")} (OI: ${formatOI(sr.resistanceOi)})`);

  const distToSupport = (currentPrice - sr.support) / currentPrice * 100;
  const distToResistance = (sr.resistance < Infinity ? sr.resistance : currentPrice * 1.02 - currentPrice) / currentPrice * 100;
  if (distToSupport < 0.3 && distToResistance > 0.5) { oiScore += 10; reasons.push("Price near support"); }
  if (distToResistance < 0.3 && distToSupport > 0.5) { oiScore -= 10; reasons.push("Price near resistance"); }

  const maxPain = calculateMaxPain(strikes);
  if (maxPain > 0) reasons.push(`Max Pain: ₹${maxPain.toLocaleString("en-IN")}`);

  const sm = analyzeSmartMoney(strikes, currentPrice);
  oiScore += sm.direction === "bullish" ? Math.round(sm.strength * 0.3) : sm.direction === "bearish" ? -Math.round(sm.strength * 0.3) : 0;
  if (sm.direction !== "neutral") reasons.push(`Smart Money: ${sm.direction.toUpperCase()} (${sm.strength}%)`);
  for (const r of sm.reasons) { if (!reasons.includes(r)) reasons.push(r); }

  const topCeOi = strikes.filter((s) => s.ce.oi > 0).sort((a, b) => b.ce.oi - a.ce.oi).slice(0, 5).map((s) => ({ strike: s.strike, oi: s.ce.oi, oiChg: s.ce.oiChg, ltp: s.ce.ltp }));
  const topPeOi = strikes.filter((s) => s.pe.oi > 0).sort((a, b) => b.pe.oi - a.pe.oi).slice(0, 5).map((s) => ({ strike: s.strike, oi: s.pe.oi, oiChg: s.pe.oiChg, ltp: s.pe.ltp }));

  oiScore = Math.max(-100, Math.min(100, oiScore));

  return {
    pcr, pcrLabel: pcrInfo.label, maxPain,
    support: sr.support, resistance: sr.resistance < Infinity ? sr.resistance : 0,
    supportOi: sr.supportOi, resistanceOi: sr.resistanceOi,
    totalCeOi, totalPeOi,
    smartMoneyDir: sm.direction, smartMoneyStrength: sm.strength,
    indiaVix: null, vixSignal: "N/A", oiScore,
    reasons, topCeOi, topPeOi, data_source: "nse_live",
  };
}

function formatOI(oi: number): string {
  if (oi >= 10000000) return `${(oi / 10000000).toFixed(1)}Cr`;
  if (oi >= 100000) return `${(oi / 100000).toFixed(1)}L`;
  if (oi >= 1000) return `${(oi / 1000).toFixed(1)}K`;
  return String(oi);
}

export function formatOIForDisplay(oi: number): string {
  return formatOI(oi);
}
