import { NextResponse } from "next/server";
import { analyzeOI } from "@/lib/option-chain";
import { getIndexLTP } from "@/lib/angelone";
import { verifyOIData } from "@/lib/oi-data-verifier";

export async function GET(request: Request, { params }: { params: Promise<{ symbol: string }> }) {
  try {
    const resolved = await params;
    const symbol = resolved.symbol?.toUpperCase() || "NIFTY";

    console.log(`[OI-Verify] Fetching and verifying data for symbol: ${symbol}`);

    // Fetch OI analysis
    // V12: analyse around the LIVE price (price 0 produced support -50 / max pain 0)
    const { data: ltp, error: ltpErr } = await getIndexLTP(symbol);
    if (!ltp) {
      return NextResponse.json({ success: false, error: `Live ${symbol} price unavailable: ${ltpErr}` }, { status: 503 });
    }
    const oiAnalysis = await analyzeOI(symbol, ltp.ltp, ltp.high, ltp.low, ltp.changePercent, "neutral", 0, 0);

    // Verify the data
    const verification = verifyOIData(oiAnalysis);

    console.log(`[OI-Verify] Result: ${verification.isReal ? "REAL" : "FAKE"} (confidence: ${verification.confidence}%)`);
    console.log(`[OI-Verify] Data Source: ${verification.dataSource}`);

    return NextResponse.json(
      {
        success: true,
        symbol,
        timestamp: new Date().toISOString(),
        oiData: oiAnalysis,
        verification: {
          isReal: verification.isReal,
          confidence: verification.confidence,
          dataSource: verification.dataSource,
          findings: verification.findings.map((f) => ({
            category: f.category,
            status: f.status,
            detail: f.detail,
          })),
          summary: verification.summary,
        },
      },
      { status: 200 }
    );
  } catch (error) {
    const msg = error instanceof Error ? error.message : String(error);
    console.error("[OI-Verify] Error:", msg);

    return NextResponse.json(
      {
        success: false,
        error: msg,
      },
      { status: 500 }
    );
  }
}
