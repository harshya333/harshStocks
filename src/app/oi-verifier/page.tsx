"use client";

import { useState, useEffect } from "react";
import { verifyOIData, displayVerificationReport } from "@/lib/oi-data-verifier";

export default function OIDataVerifierPage() {
  const [symbol, setSymbol] = useState("NIFTY");
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState<any>(null);
  const [report, setReport] = useState<any>(null);
  const [rawJson, setRawJson] = useState("");
  const [error, setError] = useState("");

  const fetchAndVerifyOI = async (sym: string) => {
    try {
      setLoading(true);
      setError("");
      setData(null);
      setReport(null);
      setRawJson("");

      // Try to fetch from your API first
      const resp = await fetch(`/api/oi-verify/${sym}`);
      let analysisData: any = null;

      if (resp.ok) {
        const json = await resp.json();
        analysisData = json?.oiData ?? json;   // route wraps the analysis in { oiData, verification }
      } else {
        // V12: no client-side fallback — server libs (Angel One login, file access) must never
        // be bundled into the browser.
        const j = await resp.json().catch(() => null);
        throw new Error(j?.error || `OI verify API returned HTTP ${resp.status}`);
      }

      setData(analysisData);
      setRawJson(JSON.stringify(analysisData, null, 2));

      // Verify the data
      const verification = verifyOIData(analysisData);
      setReport(verification);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(`Error: ${msg}`);
      console.error("OI Fetch Error:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAndVerifyOI(symbol);
  }, []);

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-black p-6">
      <div className="max-w-6xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-4xl font-bold text-white mb-2">🔍 OI Data Verifier</h1>
          <p className="text-slate-300">Check if your Open Interest data is REAL or FAKE</p>
        </div>

        {/* Controls */}
        <div className="bg-slate-800 rounded-lg p-6 mb-6 border border-slate-700">
          <div className="flex gap-4 items-end">
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">
                Select Symbol
              </label>
              <select
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                disabled={loading}
                className="px-4 py-2 bg-slate-700 border border-slate-600 rounded text-white"
              >
                <option value="NIFTY">NIFTY 50</option>
                <option value="BANKNIFTY">Bank NIFTY</option>
                <option value="RELIANCE">RELIANCE</option>
                <option value="TCS">TCS</option>
                <option value="INFY">INFOSYS</option>
              </select>
            </div>
            <button
              onClick={() => fetchAndVerifyOI(symbol)}
              disabled={loading}
              className="px-6 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-slate-600 text-white rounded font-medium"
            >
              {loading ? "Fetching..." : "Fetch & Verify"}
            </button>
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="bg-red-900 border border-red-700 text-red-100 px-4 py-3 rounded-lg mb-6">
            ❌ {error}
          </div>
        )}

        {/* Report */}
        {report && (
          <div className="bg-slate-800 rounded-lg p-6 mb-6 border border-slate-700">
            <div className="mb-4">
              <h2 className="text-2xl font-bold text-white mb-4">📊 Verification Result</h2>

              {/* Big Status */}
              <div
                className={`text-center p-6 rounded-lg mb-4 border ${
                  report.isReal
                    ? "bg-green-900 border-green-700 text-green-100"
                    : "bg-red-900 border-red-700 text-red-100"
                }`}
              >
                <div className="text-5xl font-bold mb-2">
                  {report.isReal ? "✓ REAL DATA" : "✗ FAKE DATA"}
                </div>
                <div className="text-lg">{report.summary.recommendedAction}</div>
                <div className="text-sm mt-2 opacity-75">Confidence: {report.confidence}%</div>
              </div>

              {/* Data Source */}
              <div className="bg-slate-700 rounded p-3 mb-4">
                <span className="text-slate-400">Data Source:</span>
                <span className="font-mono ml-2 text-white">{report.dataSource}</span>
              </div>

              {/* Findings */}
              <div className="space-y-2 mb-4">
                {report.findings.map((f: any, i: number) => (
                  <div key={i} className="flex items-start gap-3 p-3 bg-slate-700 rounded">
                    <span className="text-lg mt-1">
                      {f.status === "✓" ? "✅" : f.status === "✗" ? "❌" : "⚠️"}
                    </span>
                    <div className="flex-1">
                      <div className="font-medium text-white">{f.category}</div>
                      <div className="text-sm text-slate-300">{f.detail}</div>
                    </div>
                  </div>
                ))}
              </div>

              {/* Scoring */}
              <div className="grid grid-cols-3 gap-4">
                <div className="bg-green-900 rounded p-4 text-center">
                  <div className="text-2xl font-bold text-green-100">
                    {report.summary.realDataIndicators}
                  </div>
                  <div className="text-xs text-green-300">Real Indicators</div>
                </div>
                <div className="bg-red-900 rounded p-4 text-center">
                  <div className="text-2xl font-bold text-red-100">
                    {report.summary.fakeDataIndicators}
                  </div>
                  <div className="text-xs text-red-300">Fake Indicators</div>
                </div>
                <div className="bg-blue-900 rounded p-4 text-center">
                  <div className="text-2xl font-bold text-blue-100">
                    {report.summary.correctnessScore}%
                  </div>
                  <div className="text-xs text-blue-300">Confidence</div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Raw Data */}
        {data && (
          <div className="bg-slate-800 rounded-lg p-6 border border-slate-700 mb-6">
            <h3 className="text-lg font-bold text-white mb-4">📋 Raw OI Data (JSON)</h3>
            <div className="bg-slate-900 rounded p-4 overflow-x-auto">
              <pre className="text-xs text-slate-300 font-mono whitespace-pre-wrap break-words">
                {rawJson}
              </pre>
            </div>
          </div>
        )}

        {/* Tips */}
        <div className="bg-slate-800 rounded-lg p-6 border border-slate-700">
          <h3 className="text-lg font-bold text-white mb-4">💡 How to Identify Real vs Fake OI Data</h3>
          <div className="grid md:grid-cols-2 gap-4">
            <div className="bg-green-900 rounded p-4">
              <h4 className="font-bold text-green-100 mb-2">✓ REAL DATA (NSE)</h4>
              <ul className="text-sm text-green-200 space-y-1">
                <li>✓ data_source: "nse" or "real"</li>
                <li>✓ 20+ strike prices</li>
                <li>✓ Bid/Ask prices present</li>
                <li>✓ Varying OI and oiChg values</li>
                <li>✓ Implied Volatility &gt; 0</li>
                <li>✓ Both positive & negative oiChg</li>
              </ul>
            </div>
            <div className="bg-red-900 rounded p-4">
              <h4 className="font-bold text-red-100 mb-2">✗ FAKE DATA (Estimated)</h4>
              <ul className="text-sm text-red-200 space-y-1">
                <li>✗ data_source: "estimated" or "synthetic"</li>
                <li>✗ 4-8 strikes only</li>
                <li>✗ No bid/ask prices</li>
                <li>✗ Uniform OI values</li>
                <li>✗ Zero or missing IV</li>
                <li>✗ Predictable mathematically derived values</li>
              </ul>
            </div>
          </div>
          <div className="mt-4 p-4 bg-slate-700 rounded">
            <p className="text-sm text-slate-300">
              <strong>Pro Tip:</strong> Open the browser console (F12) and search for "[OI]" to see NSE fetch
              logs. If you see "failed" or "NSE fetch error", data is likely FAKE.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
