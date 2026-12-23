import { NextRequest, NextResponse } from "next/server";
import { getStatus, INSTRUMENTS, getData, getOptionPrice, getIntradayHistorical, getIndexLTP } from "@/lib/angelone";
import { analyzeSymbol, scoreIntraday, scoreOneMinute, validateDualTimeframe, computeConfluenceSignal } from "@/lib/strategy";
import { findATMOptions, ensureFreshScripMaster } from "@/lib/scripmaster";
import { bsCall, bsPut } from "@/lib/indicators";
import { analyzeOI, fetchOptionChain, fetchIndiaVIX, interpretVIX } from "@/lib/option-chain";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const ML_SERVER = process.env.ML_SERVER_URL || "http://127.0.0.1:3001";

// ─── Trade Lock (server memory) ───────────────────────────────────────────────

interface ActiveTrade {
  signal: string; entry: number; target: number; stopLoss: number;
  ceEntry: number; peEntry: number; timestamp: number; symbol: string;
}
const activeTrades: Record<string, ActiveTrade | null> = {};
const signalHistory: Array<{ signal: string; score: number; timestamp: number }> = [];

// V9: Remember last ML signal so it persists across polling within same candle
interface LastMLSignal {
  signal: string;
  timestamp: number;
  confidence: number;
  mlPrediction: Record<string, any> | null;
}
const lastMLSignals: Record<string, LastMLSignal | null> = {};
const ML_SIGNAL_TTL_MS = 5 * 60 * 1000; // 5 minutes TTL for remembered signal

export async function GET(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const endpoint = path.join("/");
  try {
    if (endpoint === "health") return NextResponse.json({ status: getStatus().logged_in ? "ok" : "degraded", angel_one: getStatus() });
    if (endpoint.startsWith("options-signal/")) {
      const symbol = endpoint.replace("options-signal/", "").toUpperCase();
      if (symbol !== "NIFTY" && symbol !== "BANKNIFTY") return NextResponse.json({ error: "Only NIFTY/BANKNIFTY" }, { status: 400 });
      return await handleOptionsSignal(symbol);
    }
    if (endpoint === "trade-status") {
      const t = activeTrades["NIFTY"];
      return NextResponse.json({ has_active_trade: t !== null && Date.now() - t.timestamp < 30 * 60 * 1000, trade: t || null });
    }
    if (endpoint.startsWith("prices/")) {
      const symbol = endpoint.replace("prices/", "").toUpperCase();
      return await handlePriceOnly(symbol);
    }
    if (endpoint.startsWith("oi-analysis/")) {
      const symbol = endpoint.replace("oi-analysis/", "").toUpperCase();
      return await handleOIAnalysis(symbol);
    }
    if (endpoint.startsWith("option-chain/")) {
      const symbol = endpoint.replace("option-chain/", "").toUpperCase();
      return await handleOptionChain(symbol);
    }
    if (endpoint === "vix") {
      return await handleVIX();
    }
    if (endpoint.startsWith("signal/")) {
      const symbol = endpoint.replace("signal/", "").toUpperCase();
      if (!INSTRUMENTS[symbol]) return NextResponse.json({ error: `Unknown: ${symbol}` }, { status: 400 });
      return NextResponse.json(await analyzeSymbol(symbol));
    }
    return NextResponse.json({ error: `Unknown: ${endpoint}` }, { status: 404 });
  } catch (err: unknown) {
    return NextResponse.json({ error: err instanceof Error ? err.message : "Error" }, { status: 500 });
  }
}

export async function POST(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const endpoint = path.join("/");
  try {
    if (endpoint === "trade-lock") {
      const body = await request.json();
      const { signal, entry, target, stopLoss, ceEntry, peEntry, symbol } = body;
      const key = symbol || "NIFTY";
      if (activeTrades[key]) return NextResponse.json({ error: "Trade already active" }, { status: 400 });
      activeTrades[key] = { signal, entry, target, stopLoss, ceEntry, peEntry, timestamp: Date.now(), symbol: key };
      return NextResponse.json({ success: true });
    }
    if (endpoint === "trade-close") {
      const body = await request.json();
      const key = body.symbol || "NIFTY";
      const t = activeTrades[key];
      activeTrades[key] = null;
      signalHistory.length = 0; // Clear signal history on trade close
      return NextResponse.json({ success: true, closed_trade: t });
    }
    if (endpoint === "trade-reset") {
      // Reset all trades and signal history
      for (const key of Object.keys(activeTrades)) activeTrades[key] = null;
      signalHistory.length = 0;
      return NextResponse.json({ success: true, message: "All trades reset" });
    }
    return NextResponse.json({ error: "Unknown" }, { status: 404 });
  } catch (err: unknown) {
    return NextResponse.json({ error: err instanceof Error ? err.message : "Error" }, { status: 500 });
  }
}

function calcBSFallback(indexPrice: number, strike: number, ot: "CE" | "PE", dte: number): number {
  const t = Math.max(dte / 365, 1 / 365);
  return Math.round((ot === "CE" ? bsCall(indexPrice, strike, t, 0.07, 0.13) : bsPut(indexPrice, strike, t, 0.07, 0.13)) * 100) / 100;
}

async function handleOptionsSignal(symbol: "NIFTY" | "BANKNIFTY") {
  const signalData = await analyzeSymbol(symbol);
  const { data: dailyData } = await getData(symbol);

  // Fetch LTP first — works even when dailyData is unavailable (market closed)
  const { data: ltpData } = await getIndexLTP(symbol);

  // Price fallback chain: LTP → last daily candle → hardcoded fallback
  const lastDailyClose = (dailyData && dailyData.length > 0) ? dailyData[dailyData.length - 1].close : 0;
  // V12: never invent a price (the old 22500 fallback priced options at a wrong strike)
  const indexPrice = ltpData?.ltp || lastDailyClose || 0;
  const liveChangePct = ltpData?.changePercent || 0;

  // Only fail if truly no price available
  if (indexPrice <= 0) return NextResponse.json({ error: "Price data unavailable", symbol });

  // Intraday 5-min momentum
  const { data: intradayCandles } = await getIntradayHistorical(symbol, 60);
  const intradayResult = scoreIntraday(intradayCandles || []);

  // ATM options discovery & live quotes (V6: fetched first so ML engine receives real prices)
  await ensureFreshScripMaster();
  const pair = findATMOptions(symbol, indexPrice);
  if (!pair || !pair.ce || !pair.pe) return NextResponse.json({ error: "No ATM options", symbol, index_price: indexPrice });

  const ist = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata" }));
  const months: Record<string, number> = { JAN: 0, FEB: 1, MAR: 2, APR: 3, MAY: 4, JUN: 5, JUL: 6, AUG: 7, SEP: 8, OCT: 9, NOV: 10, DEC: 11 };
  const expDate = new Date(parseInt(pair.expiry.slice(5, 9)), months[pair.expiry.slice(2, 5)] || 0, parseInt(pair.expiry.slice(0, 2)));
  const daysToExpiry = Math.max(1, Math.ceil((expDate.getTime() - ist.getTime()) / 86400000));

  // Option prices
  let ceLtp = 0, peLtp = 0, ceSource = "error", peSource = "error";
  const ceR = await getOptionPrice(pair.ce.token, "NFO", pair.ce.symbol);
  ceLtp = ceR.ltp; ceSource = ceR.source;
  await sleep(350);
  const peR = await getOptionPrice(pair.pe.token, "NFO", pair.pe.symbol);
  peLtp = peR.ltp; peSource = peR.source;
  if (ceLtp <= 0) { ceLtp = calcBSFallback(indexPrice, pair.atmStrike, "CE", daysToExpiry); ceSource = "black_scholes"; }
  if (peLtp <= 0) { peLtp = calcBSFallback(indexPrice, pair.atmStrike, "PE", daysToExpiry); peSource = "black_scholes"; }

  // Parallel fetch: OI Analysis + VIX + ML Engine with REAL option prices
  const [oiResult, vixValue, mlPrediction, atcSetup, atcPaper] = await Promise.all([
    analyzeOI(
      symbol, indexPrice,
      ltpData?.high || 0, ltpData?.low || 0,
      liveChangePct,
      intradayResult.momentum,
      intradayResult.consecutiveUp,
      intradayResult.consecutiveDown
    ).catch(() => null),
    fetchIndiaVIX(),
    // V12 ML Engine (closed-candle decision, cached per candle on the ML server)
    fetch(`${ML_SERVER}/predict?ce_ltp=${ceLtp}&pe_ltp=${peLtp}`, { signal: AbortSignal.timeout(12_000) })
      .then(r => r.ok ? r.json() : null)
      .catch(() => null) as Promise<Record<string, any> | null>,
    // V14: ATC option setup (the ONLY setup with positive option-P&L evidence) drives the top signal
    fetch(`${ML_SERVER}/setups`, { signal: AbortSignal.timeout(20_000) })
      .then(r => r.ok ? r.json() : null)
      .catch(() => null) as Promise<Record<string, any> | null>,
    fetch(`${ML_SERVER}/setups/paper?limit=5`, { signal: AbortSignal.timeout(10_000) })
      .then(r => r.ok ? r.json() : null)
      .catch(() => null) as Promise<Record<string, any> | null>,
  ]);

  // VIX signal
  let vixSignal = 0;
  let vixLabel = "N/A";
  if (vixValue && vixValue > 0) {
    const vixInfo = interpretVIX(vixValue);
    vixSignal = vixInfo.signal;
    vixLabel = vixInfo.label;
  }

  // 1-minute data for dual-timeframe validation
  const { data: oneMinCandles } = await getIntradayHistorical(symbol, 10);
  const oneMinResult = scoreOneMinute(oneMinCandles || []);
  
  let dualTfValidation = {
    isValid: true, confluence: false, confidenceAdjustment: 0, reasons: [] as string[]
  };
  let dualTfBonus = 0;
  let dualTfReasons: string[] = [];

  // Confluence
  const confluence = computeConfluenceSignal(
    (signalData.score as number) || 0,
    intradayResult,
    liveChangePct,
    oiResult?.oiScore || 0,
    vixSignal
  );
  const indicators = signalData.indicators as Record<string, any>;

  // === V14 SIGNAL ARCHITECTURE: the ATC option setup drives the top signal ==================
  // ATC (Afternoon Trend Continuation) is the only setup with positive evidence in real option P&L
  // (+6.85 pts/trade over 233 trades, both halves positive). Until it passes 30 real-quote paper
  // trades it is a CANDIDATE: BUY is shown with a PAPER label. The V12 direction model tested
  // negative in option P&L (CE -4.1 / PE -2.0 pts/trade) -> shown as information only, never BUY.
  let isStable = false;
  let displaySignal = "AVOID";
  const atcValidation = atcSetup?.validation || atcPaper?.validation || {};
  const atcValidated = atcValidation.validated === true;
  const paperTag = atcValidated ? "VALIDATED" : `PAPER — candidate ${atcValidation.paper_trades ?? 0}/${atcValidation.required ?? 30}`;
  const todayIST = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata" })).toISOString().slice(0, 10);
  const openAtc = ((atcPaper?.trades || []) as Record<string, any>[]).find(t => t.status === "OPEN" && String(t.day) === todayIST);
  let atcSide: "CE" | "PE" | null = null;
  let atcInfo: Record<string, any> | null = null;

  if (openAtc) {
    atcSide = openAtc.side === "CE" ? "CE" : "PE";
    displaySignal = atcSide === "CE" ? "BUY_CALL" : "BUY_PUT"; isStable = true;
    atcInfo = { state: "POSITION_OPEN", instrument: openAtc.symbol, entry: openAtc.entry_fill, stop: openAtc.stop_premium, exit_time: "15:10" };
    confluence.reasons.unshift(`📄 ATC ${paperTag}: position OPEN in ${openAtc.symbol} @ ₹${Number(openAtc.entry_fill).toFixed(2)} — stop ₹${Number(openAtc.stop_premium).toFixed(2)} (−35%), exit 15:10, no target`);
  } else if (atcSetup && atcSetup.status === "ACTIVE" && atcSetup.side) {
    atcSide = atcSetup.side === "CE" ? "CE" : "PE";
    displaySignal = atcSide === "CE" ? "BUY_CALL" : "BUY_PUT"; isStable = true;
    const p = atcSetup.option_plan || {};
    atcInfo = { state: "ACTIVE", instrument: p.instrument, entry: p.ask ?? p.premium_live ?? p.premium_model, stop: p.stop_premium, exit_time: p.exit_time || "15:10", strength: atcSetup.strength };
    confluence.reasons.unshift(`📄 ATC ${paperTag}: BUY ${p.instrument || atcSide} at the ${atcSetup.slot} slot (${atcSetup.strength}) — stop −35%, hold to 15:10, no target`);
  } else if (atcSetup) {
    const failing = ((atcSetup.conditions || []) as Record<string, any>[]).filter(c => !c.pass).map(c => c.name);
    confluence.reasons.unshift(`🕒 ATC ${atcSetup.status || "INACTIVE"} (${paperTag}) — checks 12:00–14:30 only` +
      (failing.length && atcSetup.status !== "INACTIVE" ? `; waiting for: ${failing.join(", ")}` : ""));
  } else {
    confluence.reasons.unshift("⚠️ Option-setup engine unreachable — no signals (never guesses)");
  }
  if (displaySignal !== "AVOID") {
    confluence.finalScore = displaySignal === "BUY_CALL" ? Math.max(confluence.finalScore, 45) : Math.min(confluence.finalScore, -45);
    confluence.confidence = atcValidated ? 70 : 50;
    if (!atcValidated) confluence.reasons.unshift("⚠️ PAPER SIGNAL — ATC is still being verified with real quotes. Not a real-money signal yet.");
  }
  // V12 direction model: information only
  if (mlPrediction && mlPrediction.signal) {
    const s = mlPrediction.signal === "BUY_CE" || mlPrediction.signal === "BUY_PE" ? `would say ${mlPrediction.signal}` : (mlPrediction.reason || "no trade");
    confluence.reasons.push(`ℹ️ V12 model (info only, tested negative): ${s}`);
  } else {
    confluence.reasons.push("ℹ️ V12 model offline");
  }

  // Dual-timeframe validation
  const signalDirection = displaySignal.includes("CALL") ? "bullish" : 
                         displaySignal.includes("PUT") ? "bearish" : "neutral";
  
  if (signalDirection !== "neutral" && oneMinCandles && oneMinCandles.length >= 2) {
    dualTfValidation = validateDualTimeframe(oneMinResult, intradayResult, signalDirection);
    if (!dualTfValidation.isValid && displaySignal !== "AVOID") {
      confluence.reasons.push("⚠️ 1-min micro-trend conflicts with 5-min signal");
    }
    dualTfBonus = dualTfValidation.confidenceAdjustment;
    dualTfReasons = dualTfValidation.reasons;
  }

  // Trade lock check
  const activeTrade = activeTrades[symbol];
  if (activeTrade && Date.now() - activeTrade.timestamp < 5 * 60 * 1000) {
    const elapsed = Math.floor((Date.now() - activeTrade.timestamp) / 1000);
    const remaining = Math.max(0, 300 - elapsed);
    return NextResponse.json({
      symbol, index_price: Math.round(indexPrice * 100) / 100, change_percent: liveChangePct,
      signal: activeTrade.signal, trade_locked: true, locked_signal: activeTrade.signal,
      overall_score: confluence.finalScore, confidence: confluence.confidence,
      reasons: [`Trade in progress (${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, '0')} left)`],
      data_source: "angel_one", timestamp: Math.floor(Date.now() / 1000),
    });
  }
  if (activeTrade) activeTrades[symbol] = null;

  const absScore = Math.abs(confluence.finalScore);
  const isBull = displaySignal.includes("CALL");
  const isBear = displaySignal.includes("PUT");

  function buildSide(ltp: number, rec: boolean, side: "CALL" | "PUT", src: string, lot: number) {
    if (!rec) return { ltp: Math.round(ltp * 100) / 100, action: "AVOID", entry: Math.round(ltp * 100) / 100, target: 0, stop_loss: 0, risk_reward: 0, potential_profit_pct: 0, potential_loss_pct: 0, expected_profit: 0, expected_loss: 0, signal_strength: "NONE", hold_time: "", reasons: [] as string[], price_source: src, net_change: 0, pct_change: 0 };
    if (atcSide && atcInfo && ((side === "CALL") === (atcSide === "CE"))) {
      // V14 ATC plan: one entry, premium stop -35%, NO target, hold to 15:10
      const e = Math.round(Number(atcInfo.entry || ltp) * 100) / 100;
      const stop = Math.round(Number(atcInfo.stop || e * 0.65) * 100) / 100;
      const risk = Math.max(e - stop, 0);
      return { ltp: Math.round(ltp * 100) / 100, action: `BUY_${side}`, entry: e, target: 0, stop_loss: stop, risk_reward: 0,
        potential_profit_pct: 0, potential_loss_pct: 35, expected_profit: 0, expected_loss: Math.round(risk * lot),
        signal_strength: atcInfo.strength || (atcInfo.state === "POSITION_OPEN" ? "OPEN" : "ATC"),
        hold_time: `Hold to ${atcInfo.exit_time || "15:10"} — no target`,
        reasons: [`${atcInfo.instrument || ""}`.trim() || `ATM ${side}`, paperTag, "Exit 15:10 or stop −35%"],
        price_source: src, net_change: 0, pct_change: 0, paper: !atcValidated, instrument: atcInfo.instrument } as any;
    }
    const entry = Math.round(ltp * 100) / 100;
    let tp = 0.15, sl = 0.05, ht = "2-5 min";
    if (absScore < 40) { tp = 0.10; sl = 0.06; ht = "5-10 min"; }
    if (absScore < 25) { tp = 0.06; sl = 0.07; ht = "5-15 min"; }
    if (daysToExpiry <= 1) { tp *= 0.7; sl *= 0.8; ht = "1-3 min"; }

    let target = Math.round((entry * (1 + tp)) * 100) / 100;
    let stopLoss = Math.round((entry * (1 - sl)) * 100) / 100;
    let targetPct = Math.round(tp * 10000) / 100;
    let slPct = Math.round(sl * 10000) / 100;
    let holdTime = ht;

    // V6: Use ML dynamic targets and real stop loss if available
    if (mlPrediction && mlPrediction.dynamic_targets && mlPrediction.target_price > 0) {
      target = mlPrediction.target_price;
      stopLoss = mlPrediction.sl_price;
      targetPct = mlPrediction.dynamic_targets.target_pct;
      slPct = mlPrediction.dynamic_targets.sl_pct;
      holdTime = mlPrediction.dynamic_targets.hold_time || ht;
    }

    const risk = Math.abs(entry - stopLoss), reward = Math.abs(target - entry);
    const rr = risk > 0 ? Math.round((reward / risk) * 100) / 100 : 0;
    const str = absScore >= 40 ? "STRONG" : absScore >= 25 ? "MODERATE" : "WEAK";
    const ep = Math.round(reward * lot), el = Math.round(risk * lot);
    const reasons: string[] = [];
    if (side === "CALL") { reasons.push(`Bullish (${str})`); if (intradayResult.consecutiveUp >= 2) reasons.push(`${intradayResult.consecutiveUp} green candles`); }
    else { reasons.push(`Bearish (${str})`); if (intradayResult.consecutiveDown >= 2) reasons.push(`${intradayResult.consecutiveDown} red candles`); }
    if (confluence.isConfluence) reasons.push("Multi-TF confluence");
    if (confluence.oiConfluence) reasons.push("OI confluence");
    if (intradayResult.entryConfirmed) reasons.push("Entry confirmed");
    if (oiResult?.smartMoneyDir === "bullish" && side === "CALL") reasons.push("Smart money bullish");
    if (oiResult?.smartMoneyDir === "bearish" && side === "PUT") reasons.push("Smart money bearish");
    reasons.push(`Target: +₹${ep.toLocaleString("en-IN")}/lot`);
    return { ltp: entry, action: `BUY_${side}`, entry, target, stop_loss: stopLoss, risk_reward: rr, potential_profit_pct: targetPct, potential_loss_pct: slPct, expected_profit: ep, expected_loss: el, signal_strength: str, hold_time: holdTime, reasons, price_source: src, net_change: 0, pct_change: 0 };
  }

  const callSide = buildSide(ceLtp, isBull, "CALL", ceSource, pair.lotsize);
  const putSide = buildSide(peLtp, isBear, "PUT", peSource, pair.lotsize);

  // Note: Trade locking is handled by the frontend after user confirmation.
  // Server auto-lock is DISABLED to allow user to confirm/dismiss signals.

  return NextResponse.json({
    symbol, index_price: Math.round(indexPrice * 100) / 100, change_percent: liveChangePct,
    atm_strike: pair.atmStrike, expiry: pair.expiryLabel, days_to_expiry: daysToExpiry,
    lot_size: pair.lotsize, ce_symbol: pair.ce.symbol, pe_symbol: pair.pe.symbol,
    call: callSide, put: putSide, signal: displaySignal, overall_score: confluence.finalScore,
    confidence: confluence.confidence, scalping_mode: true, trade_locked: false,
    is_stable: isStable, is_confluence: confluence.isConfluence,
    intraday_momentum: intradayResult.momentum, entry_confirmed: intradayResult.entryConfirmed,
    consecutive_bullish: intradayResult.consecutiveUp, consecutive_bearish: intradayResult.consecutiveDown,
    indicators: {
      // V14: legacy daily/intraday calculators return 0 when their data call fails -> fall back to the
      // ML server's indicators computed on the same live closed 5-min candles.
      rsi: indicators?.rsi || mlPrediction?.indicators?.rsi_14 || 0,
      intraday_rsi: intradayResult.rsi || mlPrediction?.indicators?.rsi_14 || 0,
      macd: indicators.macd_signal_str || "neutral", ema_signal: indicators.ema_signal || "neutral",
      stochastic: indicators.stochastic_signal || "neutral", adx: indicators?.adx || mlPrediction?.indicators?.adx_14 || 0,
      bollinger_pctb: indicators.bollinger_pctb ? (indicators.bollinger_pctb * 100).toFixed(1) : "0",
      trend: indicators.recent_trend || "neutral", momentum: intradayResult.momentum,
      volume_confirmed: intradayResult.volumeConfirmed, candle_pattern: intradayResult.candlePattern,
    },
    // OI Analysis data
    oi_analysis: oiResult ? {
      pcr: oiResult.pcr, pcr_label: oiResult.pcrLabel,
      max_pain: oiResult.maxPain, support: oiResult.support, resistance: oiResult.resistance,
      support_oi: oiResult.supportOi, resistance_oi: oiResult.resistanceOi,
      total_ce_oi: oiResult.totalCeOi, total_pe_oi: oiResult.totalPeOi,
      smart_money: oiResult.smartMoneyDir, smart_money_strength: oiResult.smartMoneyStrength,
      india_vix: vixValue || null, vix_signal: vixLabel,
      oi_score: oiResult.oiScore, data_source: oiResult.data_source || "available",
      top_ce_oi: oiResult.topCeOi.slice(0, 5),
      top_pe_oi: oiResult.topPeOi.slice(0, 5),
    } : null,
    // Dual-timeframe validation (1-min + 5-min confluence)
    dual_timeframe: {
      one_min_score: oneMinResult.score,
      one_min_momentum: oneMinResult.momentum,
      one_min_consecutive_up: oneMinResult.consecutiveUp,
      one_min_consecutive_down: oneMinResult.consecutiveDown,
      is_valid: dualTfValidation.isValid,
      is_confluence: dualTfValidation.confluence,
      confidence_adjustment: dualTfBonus,
      validation_reasons: dualTfReasons,
    },
    reasons: confluence.reasons.concat(dualTfReasons), timestamp: Math.floor(Date.now() / 1000),
    data_source: "angel_one", price_source: ltpData ? "live_ltp" : "daily_close",
    // ML Engine data (V6 Zero-Trap Integration)
    // V14: the setup that drives the top signal
    signal_source: "ATC",
    paper_only: !atcValidated,
    atc: atcSetup ? { status: atcSetup.status, side: atcSetup.side, slot: atcSetup.slot, strength: atcSetup.strength,
      validation: atcValidation, position: atcInfo, conditions: atcSetup.conditions } : null,
    ml_engine: mlPrediction ? {
      signal: mlPrediction.signal,
      confidence: mlPrediction.confidence,
      probabilities: mlPrediction.probabilities,
      market_regime: mlPrediction.market_regime?.regime || "UNKNOWN",
      signal_quality: mlPrediction.signal_quality,
      cv_precision_ce: mlPrediction.cv_precision_ce,
      cv_precision_pe: mlPrediction.cv_precision_pe,
      data_timestamp: mlPrediction.timestamp,
      stabilizer: mlPrediction.stabilizer || null,
      trap_score: mlPrediction.trap_score ?? 0,
      price_source: mlPrediction.price_source || "unknown",
      dynamic_targets: mlPrediction.dynamic_targets || null,
      validated: mlPrediction.validated ?? null,
      reason: mlPrediction.reason || null,
      watch: mlPrediction.watch || null,
      run_atr: mlPrediction.run_atr ?? null,
      candle_closed_at: mlPrediction.candle_closed_at || null,
      model_report: mlPrediction.model_report || null,
    } : null,
  });
}

async function handlePriceOnly(symbol: string) {
  let indexPrice = 0, changePercent = 0, high = 0, low = 0;
  let ceLtp = 0, peLtp = 0;

  // V13-A: real-time ticks from the ML server's WebSocket stream (NIFTY only) — used only if LIVE
  if (symbol === "NIFTY") {
    try {
      const r = await fetch(`${ML_SERVER}/stream/live`, { signal: AbortSignal.timeout(2_000) });
      if (r.ok) {
        const s: any = await r.json();
        const ix = s?.index;
        if (ix?.live && ix.ltp > 0) {
          const atm = Math.round(ix.ltp / 50) * 50;
          const ce = (s.options || []).find((o: any) => o.strike === atm && o.type === "CE" && o.live);
          const pe = (s.options || []).find((o: any) => o.strike === atm && o.type === "PE" && o.live);
          if (ce && pe) {
            return NextResponse.json({
              symbol, index_price: ix.ltp, change_percent: ix.chg_pct ?? 0, high: ix.high, low: ix.low,
              ce_ltp: ce.ltp, pe_ltp: pe.ltp, ce_source: "tick_stream", pe_source: "tick_stream",
              atm_strike: atm, lot_size: 65, tick_age_sec: ix.age_sec, timestamp: Date.now(),
            });
          }
        }
      }
    } catch { /* stream unavailable -> REST below */ }
  }

  // Step 1: Get index LTP
  try {
    const { data: ltpData } = await getIndexLTP(symbol);
    if (ltpData) {
      indexPrice = ltpData.ltp;
      changePercent = ltpData.changePercent;
      high = ltpData.high;
      low = ltpData.low;
    }
  } catch (e) {
    console.error("[PriceOnly] LTP fetch error:", e);
  }

  // If no LTP, try to get from last daily data as fallback
  if (indexPrice <= 0) {
    try {
      const { data: dailyData } = await getData(symbol);
      if (dailyData && dailyData.length > 0) {
        indexPrice = dailyData[dailyData.length - 1].close;
      }
    } catch { /* ignore */ }
  }

  if (indexPrice <= 0) {
    return NextResponse.json({ error: "Price data unavailable", symbol, ce_ltp: 0, pe_ltp: 0, index_price: 0, timestamp: Date.now() }, { status: 503 });
  }

  // Step 2: Find ATM options
  let atmStrike = 0;
  let ceSymbol = "", ceToken = "";
  let peSymbol = "", peToken = "";
  let lotsize = 75;

  try {
    await ensureFreshScripMaster();
    const pair = findATMOptions(symbol as "NIFTY" | "BANKNIFTY", indexPrice);
    if (pair) {
      atmStrike = pair.atmStrike;
      lotsize = pair.lotsize;
      if (pair.ce) { ceToken = pair.ce.token; ceSymbol = pair.ce.symbol; }
      if (pair.pe) { peToken = pair.pe.token; peSymbol = pair.pe.symbol; }
    }
  } catch (e) {
    console.error("[PriceOnly] ATM lookup error:", e);
  }

  // Step 3: Get option prices (non-blocking, skip if tokens unavailable)
  try {
    if (ceToken) {
      const ceR = await getOptionPrice(ceToken, "NFO", ceSymbol);
      ceLtp = ceR.ltp || 0;
    }
  } catch (e) {
    console.error("[PriceOnly] CE price error:", e);
  }

  try {
    if (peToken) {
      const peR = await getOptionPrice(peToken, "NFO", peSymbol);
      peLtp = peR.ltp || 0;
    }
  } catch (e) {
    console.error("[PriceOnly] PE price error:", e);
  }

  // Step 4: BS fallback if option prices are 0
  if ((ceLtp <= 0 || peLtp <= 0) && atmStrike > 0) {
    try {
      const ist = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata" }));
      const months: Record<string, number> = { JAN: 0, FEB: 1, MAR: 2, APR: 3, MAY: 4, JUN: 5, JUL: 6, AUG: 7, SEP: 8, OCT: 9, NOV: 10, DEC: 11 };
      // Use 1 day DTE for BS estimate
      if (ceLtp <= 0) ceLtp = calcBSFallback(indexPrice, atmStrike, "CE", 1);
      if (peLtp <= 0) peLtp = calcBSFallback(indexPrice, atmStrike, "PE", 1);
    } catch { /* ignore */ }
  }

  return NextResponse.json({
    symbol, index_price: Math.round(indexPrice * 100) / 100,
    change_percent: Math.round(changePercent * 100) / 100,
    high: Math.round(high * 100) / 100, low: Math.round(low * 100) / 100,
    ce_ltp: Math.round(ceLtp * 100) / 100, pe_ltp: Math.round(peLtp * 100) / 100,
    ce_source: ceLtp > 0 ? "live" : "estimated", pe_source: peLtp > 0 ? "live" : "estimated",
    atm_strike: atmStrike, lot_size: lotsize,
    timestamp: Date.now(),
  });
}

async function handleOIAnalysis(symbol: string) {
  try {
    // Get current price first
    const { data: ltpData } = await getIndexLTP(symbol);
    const indexPrice = ltpData?.ltp || 0;
    if (indexPrice <= 0) return NextResponse.json({ error: "Live NIFTY price unavailable" }, { status: 503 });

    const [oiResult, vixValue] = await Promise.all([
      analyzeOI(symbol, indexPrice),
      fetchIndiaVIX(),
    ]);

    if (!oiResult) return NextResponse.json({ error: "OI data unavailable" }, { status: 503 });

    return NextResponse.json({
      symbol, index_price: indexPrice,
      ...oiResult,
      india_vix: vixValue,
      vix_signal: vixValue ? interpretVIX(vixValue) : null,
      timestamp: Date.now(),
    });
  } catch (err: unknown) {
    return NextResponse.json({ error: err instanceof Error ? err.message : "Error" }, { status: 500 });
  }
}

async function handleOptionChain(symbol: string) {
  try {
    const { strikes, error } = await fetchOptionChain(symbol);
    if (error || strikes.length === 0) {
      return NextResponse.json({ error: error || "No data", symbol }, { status: 503 });
    }

    // Return top 30 strikes near ATM
    const mid = Math.floor(strikes.length / 2);
    const nearby = strikes.slice(Math.max(0, mid - 15), mid + 15);

    return NextResponse.json({
      symbol,
      total_strikes: strikes.length,
      strikes: nearby,
      timestamp: Date.now(),
    });
  } catch (err: unknown) {
    return NextResponse.json({ error: err instanceof Error ? err.message : "Error" }, { status: 500 });
  }
}

async function handleVIX() {
  const vix = await fetchIndiaVIX();
  if (!vix) return NextResponse.json({ error: "VIX unavailable" }, { status: 503 });
  return NextResponse.json({ india_vix: vix, signal: interpretVIX(vix), timestamp: Date.now() });
}
