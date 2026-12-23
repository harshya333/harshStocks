/**
 * ML Signal API Route — Next.js → FastAPI Bridge (V11)
 * =====================================================
 * V11: Passes CE/PE LTP to ML server for accurate option pricing
 * V11: Adds server_time for accurate freshness detection
 * V11: Better error handling with retry
 *
 * Endpoints:
 *   GET /api/ml-signal            → /predict  (main signal)
 *   GET /api/ml-signal?ep=health  → /health
 *   GET /api/ml-signal?ep=metrics → /metrics
 *   GET /api/ml-signal?ep=summary → /paper-trade/summary
 *   GET /api/ml-signal?ep=features→ /features/importance
 */

import { NextRequest, NextResponse } from "next/server";

const ML_SERVER = process.env.ML_SERVER_URL || "http://127.0.0.1:3001";
const TIMEOUT_MS = 30000;   // V13: /decision gathers context + news + option chain // V10: Increased from 8s — predict endpoint builds 120 features, needs time

// ─── ML Signal Types ──────────────────────────────────────────────────────────

export interface MLSignalResult {
  signal: "BUY_CE" | "BUY_PE" | "NO_TRADE";
  confidence: number;          // 0–100
  signal_quality: "HIGH" | "MEDIUM" | "GOOD" | "LOW" | "AVOID";
  advice: string;
  probabilities: { NO_TRADE: number; BUY_CE: number; BUY_PE: number };
  dynamic_targets: { target_pct: number; sl_pct: number; hold_time: string; vol_ratio: number };
  entry_premium: number;
  target_price: number;
  sl_price: number;
  ce_premium: number;
  pe_premium: number;
  spot_price: number;
  atm_strike: number;
  paper_mode: boolean;
  model_version: string;
  cv_precision_ce: number;
  cv_precision_pe: number;
  signal_confirmation: {
    rsi_confirms: boolean | null;
    macd_confirms: boolean | null;
    candles_confirm: boolean | null;
    total: number;
    rsi_val?: number;
    adx_val?: number;
  };
  market_regime?: {
    regime: string;
    description: string;
    target_multiplier: number;
    sl_multiplier: number;
    recommended_style: string;
    metrics?: { rsi_14: number; atr_pct: number; is_squeeze: boolean };
  };
  session_phase: number;
  timestamp: string;
  server_time?: string;
  predict_latency_ms?: number;
  detection_mode?: string;
  available: true;
}

interface MLUnavailable {
  available: false;
  reason: string;
}

type MLResponse = MLSignalResult | MLUnavailable;

async function callML(path: string): Promise<Response | null> {
  try {
    const res = await fetch(`${ML_SERVER}${path}`, {
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: { "Accept": "application/json" },
    });
    return res;
  } catch {
    return null;
  }
}

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const ep = searchParams.get("ep") || "predict";
  const ignoreTime = searchParams.get("ignore_time") === "1";
  const ceLtp = searchParams.get("ce_ltp");
  const peLtp = searchParams.get("pe_ltp");

  let mlPath = "/predict";
  if (ep === "health") mlPath = "/health";
  if (ep === "metrics") mlPath = "/metrics";
  if (ep === "summary") mlPath = "/paper-trade/summary";
  if (ep === "features") mlPath = "/features/importance";
  if (ep === "candles") mlPath = "/candles/count";
  if (ep === "data-status") mlPath = "/data/status";
  // V13 decision support
  if (ep === "decision") mlPath = "/decision";
  if (ep === "context") mlPath = "/context";
  if (ep === "news") mlPath = "/news";
  if (ep === "risk") mlPath = "/risk";
  if (ep === "report") mlPath = "/model/report";
  // V14 option-buying setups (judged on option premium P&L)
  if (ep === "setups") mlPath = "/setups";
  if (ep === "setups-paper") mlPath = "/setups/paper";
  if (ep === "options-research") mlPath = "/options/research";

  // V11: Build predict URL with all params
  if (ep === "predict") {
    const params = new URLSearchParams();
    if (ignoreTime) params.set("ignore_time", "true");
    if (ceLtp) params.set("ce_ltp", ceLtp);
    if (peLtp) params.set("pe_ltp", peLtp);
    const qs = params.toString();
    mlPath = qs ? `/predict?${qs}` : "/predict";
  }

  const res = await callML(mlPath);

  // ML server not running
  if (!res) {
    return NextResponse.json<MLUnavailable>(
      { available: false, reason: "ML server offline (start: python -m ml_pipeline.api_server)" },
      { status: 503 }
    );
  }

  if (!res.ok) {
    const text = await res.text().catch(() => "unknown error");
    return NextResponse.json<MLUnavailable>(
      { available: false, reason: `ML error ${res.status}: ${text}` },
      { status: res.status }
    );
  }

  const data = await res.json();

  // For predict endpoint, mark as available and add proxy timestamp
  if (ep === "predict") {
    return NextResponse.json<MLResponse>({
      ...data,
      available: true,
      // V11: Add proxy server time so frontend always has fresh timestamp
      _proxy_time: new Date().toISOString(),
    });
  }

  return NextResponse.json(data);
}


// V13: exit intelligence for an open position -> ML /position/advice
export async function POST(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  if (searchParams.get("ep") !== "advice") {
    return NextResponse.json({ error: "unknown endpoint" }, { status: 404 });
  }
  try {
    const body = await request.text();
    const res = await fetch(`${ML_SERVER}/position/advice`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body,
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return NextResponse.json(await res.json(), { status: res.status });
  } catch {
    return NextResponse.json({ available: false, reason: "ML server offline" }, { status: 503 });
  }
}
