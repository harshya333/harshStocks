/**
 * Scalping dashboard API bridge — Next.js → FastAPI /scalp/* (separate from the ATC signal routes).
 *   GET  /api/scalp/signal              → /scalp/signal  (minimal page: one decision + positions)
 *   GET  /api/scalp/overview            → /scalp/overview
 *   GET  /api/scalp/trades?limit=&source=
 *   GET  /api/scalp/analytics
 *   GET  /api/scalp/postmortem          → /scalp/postmortem  (Part R, descriptive only)
 *   GET  /api/scalp/orderflow-live      → /scalp/orderflow-live  (Part U engine state)
 *   GET  /api/scalp/candle-size         → /scalp/candle-size  (Part AS size band; direction not forecast)
 *   POST /api/scalp/paper/open          → /scalp/paper/open   (MANUAL paper trade, live ask fill)
 *   POST /api/scalp/paper/close         → /scalp/paper/close  (live bid fill)
 */
import { NextRequest, NextResponse } from "next/server";

const ML_SERVER = process.env.ML_SERVER_URL || "http://127.0.0.1:3001";
const ALLOWED_GET = new Set(["signal", "overview", "trades", "analytics", "postmortem", "orderflow-live", "candle-size"]);
const ALLOWED_POST = new Set(["paper/open", "paper/close"]);

async function forward(url: string, init: RequestInit) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 10000);
  try {
    const r = await fetch(url, { ...init, signal: ctrl.signal, cache: "no-store" });
    const body = await r.json().catch(() => ({ error: `ML server returned HTTP ${r.status}` }));
    return NextResponse.json(body, { status: r.status, headers: { "Cache-Control": "no-store" } });
  } catch (e: any) {
    return NextResponse.json(
      { error: "ML server unreachable", detail: String(e?.message || e), offline: true },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  } finally {
    clearTimeout(timer);
  }
}

export async function GET(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const p = path.join("/");
  if (!ALLOWED_GET.has(p)) return NextResponse.json({ error: "unknown endpoint" }, { status: 404 });
  const qs = request.nextUrl.searchParams.toString();
  return forward(`${ML_SERVER}/scalp/${p}${qs ? `?${qs}` : ""}`, { method: "GET" });
}

export async function POST(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const p = path.join("/");
  if (!ALLOWED_POST.has(p)) return NextResponse.json({ error: "unknown endpoint" }, { status: 404 });
  const body = await request.text();
  return forward(`${ML_SERVER}/scalp/${p}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });
}
