"use client";

import { useState, useEffect } from "react";

export default function AccuracyDashboard() {
  const [symbol, setSymbol] = useState("NIFTY");
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState<any>(null);

  const runAnalysis = async (sym: string) => {
    try {
      setLoading(true);

      // Call the API endpoint for high-accuracy analysis
      const response = await fetch(`/api/accuracy-demo?symbol=${sym}`, {
        method: "GET",
      });

      if (!response.ok) {
        console.error(`API error: ${response.statusText}`);
        return;
      }

      const apiData = await response.json();

      // Transform API response for display
      setData({
        currentPrice: apiData.current_price,
        atmStrike: apiData.atm_strike,
        support: apiData.support_level,
        resistance: apiData.resistance_level,
        ceGreeks: apiData.Greeks.call,
        peGreeks: apiData.Greeks.put,
        ivAnalysis: apiData.volatility,
        rrValidation: apiData.risk_reward,
        confluence: {
          signal: apiData.signal,
          confidence: apiData.confidence,
        },
        targets: apiData.exit_plan,
        report: {
          tradeable: apiData.tradeable,
          signal: apiData.signal,
          confidence: apiData.confidence,
          overall_score: apiData.overall_accuracy_score,
          components: {
            momentum: {
              score: Math.round(apiData.accuracy_components[0].value * 0.4),
              weight: 40,
            },
            greeks: {
              score: Math.round(apiData.accuracy_components[1].value * 0.35),
              weight: 35,
            },
            oi: {
              score: Math.round(apiData.accuracy_components[2].value * 0.15),
              weight: 15,
            },
            volatility: {
              score: Math.round(apiData.accuracy_components[3].value * 0.1),
              weight: 10,
            },
          },
          reasons: apiData.trading_reasons,
        },
      });
    } catch (error) {
      console.error("Analysis error:", error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runAnalysis(symbol);
  }, []);

  if (!data) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-black p-6">
        <div className="text-center text-white">Loading...</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-black p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-4xl font-bold text-white mb-2">📊 Accuracy Enhanced Dashboard</h1>
          <p className="text-slate-300">High-accuracy options trading signals with 8 improvements</p>
        </div>

        {/* Symbol Selector */}
        <div className="bg-slate-800 rounded-lg p-6 mb-6 border border-slate-700">
          <div className="flex gap-4 items-end">
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">Select Symbol</label>
              <select
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                disabled={loading}
                className="px-4 py-2 bg-slate-700 border border-slate-600 rounded text-white"
              >
                <option value="NIFTY">NIFTY 50</option>
                <option value="BANKNIFTY">Bank NIFTY</option>
              </select>
            </div>
            <button
              onClick={() => runAnalysis(symbol)}
              disabled={loading}
              className="px-6 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-slate-600 text-white rounded font-medium"
            >
              {loading ? "Analyzing..." : "Analyze Now"}
            </button>
          </div>
        </div>

        {/* Main Signal - Large */}
        <div
          className={`rounded-lg p-8 mb-6 border ${
            data.report.tradeable
              ? "bg-gradient-to-r from-green-900 to-emerald-900 border-green-700"
              : "bg-gradient-to-r from-red-900 to-rose-900 border-red-700"
          }`}
        >
          <div className="text-center">
            <div
              className={`text-6xl font-bold mb-2 ${
                data.report.tradeable ? "text-green-300" : "text-red-300"
              }`}
            >
              {data.report.signal}
            </div>
            <div className="text-2xl text-white mb-4">
              Confidence: <span className="font-bold">{data.report.confidence}%</span>
            </div>
            <div className={`text-lg ${data.report.tradeable ? "text-green-200" : "text-red-200"}`}>
              {data.report.tradeable ? "✓ TRADEABLE" : "✗ AVOID THIS TRADE"}
            </div>
          </div>
        </div>

        {/* Current Price & Levels */}
        <div className="grid md:grid-cols-4 gap-4 mb-6">
          <div className="bg-slate-800 rounded-lg p-4 border border-slate-700">
            <div className="text-sm text-slate-400">Current Price</div>
            <div className="text-2xl font-bold text-white">₹{data.currentPrice.toLocaleString()}</div>
            <div className="text-xs text-slate-500 mt-1">ATM Strike: ₹{data.atmStrike}</div>
          </div>
          <div className="bg-slate-800 rounded-lg p-4 border border-slate-700">
            <div className="text-sm text-slate-400">Support</div>
            <div className="text-2xl font-bold text-red-400">₹{data.support.toFixed(0)}</div>
            <div className="text-xs text-slate-500 mt-1">Downside Risk</div>
          </div>
          <div className="bg-slate-800 rounded-lg p-4 border border-slate-700">
            <div className="text-sm text-slate-400">Resistance</div>
            <div className="text-2xl font-bold text-green-400">₹{data.resistance.toFixed(0)}</div>
            <div className="text-xs text-slate-500 mt-1">Upside Target</div>
          </div>
          <div className="bg-slate-800 rounded-lg p-4 border border-slate-700">
            <div className="text-sm text-slate-400">Overall Score</div>
            <div className="text-2xl font-bold text-blue-400">{data.report.overall_score}</div>
            <div className="text-xs text-slate-500 mt-1">-100 to +100</div>
          </div>
        </div>

        {/* Component Scores */}
        <div className="grid md:grid-cols-4 gap-4 mb-6">
          {Object.entries(data.report.components).map(([key, val]: any) => (
            <div key={key} className="bg-slate-800 rounded-lg p-4 border border-slate-700">
              <div className="text-sm font-bold text-slate-300 uppercase mb-2">{key}</div>
              <div className={`text-3xl font-bold mb-1 ${val.score > 0 ? "text-green-400" : "text-red-400"}`}>
                {val.score > 0 ? "+" : ""}{val.score}
              </div>
              <div className="text-xs text-slate-400">Weight: {val.weight}</div>
            </div>
          ))}
        </div>

        {/* Greeks Analysis */}
        <div className="grid md:grid-cols-2 gap-6 mb-6">
          {/* Calls */}
          <div className="bg-slate-800 rounded-lg p-6 border border-slate-700">
            <h3 className="text-lg font-bold text-green-400 mb-4">📈 CALL Greeks (CE) {data.atmStrike}</h3>
            <div className="space-y-3">
              <div className="flex justify-between items-center p-3 bg-slate-700 rounded">
                <span className="text-slate-300">Delta</span>
                <span className="text-white font-mono font-bold">{data.ceGreeks.delta.toFixed(2)}</span>
              </div>
              <div className="flex justify-between items-center p-3 bg-slate-700 rounded">
                <span className="text-slate-300">Gamma</span>
                <span className="text-white font-mono font-bold">{data.ceGreeks.gamma.toFixed(3)}</span>
              </div>
              <div
                className={`flex justify-between items-center p-3 rounded ${
                  data.ceGreeks.theta > -0.5 ? "bg-green-900" : "bg-red-900"
                }`}
              >
                <span className="text-slate-200">Theta (Daily)</span>
                <span className="font-mono font-bold">{data.ceGreeks.theta.toFixed(2)}</span>
              </div>
              <div className="flex justify-between items-center p-3 bg-slate-700 rounded">
                <span className="text-slate-300">Vega</span>
                <span className="text-white font-mono font-bold">{data.ceGreeks.vega.toFixed(3)}</span>
              </div>
            </div>
          </div>

          {/* Puts */}
          <div className="bg-slate-800 rounded-lg p-6 border border-slate-700">
            <h3 className="text-lg font-bold text-red-400 mb-4">📉 PUT Greeks (PE) {data.atmStrike}</h3>
            <div className="space-y-3">
              <div className="flex justify-between items-center p-3 bg-slate-700 rounded">
                <span className="text-slate-300">Delta</span>
                <span className="text-white font-mono font-bold">{data.peGreeks.delta.toFixed(2)}</span>
              </div>
              <div className="flex justify-between items-center p-3 bg-slate-700 rounded">
                <span className="text-slate-300">Gamma</span>
                <span className="text-white font-mono font-bold">{data.peGreeks.gamma.toFixed(3)}</span>
              </div>
              <div
                className={`flex justify-between items-center p-3 rounded ${
                  data.peGreeks.theta > -0.5 ? "bg-green-900" : "bg-red-900"
                }`}
              >
                <span className="text-slate-200">Theta (Daily)</span>
                <span className="font-mono font-bold">{data.peGreeks.theta.toFixed(2)}</span>
              </div>
              <div className="flex justify-between items-center p-3 bg-slate-700 rounded">
                <span className="text-slate-300">Vega</span>
                <span className="text-white font-mono font-bold">{data.peGreeks.vega.toFixed(3)}</span>
              </div>
            </div>
          </div>
        </div>

        {/* IV Analysis */}
        <div className="bg-slate-800 rounded-lg p-6 mb-6 border border-slate-700">
          <h3 className="text-lg font-bold text-white mb-4">🔥 Volatility (IV) Analysis</h3>
          <div className="grid md:grid-cols-4 gap-4 mb-4">
            <div className="bg-slate-700 rounded p-4">
              <div className="text-sm text-slate-400">IV Rank</div>
              <div className="text-3xl font-bold text-white">{data.ivAnalysis.iv_rank}%</div>
              <div className="text-xs text-slate-400 mt-1">0=Low, 100=High</div>
            </div>
            <div className="bg-slate-700 rounded p-4">
              <div className="text-sm text-slate-400">IV Percentile</div>
              <div className="text-3xl font-bold text-white">{data.ivAnalysis.iv_percentile}%</div>
              <div className="text-xs text-slate-400 mt-1">Historical comparison</div>
            </div>
            <div className="bg-slate-700 rounded p-4">
              <div className="text-sm text-slate-400">Trend</div>
              <div className="text-2xl font-bold text-blue-400 capitalize">
                {data.ivAnalysis.iv_trend}
              </div>
              <div className="text-xs text-slate-400 mt-1">Direction</div>
            </div>
            <div className="bg-slate-700 rounded p-4">
              <div className="text-sm text-slate-400">Entry Score</div>
              <div className="text-3xl font-bold text-green-400">{data.ivAnalysis.entry_score}/100</div>
              <div className="text-xs text-slate-400 mt-1">Buy advantage</div>
            </div>
          </div>
          <div className="bg-blue-900 border border-blue-700 rounded p-4">
            <div className="text-blue-100">{data.ivAnalysis.recommendation}</div>
          </div>
        </div>

        {/* Risk/Reward */}
        <div className="bg-slate-800 rounded-lg p-6 mb-6 border border-slate-700">
          <h3 className="text-lg font-bold text-white mb-4">⚖️ Risk/Reward Validation</h3>
          <div className="grid md:grid-cols-3 gap-4 mb-4">
            <div className="bg-red-900 rounded p-4">
              <div className="text-sm text-red-200">Risk</div>
              <div className="text-3xl font-bold text-red-100">₹{data.rrValidation.risk.toFixed(0)}</div>
            </div>
            <div
              className={`rounded p-4 ${
                data.rrValidation.risk_reward_ratio >= 1.5 ? "bg-green-900" : "bg-yellow-900"
              }`}
            >
              <div className="text-sm">Reward / Risk Ratio</div>
              <div className="text-3xl font-bold">
                {data.rrValidation.risk_reward_ratio.toFixed(2)}:1
              </div>
            </div>
            <div className="bg-green-900 rounded p-4">
              <div className="text-sm text-green-200">Reward</div>
              <div className="text-3xl font-bold text-green-100">₹{data.rrValidation.reward.toFixed(0)}</div>
            </div>
          </div>
          <div
            className={`p-4 rounded ${
              data.rrValidation.is_valid ? "bg-green-900 text-green-100" : "bg-red-900 text-red-100"
            }`}
          >
            {data.rrValidation.reason}
          </div>
        </div>

        {/* Advanced Exit Rules */}
        <div className="bg-slate-800 rounded-lg p-6 mb-6 border border-slate-700">
          <h3 className="text-lg font-bold text-white mb-4">🎯 Advanced Exit Plan</h3>
          <div className="space-y-2 mb-4">
            {data.targets.exit_rules.map((rule: string, i: number) => (
              <div key={i} className="flex items-start gap-3 p-3 bg-slate-700 rounded">
                <span className="text-lg">📍</span>
                <span className="text-white">{rule}</span>
              </div>
            ))}
          </div>
          <div className="p-4 bg-blue-900 rounded">
            <div className="text-blue-100 font-bold">
              Expected Hold Time: <span className="text-blue-300">{data.targets.hold_time}</span>
            </div>
          </div>
        </div>

        {/* Reasons Summary */}
        <div className="bg-slate-800 rounded-lg p-6 border border-slate-700">
          <h3 className="text-lg font-bold text-white mb-4">📋 Signal Summary</h3>
          <div className="space-y-2">
            {data.report.reasons.map((reason: string, i: number) => (
              <div
                key={i}
                className={`flex items-center gap-3 p-3 rounded ${
                  reason.includes("✓") ? "bg-green-900" : reason.includes("❌") ? "bg-red-900" : "bg-yellow-900"
                }`}
              >
                <span className="text-lg">{reason.substring(0, 2)}</span>
                <span className="text-white">{reason.substring(2)}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
