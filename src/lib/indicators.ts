/**
 * Technical Indicators - Pure TypeScript implementations
 * Ported from Python numpy implementations.
 */

// ─── EMA ─────────────────────────────────────────────────────────────────────

export function calcEMA(data: number[], period: number): number[] {
  const k = 2.0 / (period + 1);
  const out = new Array<number>(data.length);
  out[0] = data[0];
  for (let i = 1; i < data.length; i++) {
    out[i] = data[i] * k + out[i - 1] * (1 - k);
  }
  return out;
}

// ─── SMA ─────────────────────────────────────────────────────────────────────

export function calcSMA(data: number[], period: number): number[] {
  const out = new Array<number>(data.length).fill(NaN);
  if (data.length < period) return out;
  let cumsum = 0;
  for (let i = 0; i < data.length; i++) {
    cumsum += data[i];
    if (i >= period) cumsum -= data[i - period];
    if (i >= period - 1) out[i] = cumsum / period;
  }
  return out;
}

// ─── RSI ─────────────────────────────────────────────────────────────────────

export function calcRSI(data: number[], period: number = 14): number[] {
  const rsi = new Array<number>(data.length).fill(NaN);
  if (data.length < period + 1) return rsi;

  const avgGain = new Array<number>(data.length).fill(0);
  const avgLoss = new Array<number>(data.length).fill(0);

  // Initial averages
  let gainSum = 0;
  let lossSum = 0;
  for (let i = 1; i <= period; i++) {
    const delta = data[i] - data[i - 1];
    if (delta > 0) gainSum += delta;
    else lossSum += Math.abs(delta);
  }
  avgGain[period] = gainSum / period;
  avgLoss[period] = lossSum / period;

  for (let i = period + 1; i < data.length; i++) {
    const delta = data[i] - data[i - 1];
    const gain = delta > 0 ? delta : 0;
    const loss = delta < 0 ? Math.abs(delta) : 0;
    avgGain[i] = (avgGain[i - 1] * (period - 1) + gain) / period;
    avgLoss[i] = (avgLoss[i - 1] * (period - 1) + loss) / period;
  }

  for (let i = period; i < data.length; i++) {
    const rs = avgLoss[i] !== 0 ? avgGain[i] / avgLoss[i] : 100;
    rsi[i] = 100 - 100 / (1 + rs);
  }

  return rsi;
}

// ─── MACD ────────────────────────────────────────────────────────────────────

export function calcMACD(
  data: number[],
  fast: number = 12,
  slow: number = 26,
  signal: number = 9
): { macdLine: number[]; signalLine: number[]; histogram: number[] } {
  const emaFast = calcEMA(data, fast);
  const emaSlow = calcEMA(data, slow);
  const macdLine = emaFast.map((f, i) => f - emaSlow[i]);
  const signalLine = calcEMA(macdLine, signal);
  const histogram = macdLine.map((m, i) => m - signalLine[i]);
  return { macdLine, signalLine, histogram };
}

// ─── Bollinger Bands ─────────────────────────────────────────────────────────

export function calcBollinger(
  data: number[],
  period: number = 20,
  stdDev: number = 2
): { upper: number[]; middle: number[]; lower: number[]; pctB: number[] } {
  const middle = calcSMA(data, period);
  const upper = new Array<number>(data.length).fill(NaN);
  const lower = new Array<number>(data.length).fill(NaN);
  const pctB = new Array<number>(data.length).fill(NaN);

  for (let i = period - 1; i < data.length; i++) {
    const slice = data.slice(i - period + 1, i + 1);
    const mean = middle[i];
    const variance = slice.reduce((sum, v) => sum + (v - mean) ** 2, 0) / period;
    const std = Math.sqrt(variance);

    upper[i] = mean + stdDev * std;
    lower[i] = mean - stdDev * std;
    pctB[i] = std !== 0 ? (data[i] - lower[i]) / (upper[i] - lower[i]) : 0.5;
  }

  return { upper, middle, lower, pctB };
}

// ─── Stochastic ──────────────────────────────────────────────────────────────

export function calcStochastic(
  high: number[],
  low: number[],
  close: number[],
  kPeriod: number = 14,
  dPeriod: number = 3
): { k: number[]; d: number[] } {
  const n = close.length;
  const k = new Array<number>(n).fill(NaN);
  const d = new Array<number>(n).fill(NaN);

  for (let i = kPeriod - 1; i < n; i++) {
    let hh = -Infinity;
    let ll = Infinity;
    for (let j = i - kPeriod + 1; j <= i; j++) {
      if (high[j] > hh) hh = high[j];
      if (low[j] < ll) ll = low[j];
    }
    k[i] = hh !== ll ? ((close[i] - ll) / (hh - ll)) * 100 : 50;
  }

  for (let i = kPeriod - 1 + dPeriod - 1; i < n; i++) {
    let sum = 0;
    for (let j = i - dPeriod + 1; j <= i; j++) {
      sum += k[j];
    }
    d[i] = sum / dPeriod;
  }

  return { k, d };
}

// ─── ADX ─────────────────────────────────────────────────────────────────────

export function calcADX(
  high: number[],
  low: number[],
  close: number[],
  period: number = 14
): { adx: number[]; plusDI: number[]; minusDI: number[] } {
  const n = close.length;
  const plusDM = new Array<number>(n).fill(0);
  const minusDM = new Array<number>(n).fill(0);
  const tr = new Array<number>(n).fill(0);
  const atr = new Array<number>(n).fill(0);
  const plusDI = new Array<number>(n).fill(0);
  const minusDI = new Array<number>(n).fill(0);
  const dx = new Array<number>(n).fill(NaN);
  const adx = new Array<number>(n).fill(NaN);

  for (let i = 1; i < n; i++) {
    const up = high[i] - high[i - 1];
    const dn = low[i - 1] - low[i];
    plusDM[i] = up > dn && up > 0 ? up : 0;
    minusDM[i] = dn > up && dn > 0 ? dn : 0;
    tr[i] = Math.max(
      high[i] - low[i],
      Math.abs(high[i] - close[i - 1]),
      Math.abs(low[i] - close[i - 1])
    );
  }

  if (n <= period) return { adx, plusDI, minusDI };

  // Initial smoothed values
  let sumTR = 0;
  let sumPlusDM = 0;
  let sumMinusDM = 0;
  for (let i = 1; i <= period; i++) {
    sumTR += tr[i];
    sumPlusDM += plusDM[i];
    sumMinusDM += minusDM[i];
  }
  atr[period] = sumTR;
  plusDI[period] = atr[period] ? (100 * sumPlusDM) / atr[period] : 0;
  minusDI[period] = atr[period] ? (100 * sumMinusDM) / atr[period] : 0;
  const diSum = plusDI[period] + minusDI[period];
  dx[period] = diSum ? (100 * Math.abs(plusDI[period] - minusDI[period])) / diSum : 0;

  let smoothedPlus = sumPlusDM;
  let smoothedMinus = sumMinusDM;

  for (let i = period + 1; i < n; i++) {
    atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period;
    smoothedPlus = (smoothedPlus * (period - 1) + plusDM[i]) / period;
    smoothedMinus = (smoothedMinus * (period - 1) + minusDM[i]) / period;
    plusDI[i] = atr[i] ? (100 * smoothedPlus) / atr[i] : 0;
    minusDI[i] = atr[i] ? (100 * smoothedMinus) / atr[i] : 0;
    const ds = plusDI[i] + minusDI[i];
    dx[i] = ds ? (100 * Math.abs(plusDI[i] - minusDI[i])) / ds : 0;
  }

  // ADX smoothing
  if (n > 2 * period - 1) {
    let sumDX = 0;
    let count = 0;
    for (let i = period; i < 2 * period; i++) {
      if (!isNaN(dx[i])) {
        sumDX += dx[i];
        count++;
      }
    }
    adx[2 * period - 1] = count ? sumDX / count : NaN;

    for (let i = 2 * period; i < n; i++) {
      adx[i] = !isNaN(adx[i - 1])
        ? (adx[i - 1] * (period - 1) + dx[i]) / period
        : NaN;
    }
  }

  return { adx, plusDI, minusDI };
}

// ─── Williams %R ─────────────────────────────────────────────────────────────

export function calcWilliamsR(
  high: number[],
  low: number[],
  close: number[],
  period: number = 14
): number[] {
  const n = close.length;
  const wr = new Array<number>(n).fill(NaN);

  for (let i = period - 1; i < n; i++) {
    let hh = -Infinity;
    let ll = Infinity;
    for (let j = i - period + 1; j <= i; j++) {
      if (high[j] > hh) hh = high[j];
      if (low[j] < ll) ll = low[j];
    }
    wr[i] = hh !== ll ? ((hh - close[i]) / (hh - ll)) * -100 : -50;
  }

  return wr;
}

// ─── Parabolic SAR ───────────────────────────────────────────────────────────

export function calcParabolicSAR(
  high: number[],
  low: number[],
  afStart: number = 0.02,
  afMax: number = 0.2
): number[] {
  const n = high.length;
  const sar = new Array<number>(n).fill(NaN);
  if (n < 2) return sar;

  let bull = true;
  let af = afStart;
  let ep = low[0];
  sar[0] = high[0];

  for (let i = 1; i < n; i++) {
    if (bull) {
      sar[i] = sar[i - 1] + af * (ep - sar[i - 1]);
      if (i >= 2) sar[i] = Math.min(sar[i], Math.min(low[i - 1], low[i - 2]));
      sar[i] = Math.min(sar[i], low[i]);
      if (low[i] < sar[i]) {
        bull = false;
        sar[i] = ep;
        ep = low[i];
        af = afStart;
      } else {
        if (high[i] > ep) {
          ep = high[i];
          af = Math.min(af + afStart, afMax);
        }
      }
    } else {
      sar[i] = sar[i - 1] + af * (ep - sar[i - 1]);
      if (i >= 2) sar[i] = Math.max(sar[i], Math.max(high[i - 1], high[i - 2]));
      sar[i] = Math.max(sar[i], high[i]);
      if (high[i] > sar[i]) {
        bull = true;
        sar[i] = ep;
        ep = high[i];
        af = afStart;
      } else {
        if (low[i] < ep) {
          ep = low[i];
          af = Math.min(af + afStart, afMax);
        }
      }
    }
  }

  return sar;
}

// ─── OBV ─────────────────────────────────────────────────────────────────────

export function calcOBV(close: number[], volume: number[]): number[] {
  const obv = new Array<number>(close.length).fill(0);
  for (let i = 1; i < close.length; i++) {
    if (close[i] > close[i - 1]) obv[i] = obv[i - 1] + volume[i];
    else if (close[i] < close[i - 1]) obv[i] = obv[i - 1] - volume[i];
    else obv[i] = obv[i - 1];
  }
  return obv;
}

// ─── VWAP ────────────────────────────────────────────────────────────────────

export function calcVWAP(high: number[], low: number[], close: number[], volume: number[]): number[] {
  const n = close.length;
  const vwap = new Array<number>(n).fill(0);
  let cumTPVol = 0;
  let cumVol = 0;

  for (let i = 0; i < n; i++) {
    const tp = (high[i] + low[i] + close[i]) / 3;
    cumTPVol += tp * volume[i];
    cumVol += volume[i];
    vwap[i] = cumVol !== 0 ? cumTPVol / cumVol : tp;
  }

  return vwap;
}

// ─── MFI (Money Flow Index) ──────────────────────────────────────────────────

export function calcMFI(
  high: number[],
  low: number[],
  close: number[],
  volume: number[],
  period: number = 14
): number[] {
  const n = close.length;
  const mfi = new Array<number>(n).fill(NaN);
  const tp = new Array<number>(n);
  const mf = new Array<number>(n);

  for (let i = 0; i < n; i++) {
    tp[i] = (high[i] + low[i] + close[i]) / 3;
    mf[i] = tp[i] * volume[i];
  }

  for (let i = period; i < n; i++) {
    let posFlow = 0;
    let negFlow = 0;
    for (let j = i - period + 1; j <= i; j++) {
      if (j > 0) {
        if (tp[j] > tp[j - 1]) posFlow += mf[j];
        else if (tp[j] < tp[j - 1]) negFlow += mf[j];
      }
    }
    mfi[i] = negFlow !== 0 ? 100 - 100 / (1 + posFlow / negFlow) : 100;
  }

  return mfi;
}

// ─── A/D Line ────────────────────────────────────────────────────────────────

export function calcADLine(
  high: number[],
  low: number[],
  close: number[],
  volume: number[]
): number[] {
  const n = close.length;
  const ad = new Array<number>(n).fill(0);

  for (let i = 0; i < n; i++) {
    const hl = high[i] - low[i];
    const mfm = hl === 0 ? 0 : ((close[i] - low[i]) - (high[i] - close[i])) / hl;
    ad[i] = i > 0 ? ad[i - 1] + mfm * volume[i] : mfm * volume[i];
  }

  return ad;
}

// ─── VPT (Volume Price Trend) ────────────────────────────────────────────────

export function calcVPT(close: number[], volume: number[]): number[] {
  const n = close.length;
  const vpt = new Array<number>(n).fill(0);

  for (let i = 1; i < n; i++) {
    const pct = close[i - 1] !== 0 ? (close[i] - close[i - 1]) / close[i - 1] : 0;
    vpt[i] = vpt[i - 1] + volume[i] * pct;
  }

  return vpt;
}

// ─── Volume Spike ────────────────────────────────────────────────────────────

export function calcVolumeSpike(
  volume: number[],
  period: number = 20,
  factor: number = 2.0
): boolean[] {
  const avg = calcSMA(volume, period);
  return volume.map((v, i) => (!isNaN(avg[i]) ? v > factor * avg[i] : false));
}

// ─── Pivot Points ────────────────────────────────────────────────────────────

export function calcPivotPoints(
  high: number[],
  low: number[],
  close: number[]
): { pp: number | null; r1: number | null; s1: number | null; r2: number | null; s2: number | null } {
  const n = close.length;
  if (n < 2) return { pp: null, r1: null, s1: null, r2: null, s2: null };

  const h = high[n - 2];
  const l = low[n - 2];
  const c = close[n - 2];
  const pp = (h + l + c) / 3;

  return {
    pp,
    r1: 2 * pp - l,
    s1: 2 * pp - h,
    r2: pp + (h - l),
    s2: pp - (h - l),
  };
}

// ─── Black-Scholes ───────────────────────────────────────────────────────────

function normCDF(x: number): number {
  const a1 = 0.254829592;
  const a2 = -0.284496736;
  const a3 = 1.421413741;
  const a4 = -1.453152027;
  const a5 = 1.061405429;
  const p = 0.3275911;
  const sign = x >= 0 ? 1 : -1;
  const ax = Math.abs(x) / Math.sqrt(2);
  const t = 1.0 / (1.0 + p * ax);
  const y = 1.0 - (((((a5 * t + a4) * t + a3) * t + a2) * t + a1) * t * Math.exp(-ax * ax));
  return 0.5 * (1.0 + sign * y);
}

function normPDF(x: number): number {
  return Math.exp(-0.5 * x * x) / Math.sqrt(2 * Math.PI);
}

function bsD1D2(s: number, k: number, t: number, r: number, sigma: number): [number, number] {
  if (t <= 0 || sigma <= 0) return [0, 0];
  const d1 = (Math.log(s / k) + (r + 0.5 * sigma * sigma) * t) / (sigma * Math.sqrt(t));
  return [d1, d1 - sigma * Math.sqrt(t)];
}

export function bsCall(s: number, k: number, t: number, r: number, sigma: number): number {
  if (t <= 0) return Math.max(s - k, 0);
  const [d1, d2] = bsD1D2(s, k, t, r, sigma);
  return s * normCDF(d1) - k * Math.exp(-r * t) * normCDF(d2);
}

export function bsPut(s: number, k: number, t: number, r: number, sigma: number): number {
  if (t <= 0) return Math.max(k - s, 0);
  const [d1, d2] = bsD1D2(s, k, t, r, sigma);
  return k * Math.exp(-r * t) * normCDF(-d2) - s * normCDF(-d1);
}

export interface BSGreeks {
  delta: number;
  gamma: number;
  vega: number;
  theta: number;
}

export function bsGreeks(
  s: number,
  k: number,
  t: number,
  r: number,
  sigma: number,
  optionType: "call" | "put"
): BSGreeks {
  const [d1, d2] = bsD1D2(s, k, t, r, sigma);
  if (t <= 1e-10) {
    const d =
      optionType === "call" ? (s > k ? 1.0 : 0.0) : (s > k ? 0.0 : 1.0);
    return { delta: d, gamma: 0, vega: 0, theta: 0 };
  }
  const nd1 = normPDF(d1);
  const gamma = nd1 / (s * sigma * Math.sqrt(t));
  const vega = (s * nd1 * Math.sqrt(t)) / 100;

  if (optionType === "call") {
    const delta = normCDF(d1);
    const theta =
      -(s * nd1 * sigma) / (2 * Math.sqrt(t)) -
      r * k * Math.exp(-r * t) * normCDF(d2);
    return {
      delta: Math.round(delta * 10000) / 10000,
      gamma: Math.round(gamma * 10000) / 10000,
      vega: Math.round(vega * 100) / 100,
      theta: Math.round((theta / 365) * 100) / 100,
    };
  } else {
    const delta = normCDF(d1) - 1;
    const theta =
      -(s * nd1 * sigma) / (2 * Math.sqrt(t)) +
      r * k * Math.exp(-r * t) * normCDF(-d2);
    return {
      delta: Math.round(delta * 10000) / 10000,
      gamma: Math.round(gamma * 10000) / 10000,
      vega: Math.round(vega * 100) / 100,
      theta: Math.round((theta / 365) * 100) / 100,
    };
  }
}
