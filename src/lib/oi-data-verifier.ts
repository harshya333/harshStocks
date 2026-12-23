/**
 * OI Data Verifier
 * Checks if Open Interest data is REAL (from NSE) or FAKE (estimated/synthetic)
 * 
 * REAL DATA markers:
 * - data_source: "real" / "nse"
 * - Has complete option chain with all/most strikes
 * - OI values follow realistic patterns (round numbers in multiples of 50/100)
 * - Bid/Ask prices present and consistent
 * - Implied Volatility is non-zero and realistic (0.5-200%)
 * - oiChg (change) is present and realistic
 * 
 * FAKE DATA markers:
 * - data_source: "estimated" / "synthetic"
 * - Incomplete strike data
 * - OI values too perfectly round or mathematically derived
 * - Missing bid/ask or IV
 * - oiChg doesn't exist or unrealistic
 */

export interface OIVerificationReport {
  isReal: boolean;
  confidence: number; // 0-100%
  dataSource: string;
  findings: {
    category: string;
    status: "✓" | "✗" | "⚠";
    detail: string;
    weight: number; // Importance in determining real vs fake
  }[];
  summary: {
    correctnessScore: number; // 0-100
    realDataIndicators: number;
    fakeDataIndicators: number;
    recommendedAction: string;
  };
}

export function verifyOIData(analysisData: any): OIVerificationReport {
  const findings: OIVerificationReport["findings"] = [];
  let realScore = 0, fakeScore = 0;
  const maxScore = 100;

  // ─────────────────────────────────────────────────────────────────────────
  // 1. DATA SOURCE CHECK (Critical)
  // ─────────────────────────────────────────────────────────────────────────

  const dataSource = analysisData?.data_source?.toLowerCase() || "unknown";
  
  if (dataSource === "estimated" || dataSource === "synthetic") {
    findings.push({
      category: "Data Source",
      status: "✗",
      detail: `Data source is "${dataSource}" → FAKE/ESTIMATED data`,
      weight: 35,
    });
    fakeScore += 35;
  } else if (dataSource === "real" || dataSource === "nse" || dataSource === "live") {
    findings.push({
      category: "Data Source",
      status: "✓",
      detail: `Data source is "${dataSource}" → REAL NSE data`,
      weight: 35,
    });
    realScore += 35;
  } else {
    findings.push({
      category: "Data Source",
      status: "⚠",
      detail: `Data source is unknown: "${dataSource}"`,
      weight: 20,
    });
  }

  // ─────────────────────────────────────────────────────────────────────────
  // 2. OPTION CHAIN COMPLETENESS
  // ─────────────────────────────────────────────────────────────────────────

  const topCeOi = analysisData?.topCeOi || [];
  const topPeOi = analysisData?.topPeOi || [];
  const strikeCount = (topCeOi.length || 0) + (topPeOi.length || 0);

  // Real NSE data usually has 10-30+ strikes
  // Fake data often has only 4-8 strikes
  if (strikeCount >= 20) {
    findings.push({
      category: "Strike Data",
      status: "✓",
      detail: `${strikeCount} strike prices available (typically REAL)`,
      weight: 15,
    });
    realScore += 15;
  } else if (strikeCount >= 8) {
    findings.push({
      category: "Strike Data",
      status: "⚠",
      detail: `Only ${strikeCount} strikes (could be estimated)`,
      weight: 10,
    });
  } else {
    findings.push({
      category: "Strike Data",
      status: "✗",
      detail: `Very limited strikes: ${strikeCount} (likely FAKE)`,
      weight: 12,
    });
    fakeScore += 12;
  }

  // ─────────────────────────────────────────────────────────────────────────
  // 3. OI VALUE PATTERNS (Mathematical vs Real)
  // ─────────────────────────────────────────────────────────────────────────

  const sampleOIs: number[] = [];
  [...topCeOi, ...topPeOi].forEach((item: any) => {
    if (item?.oi && typeof item.oi === "number") sampleOIs.push(item.oi);
  });

  if (sampleOIs.length > 0) {
    // Real OI values are typically in multiples of 50/100 (lot size based)
    // They also vary significantly (not perfectly derived)
    const hasVariation = new Set(sampleOIs).size >= Math.min(3, sampleOIs.length);
    const isReallyRound = sampleOIs.every((oi) => oi % 100 === 0 || oi % 50 === 0);

    if (hasVariation && isReallyRound) {
      findings.push({
        category: "OI Pattern",
        status: "✓",
        detail: `OI values realistic: ${sampleOIs.slice(0, 3).join(", ")} (real trading data)`,
        weight: 10,
      });
      realScore += 10;
    } else if (!hasVariation) {
      findings.push({
        category: "OI Pattern",
        status: "✗",
        detail: `OI values suspiciously uniform: ${new Set(sampleOIs).size} unique values (FAKE)`,
        weight: 8,
      });
      fakeScore += 8;
    } else {
      findings.push({
        category: "OI Pattern",
        status: "⚠",
        detail: `OI values mostly consistent but realistic magnitude`,
        weight: 4,
      });
    }
  }

  // ─────────────────────────────────────────────────────────────────────────
  // 4. OI CHANGE (OIChg) - Critical for Live Data
  // ─────────────────────────────────────────────────────────────────────────

  const hasOiChanges = [...topCeOi, ...topPeOi].some((item: any) => item?.oiChg !== undefined && item?.oiChg !== 0);
  const oiChangeValues = [...topCeOi, ...topPeOi]
    .filter((item: any) => item?.oiChg !== undefined)
    .map((item: any) => item.oiChg);

  if (oiChangeValues.length > 0) {
    const hasNegativeOiChg = oiChangeValues.some((v) => v < 0);
    const hasPositiveOiChg = oiChangeValues.some((v) => v > 0);

    if (hasNegativeOiChg && hasPositiveOiChg) {
      findings.push({
        category: "OI Change",
        status: "✓",
        detail: `Dynamic oiChg (+ and -): ${oiChangeValues.slice(0, 3).join(", ")} (REAL)`,
        weight: 12,
      });
      realScore += 12;
    } else if (hasNegativeOiChg || hasPositiveOiChg) {
      findings.push({
        category: "OI Change",
        status: "⚠",
        detail: `OI changes present but one-directional (${hasPositiveOiChg ? "only +ve" : "only -ve"})`,
        weight: 5,
      });
    }
  } else {
    findings.push({
      category: "OI Change",
      status: "✗",
      detail: `No oiChg data - all zeros or missing (typically FAKE)`,
      weight: 10,
    });
    fakeScore += 10;
  }

  // ─────────────────────────────────────────────────────────────────────────
  // 5. BID/ASK PRICES (Market Data)
  // ─────────────────────────────────────────────────────────────────────────

  const hasCompleteQuotes = [...topCeOi, ...topPeOi].some((item: any) => {
    const ltp = item?.ltp || 0;
    const bid = item?.bid || 0;
    const ask = item?.ask || 0;
    return ltp > 0 && bid > 0 && ask > 0;
  });

  const bidAskCount = [...topCeOi, ...topPeOi].filter((item: any) => {
    return item?.bid !== undefined && item?.ask !== undefined;
  }).length;

  if (hasCompleteQuotes && bidAskCount >= 3) {
    findings.push({
      category: "Market Quotes",
      status: "✓",
      detail: `Bid/Ask prices present (${bidAskCount} quotes) - REAL market data`,
      weight: 10,
    });
    realScore += 10;
  } else if (bidAskCount > 0) {
    findings.push({
      category: "Market Quotes",
      status: "⚠",
      detail: `Partial bid/ask data (${bidAskCount} quotes)`,
      weight: 3,
    });
  } else {
    findings.push({
      category: "Market Quotes",
      status: "✗",
      detail: `No bid/ask prices (FAKE data doesn't have real quotes)`,
      weight: 8,
    });
    fakeScore += 8;
  }

  // ─────────────────────────────────────────────────────────────────────────
  // 6. TOTAL OI VALUES (Sanity Check)
  // ─────────────────────────────────────────────────────────────────────────

  const totalCeOi = analysisData?.totalCeOi || 0;
  const totalPeOi = analysisData?.totalPeOi || 0;

  // Real NIFTY/BANKNIFTY usually has 3-6M+ total OI per side
  // Estimated data often has smaller values (600K+)
  if ((totalCeOi > 1000000 || totalPeOi > 1000000) && totalCeOi > 0 && totalPeOi > 0) {
    findings.push({
      category: "Total OI Magnitude",
      status: "✓",
      detail: `CE OI: ${(totalCeOi / 1_000_000).toFixed(1)}M, PE OI: ${(totalPeOi / 1_000_000).toFixed(1)}M (realistic for indices)`,
      weight: 8,
    });
    realScore += 8;
  } else if (totalCeOi > 0 && totalPeOi > 0) {
    findings.push({
      category: "Total OI Magnitude",
      status: "⚠",
      detail: `Lower OI totals: CE ${(totalCeOi / 1000).toFixed(0)}K, PE ${(totalPeOi / 1000).toFixed(0)}K (possible for stocks)`,
      weight: 4,
    });
  } else {
    findings.push({
      category: "Total OI Magnitude",
      status: "✗",
      detail: `Zero or missing total OI values`,
      weight: 3,
    });
  }

  // ─────────────────────────────────────────────────────────────────────────
  // 7. PCR (Put-Call Ratio) Sanity
  // ─────────────────────────────────────────────────────────────────────────

  const pcr = analysisData?.pcr || 0;
  if (pcr > 0.3 && pcr < 3.0) {
    findings.push({
      category: "PCR Sanity",
      status: "✓",
      detail: `PCR: ${pcr.toFixed(2)} (realistic range 0.3-3.0)`,
      weight: 5,
    });
    realScore += 5;
  } else if (pcr > 0 && (pcr < 0.1 || pcr > 5)) {
    findings.push({
      category: "PCR Sanity",
      status: "✗",
      detail: `PCR: ${pcr.toFixed(2)} (unrealistic - outside real trading range)`,
      weight: 4,
    });
    fakeScore += 4;
  }

  // ─────────────────────────────────────────────────────────────────────────
  // 8. IMPLIED VOLATILITY (Options Greeks)
  // ─────────────────────────────────────────────────────────────────────────

  const ivSamples = [...topCeOi, ...topPeOi]
    .filter((item: any) => item?.iv !== undefined && item?.iv > 0)
    .map((item: any) => item.iv);

  if (ivSamples.length >= 2) {
    const hasRealisticIV = ivSamples.every((iv) => iv > 0.1 && iv < 300);
    if (hasRealisticIV) {
      findings.push({
        category: "Implied Volatility",
        status: "✓",
        detail: `IV values in realistic range: ${ivSamples.slice(0, 3).map((v) => v.toFixed(1)).join(", ")}`,
        weight: 6,
      });
      realScore += 6;
    } else {
      findings.push({
        category: "Implied Volatility",
        status: "✗",
        detail: `IV out of realistic range (usually 5-200% for indices)`,
        weight: 5,
      });
      fakeScore += 5;
    }
  }

  // ─────────────────────────────────────────────────────────────────────────
  // CALCULATE CONFIDENCE SCORE
  // ─────────────────────────────────────────────────────────────────────────

  const totalWeight = realScore + fakeScore;
  const isReal = realScore > fakeScore;
  const confidence = totalWeight > 0 ? Math.round((Math.max(realScore, fakeScore) / totalWeight) * 100) : 50;

  // ─────────────────────────────────────────────────────────────────────────
  // RECOMMENDATIONS
  // ─────────────────────────────────────────────────────────────────────────

  let recommendedAction = "";
  if (confidence >= 90) {
    recommendedAction = isReal
      ? "✓ SAFE TO USE - Data is REAL from NSE. Use for live trading signals."
      : "✗ DO NOT USE - Data is FAKE/SYNTHETIC. Only use for backtesting or simulation.";
  } else if (confidence >= 70) {
    recommendedAction = isReal
      ? "✓ LIKELY REAL - High confidence. Verify with NSE website for critical trades."
      : "⚠ LIKELY FAKE - Cross-verify with NSE before trading.";
  } else {
    recommendedAction = "⚠ UNCLEAR - Insufficient data to determine. Check data source in console logs.";
  }

  return {
    isReal,
    confidence,
    dataSource,
    findings,
    summary: {
      correctnessScore: confidence,
      realDataIndicators: realScore,
      fakeDataIndicators: fakeScore,
      recommendedAction,
    },
  };
}

// ─────────────────────────────────────────────────────────────────────────
// DISPLAY VERIFICATION REPORT
// ─────────────────────────────────────────────────────────────────────────

export function displayVerificationReport(report: OIVerificationReport): string {
  const lines: string[] = [];

  lines.push("\n╔════════════════════════════════════════════════════════════════╗");
  lines.push("║           OI DATA VERIFICATION REPORT                           ║");
  lines.push("╚════════════════════════════════════════════════════════════════╝\n");

  lines.push(`📊 Data Source: ${report.dataSource}`);
  lines.push(
    `🎯 Overall Result: ${report.isReal ? "✓ REAL DATA FROM NSE" : "✗ FAKE/ESTIMATED DATA"}  (Confidence: ${report.confidence}%)\n`
  );

  lines.push("📋 DETAILED FINDINGS:");
  lines.push("─".repeat(64));

  for (const finding of report.findings) {
    const icon = finding.status === "✓" ? "✓" : finding.status === "✗" ? "✗" : "⚠";
    lines.push(`${icon} [${finding.category}] ${finding.detail}`);
  }

  lines.push("\n📈 SCORING BREAKDOWN:");
  lines.push(`   Real Data Indicators: ${report.summary.realDataIndicators} points`);
  lines.push(`   Fake Data Indicators: ${report.summary.fakeDataIndicators} points`);
  lines.push(`   Confidence Score: ${report.summary.correctnessScore}%\n`);

  lines.push(`✅ RECOMMENDATION:\n   ${report.summary.recommendedAction}\n`);

  lines.push("─".repeat(64));
  lines.push("TIP: Check browser console (F12) for NSE fetch logs to verify real-time data\n");

  return lines.join("\n");
}
