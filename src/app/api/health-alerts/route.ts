/** Live-health alerts bridge: GET /api/health-alerts -> FastAPI /health/alerts (read-only). */
import { NextResponse } from "next/server";

const ML_SERVER = process.env.ML_SERVER_URL || "http://127.0.0.1:3001";

export async function GET() {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 8000);
  try {
    const r = await fetch(`${ML_SERVER}/health/alerts`, { cache: "no-store", signal: ctrl.signal });
    const body = await r.json();
    return NextResponse.json(body, { status: r.status, headers: { "Cache-Control": "no-store" } });
  } catch (e: any) {
    return NextResponse.json(
      { offline: true, active: [{ key: "ML_SERVER_DOWN", level: "critical", message: "ML server is not answering." }] },
      { status: 200, headers: { "Cache-Control": "no-store" } },
    );
  } finally {
    clearTimeout(timer);
  }
}
