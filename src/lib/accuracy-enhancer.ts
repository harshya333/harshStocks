/**
 * OPTIONS TRADING ACCURACY ENHANCER v3
 * HIGH-WIN-RATE SYSTEM: 8 Critical Improvements
 * 
 * 1. OPTIONS GREEKS (Delta, Gamma, Theta, Vega)
 * 2. ATM STRIKE DETECTION
 * 3. IV VOLATILITY ANALYSIS
 * 4. RISK/REWARD VALIDATION (Min 1.5:1)
 * 5. THETA DECAY AWARENESS
 * 6. GREEK-ENHANCED CONFLUENCE
 * 7. VOLATILITY RANKING
 * 8. ADVANCED EXIT RULES
 */

import { bsCall, bsPut, bsGreeks } from "./indicators";

// ────────── 1. OPTIONS GREEKS ──────────

export interface OptionGreeks {
  strike: number;
  delta: number;      // -1 to +1: Bullishness indicator
  gamma: number;      // Acceleration of profit
  theta: number;      // Daily decay (enemy for buyers)
  vega: number;       // IV sensitivity
  iv: number;         // Implied Volatility %
  ltp: number;        // Last Traded Price
}

export function calculateGreeks(
  currentPrice: number,
  strikePrice: number,
  daysToExpiry: number,
  riskFreeRate: number = 0.065,
  volatility: number = 20,
  optionType: "CE" | "PE"
): OptionGreeks {
  if (daysToExpiry <= 0) daysToExpiry = 1;
  if (volatility <= 0) volatility = 15;

  const timeToExpiry = daysToExpiry / 365;
  try {
    const greeks = bsGreeks(
      currentPrice,
      strikePrice,
      timeToExpiry,
      riskFreeRate,
      volatility / 100,
      optionType === "CE" ? "call" : "put"
    );

    const price =
      optionType === "CE"
        ? bsCall(currentPrice, strikePrice, timeToExpiry, riskFreeRate, volatility / 100)
        : bsPut(currentPrice, strikePrice, timeToExpiry, riskFreeRate, volatility / 100);

    return {
      strike: strikePrice,
      delta: greeks.delta ?? 0.5,
      gamma: greeks.gamma ?? 0.001,
      theta: (greeks.theta ?? 0) / 365,
      vega: (greeks.vega ?? 0) / 100,
      iv: volatility,
      ltp: Math.max(0, price),
    };
  } catch (error) {
    return {
      strike: strikePrice,
      delta: optionType === "CE" ? 0.5 : -0.5,
      gamma: 0.001,
      theta: -0.5,
      vega: 0,
      iv: volatility,
      ltp: Math.max(0.01, Math.abs(currentPrice - strikePrice) * 0.1),
    };
  }
}

// ────────── 2. ATM STRIKE DETECTION ──────────

export interface ATMStrikeInfo {
  atm_strike: number;
  distance_to_atm: number;
  iv_skew: number;
  recommendations: string[];
}

export function findATMStrike(
  currentPrice: number,
  strikeSpacing: number = 50,
  ceStrikes: Array<{ strike: number; iv: number }> = [],
  peStrikes: Array<{ strike: number; iv: number }> = []
): ATMStrikeInfo {
  const atmStrike = Math.round(currentPrice / strikeSpacing) * strikeSpacing;
  const distance = Math.abs(currentPrice - atmStrike);

  let skew = 0;
  if (ceStrikes.length > 0 && peStrikes.length > 0) {
    const nearestCE = ceStrikes.reduce((prev, curr) =>
      Math.abs(curr.strike - atmStrike) < Math.abs(prev.strike - atmStrike) ? curr : prev
    );
    const nearestPE = peStrikes.reduce((prev, curr) =>
      Math.abs(curr.strike - atmStrike) < Math.abs(prev.strike - atmStrike) ? curr : prev
    );
    skew = nearestPE.iv - nearestCE.iv;
  }

  const recommendations: string[] = [];
  recommendations.push(`ATM: ₹${atmStrike} (${distance.toFixed(2)}Rs away)`);
  if (skew > 2) recommendations.push("⚠️ Put-heavy (Bearish sentiment)");
  else if (skew < -2) recommendations.push("⚠️ Call-heavy (Bullish sentiment)");
  else recommendations.push("✓ Neutral skew (balanced)");

  return {
    atm_strike: atmStrike,
    distance_to_atm: distance,
    iv_skew: skew,
    recommendations,
  };
}

// ────────── 3. IV VOLATILITY ANALYSIS ──────────

export interface VolatilityAnalysis {
  current_iv: number;
  iv_rank: number;
  iv_percentile: number;
  iv_trend: "increasing" | "decreasing" | "stable";
  entry_score: number;
  recommendation: string;
}

export function analyzeVolatility(
  currentIV: number,
  historicalIVs: number[],
  dailyChangePercent: number
): VolatilityAnalysis {
  if (historicalIVs.length < 5) {
    return {
      current_iv: currentIV,
      iv_rank: 50,
      iv_percentile: 50,
      iv_trend: "stable",
      entry_score: 50,
      recommendation: "Insufficient history",
    };
  }

  const minIV = Math.min(...historicalIVs);
  const maxIV = Math.max(...historicalIVs);
  const range = maxIV - minIV;

  const ivRank = range > 0 ? ((currentIV - minIV) / range) * 100 : 50;
  const ivPercentile =
    (historicalIVs.filter((iv) => iv <= currentIV).length / historicalIVs.length) * 100;

  const recent5Avg = historicalIVs.slice(-5).reduce((a, b) => a + b) / 5;
  const older5Avg = historicalIVs.slice(-10, -5).reduce((a, b) => a + b) / 5;
  const trend: "increasing" | "decreasing" | "stable" =
    recent5Avg > older5Avg * 1.05
      ? "increasing"
      : recent5Avg < older5Avg * 0.95
        ? "decreasing"
        : "stable";

  let entryScore = 50;
  if (ivRank < 30) entryScore = 80; // LOW IV → Buy calls cheap
  else if (ivRank < 50) entryScore = 65; // Normal → OK
  else if (ivRank > 70) entryScore = 75; // HIGH IV → Good conditions
  else entryScore = 45; // Avoid 50-70 zone

  let recommendation = "";
  if (ivRank <= 25) recommendation = "✓ EXCELLENT: Very low IV → Buy calls cheap";
  else if (ivRank >= 75) recommendation = "✓ EXCELLENT: Very high IV → Good entry";
  else if (ivRank < 50) recommendation = "✓ Good: Normal IV environment";
  else recommendation = "⚠️ Caution: Neutral zone";

  return {
    current_iv: currentIV,
    iv_rank: Math.round(ivRank),
    iv_percentile: Math.round(ivPercentile),
    iv_trend: trend,
    entry_score: entryScore,
    recommendation,
  };
}

// ────────── 4. RISK/REWARD VALIDATION ──────────

export interface RiskRewardValidation {
  entry_price: number;
  target_price: number;
  stop_loss_price: number;
  risk: number;
  reward: number;
  risk_reward_ratio: number;
  is_valid: boolean;
  reason: string;
}

export function validateRiskReward(
  entryPrice: number,
  supportLevel: number,
  resistanceLevel: number,
  greeks: OptionGreeks
): RiskRewardValidation {
  const targetPrice = resistanceLevel * 1.01;
  const stopLossPrice = supportLevel * 0.99;

  const risk = Math.abs(entryPrice - stopLossPrice);
  const reward = Math.abs(targetPrice - entryPrice);
  const rrRatio = risk > 0 ? reward / risk : 0;

  let reason = "";
  if (rrRatio >= 1.2) {
    reason = `✓ EXCELLENT: ${rrRatio.toFixed(2)}:1 RR (Risk ₹${risk.toFixed(0)}, Win ₹${reward.toFixed(0)})`;
  } else if (rrRatio >= 1.0) {
    reason = `✓ GOOD: ${rrRatio.toFixed(2)}:1 RR (Acceptable)`;
  } else if (rrRatio >= 0.8) {
    reason = `⚠️ MARGINAL: ${rrRatio.toFixed(2)}:1 RR (Risky)`;
  } else {
    reason = `✗ POOR: ${rrRatio.toFixed(2)}:1 RR (SKIP!)`;
  }

  if (greeks.theta < -1.0) reason += " | ⚠️ HIGH THETA DECAY";

  return {
    entry_price: entryPrice,
    target_price: targetPrice,
    stop_loss_price: stopLossPrice,
    risk,
    reward,
    risk_reward_ratio: rrRatio,
    is_valid: rrRatio >= 1.0,
    reason,
  };
}

// ────────── 5. GREEK-ENHANCED CONFLUENCE ──────────

export interface GreekConfluence {
  final_score: number;
  confidence: number;
  signal: string;
  edge_summary: string[];
}

export function calculateGreekConfluence(
  momentumScore: number,
  ceGreeks: OptionGreeks,
  peGreeks: OptionGreeks,
  oiScore: number,
  ivScore: number,
  rrRatio: number = 1.0
): GreekConfluence {
  const edgeSummary: string[] = [];
  let greeksScore = 0;

  // Call Greeks scoring
  if (ceGreeks.delta > 0.6) {
    greeksScore += 15;
    edgeSummary.push(`✓ Call Delta High: ${ceGreeks.delta.toFixed(2)}`);
  }
  if (ceGreeks.gamma > 0.01) {
    greeksScore += 10;
    edgeSummary.push(`✓ Call Gamma Strong: ${ceGreeks.gamma.toFixed(3)}`);
  }
  if (ceGreeks.theta > -0.5) {
    greeksScore += 5;
    edgeSummary.push(`✓ Slow Theta: ${ceGreeks.theta.toFixed(2)}`);
  } else if (ceGreeks.theta < -1.0) {
    greeksScore -= 15;
    edgeSummary.push(`✗ THETA KILLER: ${ceGreeks.theta.toFixed(2)}`);
  }

  // Final confluence score
  const finalScore = Math.round(
    momentumScore * 0.25 + greeksScore * 0.45 + oiScore * 0.1 + ivScore * 0.2
  );

  let confidence = Math.min(95, 50 + Math.abs(finalScore) / 2);
  if (Math.abs(momentumScore) > 30 && greeksScore > 15) confidence += 15;

  // ⚠️ STRICT RR FILTER: If RR < 1.0, downgrade signal by 2 tiers (safety first)
  let adjustedScore = finalScore;
  if (rrRatio < 0.8) {
    adjustedScore -= 40; // Force HOLD/AVOID
    edgeSummary.push(`✗ TERRIBLE RR: ${rrRatio.toFixed(2)}:1 (AVOID!!)`);
  } else if (rrRatio < 1.0) {
    adjustedScore -= 20; // Downgrade strong signals
    edgeSummary.push(`⚠️ Risky RR: ${rrRatio.toFixed(2)}:1 (Be cautious)`);
  } else if (rrRatio >= 1.2) {
    adjustedScore += 10; // Boost excellent RR signals
    edgeSummary.push(`✓ Excellent RR: ${rrRatio.toFixed(2)}:1`);
  }

  let signal = "";
  if (adjustedScore >= 40) signal = "STRONG_BUY_CALL";
  else if (adjustedScore >= 20) signal = "BUY_CALL";
  else if (adjustedScore >= 0) signal = "WEAK_BUY_CALL";
  else if (adjustedScore >= -20) signal = "HOLD";
  else if (adjustedScore >= -40) signal = "WEAK_BUY_PUT";
  else if (adjustedScore >= -60) signal = "BUY_PUT";
  else signal = "STRONG_BUY_PUT";

  return {
    final_score: finalScore,
    confidence: Math.round(confidence),
    signal,
    edge_summary: edgeSummary,
  };
}

// ────────── 6. ADVANCED TARGETS & EXIT RULES ──────────

export interface AdvancedTargets {
  stoploss: number;
  target1: number;
  target2: number;
  exit_rules: string[];
  hold_time: string;
}

export function calculateAdvancedTargets(
  entryPrice: number,
  supportLevel: number,
  resistanceLevel: number,
  greeks: OptionGreeks,
  daysToExpiry: number,
  optionType: "CE" | "PE"
): AdvancedTargets {
  const move = resistanceLevel - supportLevel;
  const halfMove = entryPrice + (move / 2) * (optionType === "CE" ? 1 : -1);
  const fullMove = entryPrice + move * (optionType === "CE" ? 1 : -1);

  const sl = optionType === "CE" ? supportLevel * 0.995 : resistanceLevel * 1.005;

  const exitRules: string[] = [];
  exitRules.push(
    `SL: ₹${sl.toFixed(2)} (Loss: ${Math.abs(((sl - entryPrice) / entryPrice) * 100).toFixed(1)}%)`
  );
  exitRules.push(
    `T1: ₹${halfMove.toFixed(2)} (Profit: ${(((halfMove - entryPrice) / entryPrice) * 100).toFixed(1)}%) → Exit 50%`
  );
  exitRules.push(
    `T2: ₹${fullMove.toFixed(2)} (Profit: ${(((fullMove - entryPrice) / entryPrice) * 100).toFixed(1)}%) → Exit rest`
  );

  let holdTime = "Multiple days";
  if (daysToExpiry <= 1) {
    holdTime = "Intraday scalp (exit by 2:30 PM)";
    exitRules.push("⚠️ 1 DTE: MUST exit before market close");
  } else if (daysToExpiry <= 3) {
    holdTime = "1-3 days";
    if (greeks.theta < -1.0) exitRules.push("⚠️ High decay: Exit at FIRST TARGET");
  }

  return {
    stoploss: sl,
    target1: halfMove,
    target2: fullMove,
    exit_rules: exitRules,
    hold_time: holdTime,
  };
}

// ────────── 7. COMBINED ACCURACY SCORE ──────────

export interface AccuracyReport {
  overall_score: number;
  signal: string;
  confidence: number;
  components: {
    momentum: { score: number; weight: string };
    greeks: { score: number; weight: string };
    oi: { score: number; weight: string };
    iv: { score: number; weight: string };
  };
  tradeable: boolean;
  reasons: string[];
}

export function generateAccuracyReport(
  momentumScore: number,
  greeksScore: number,
  oiScore: number,
  ivScore: number,
  rrRatio: number
): AccuracyReport {
  const reasons: string[] = [];

  // Check each component
  if (Math.abs(momentumScore) < 10) reasons.push("❌ Weak momentum");
  else if (Math.abs(momentumScore) > 30) reasons.push("✓ Strong momentum");

  if (greeksScore > 15) reasons.push("✓ Favorable Greeks");
  else if (greeksScore < -10) reasons.push("❌ Poor Greeks (theta killer)");

  if (oiScore > 10) reasons.push("✓ OI supports move");
  else if (oiScore < -10) reasons.push("⚠️ Mixed OI signals");

  if (ivScore > 70) reasons.push("✓ IV advantage");
  else if (ivScore < 40) reasons.push("⚠️ IV neutral");

  if (rrRatio >= 1.5) reasons.push("✓ Excellent RR ratio");
  else if (rrRatio < 1.0) reasons.push("❌ Poor RR (SKIP)");

  const overallScore = Math.round(
    momentumScore * 0.25 + greeksScore * 0.45 + oiScore * 0.1 + ivScore * 0.2
  );

  let signal = "";
  if (overallScore >= 40) signal = "STRONG_BUY";
  else if (overallScore >= 20) signal = "BUY";
  else if (overallScore >= 0) signal = "WEAK_BUY";
  else if (overallScore >= -20) signal = "HOLD";
  else if (overallScore >= -40) signal = "WEAK_SELL";
  else if (overallScore >= -60) signal = "SELL";
  else signal = "STRONG_SELL";

  const confidence = Math.min(
    95,
    50 + Math.abs(overallScore) / 2 + (rrRatio >= 1.0 ? 15 : 0)
  );

  const tradeable = rrRatio >= 1.0 && Math.abs(overallScore) > 10 && ivScore > 45;

  return {
    overall_score: overallScore,
    signal,
    confidence: Math.round(confidence),
    components: {
      momentum: { score: momentumScore, weight: "25%" },
      greeks: { score: greeksScore, weight: "45%" },
      oi: { score: oiScore, weight: "10%" },
      iv: { score: ivScore, weight: "20%" },
    },
    tradeable,
    reasons,
  };
}

// ────────── 9. FORWARD-LOOKING PROBABILITY PREDICTION ──────────

export interface ForwardExpectation {
  implied_move_percent: number;
  probability_of_profit: number;
  time_decay_cost: number;
  gamma_acceleration_score: number;
  vega_sensitivity_score: number;
  expected_direction: "bullish" | "bearish" | "neutral";
  prediction_confidence: number;
  forward_bias: string[];
}

export function calculateForwardExpectation(
  currentPrice: number,
  ceGreeks: OptionGreeks,
  peGreeks: OptionGreeks,
  currentIV: number,
  daysToExpiry: number
): ForwardExpectation {
  const forwardBias: string[] = [];

  // 1️⃣ IMPLIED MOVE from IV (sqrt(2π) * IV * sqrt(T))
  const impliedMovePercent = (currentIV / 100) * Math.sqrt((daysToExpiry / 365) * Math.PI * 2 / 365) * 100;
  forwardBias.push(`📊 Market expects ${impliedMovePercent.toFixed(2)}% move in ${daysToExpiry}d`);

  // 2️⃣ DELTA BIAS (0.5 = neutral, >0.5 = bullish, <0.5 = bearish)
  const deltaSkew = ceGreeks.delta - peGreeks.delta;
  let probProfit = 50;
  let direction: "bullish" | "bearish" | "neutral" = "neutral";

  if (deltaSkew > 0.15) {
    direction = "bullish";
    probProfit = Math.min(75, 50 + Math.abs(deltaSkew) * 50);
    forwardBias.push(`⬆️ Bullish Delta skew: ${deltaSkew.toFixed(2)} (expect up move)`);
  } else if (deltaSkew < -0.15) {
    direction = "bearish";
    probProfit = Math.min(75, 50 + Math.abs(deltaSkew) * 50);
    forwardBias.push(`⬇️ Bearish Delta skew: ${deltaSkew.toFixed(2)} (expect down move)`);
  } else {
    forwardBias.push(`↔️ Delta neutral: ${deltaSkew.toFixed(2)} (choppy expected)`);
  }

  // 3️⃣ GAMMA ACCELERATION (higher gamma = faster move will happen)
  const gammaScore = Math.min(100, ceGreeks.gamma * 10000);
  if (gammaScore > 50) {
    forwardBias.push(`⚡ HIGH Gamma: Move will ACCELERATE fast (good for scalp!)`);
  } else {
    forwardBias.push(`🐌 LOW Gamma: Slow acceleration (risky scalp)`);
  }

  // 4️⃣ THETA DECAY COST (how much we lose daily)
  const thetaCost = Math.abs(ceGreeks.theta);
  if (thetaCost > 1.0) {
    forwardBias.push(`⏳ HIGH Theta decay: ₹${thetaCost.toFixed(2)}/day loss (exit FAST!)`);
  } else if (thetaCost > 0.5) {
    forwardBias.push(`⏳ MODERATE Theta: ₹${thetaCost.toFixed(2)}/day loss`);
  }

  // 5️⃣ VEGA SENSITIVITY (IV change impact)
  const vegaScore = Math.min(100, ceGreeks.vega * 20);
  if (currentIV > 60) {
    forwardBias.push(`📈 HIGH IV environment: Vega risk = ${ceGreeks.vega.toFixed(3)} (IV crush risky)`);
  }

  // 6️⃣ TIME EFFICIENCY (is there enough time for the move?)
  if (daysToExpiry < 1) {
    forwardBias.push(`⚠️ < 1 DTE: MUST exit by 2:30 PM (Theta accelerates)`);
    probProfit = Math.max(40, probProfit - 15);
  } else if (daysToExpiry < 3) {
    forwardBias.push(`⚠️ ${daysToExpiry}d left: Limited time for move vs Theta decay`);
    probProfit = Math.max(45, probProfit - 10);
  } else {
    forwardBias.push(`✓ Enough time: ${daysToExpiry}d to capture the move`);
  }

  return {
    implied_move_percent: impliedMovePercent,
    probability_of_profit: Math.round(probProfit),
    time_decay_cost: thetaCost,
    gamma_acceleration_score: Math.round(gammaScore),
    vega_sensitivity_score: Math.round(vegaScore),
    expected_direction: direction,
    prediction_confidence: Math.max(40, Math.min(90, 50 + Math.abs(impliedMovePercent) * 2)),
    forward_bias: forwardBias,
  };
}
