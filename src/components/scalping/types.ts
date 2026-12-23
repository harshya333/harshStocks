// Types for the Scalping Dashboard (mirrors ml_pipeline/scalp_engine.py responses)

export interface ScalpMarket {
  live: boolean; freshness: 'LIVE' | 'STALE';
  spot: number | null; prev_close: number | null; chg_pct: number | null; chg_pts: number | null;
  day_open: number | null; day_high: number | null; day_low: number | null;
  exchange_time: string | null; age_sec: number | null;
  vix: number | null; vix_chg_pct: number | null; vix_live: boolean;
  future_ltp: number | null; future_live: boolean; basis: number | null; note?: string;
}

export interface ScalpMomentum {
  available: boolean; reason?: string; fresh?: boolean; bars?: number; source?: string; last_bar?: string;
  bar_lag_min?: number; price?: number; from_open_pts?: number; ret_1m_pts?: number | null; ret_5m_pts?: number | null;
  ret_15m_pts?: number | null; ret_30m_pts?: number | null; ret_5m_atr?: number; ret_15m_atr?: number;
  atr_1m_pts?: number; ema9_1m?: number; ema21_1m?: number; consecutive_1m_closes?: number;
  realised_vol_30m_pct?: number | null; day_range_pts?: number; pos_in_day_range_pct?: number | null;
  fut_vwap?: number; fut_vs_vwap_pts?: number; summary?: string; note?: string;
}

export interface BoardRow {
  token: string; symbol: string; expiry: string; strike: number; type: 'CE' | 'PE'; moneyness: number;
  ltp: number | null; bid: number | null; ask: number | null; spread: number | null; spread_pct: number | null;
  oi: number | null; volume: number | null; chg_pct: number | null; age_sec: number | null; live: boolean;
  iv_pct?: number; delta?: number; gamma?: number; theta_day?: number; vega?: number;
  liquidity?: 'TIGHT' | 'OK' | 'WIDE'; breakeven_exit_bid?: number;
}

export interface ExpiryInfo {
  expiry: string; dte_days: number; is_expiry_day: boolean; forward: number | null; forward_source: string;
}

export interface ScalpBoard {
  available: boolean; reason?: string; spot?: number; atm?: number;
  expiries: ExpiryInfo[]; rows: BoardRow[]; iv_convention?: string; liquidity_note?: string;
}

export interface ValidationGate { stage: number; name: string; rule: string }

export interface ScalpStrategy {
  active_strategy: string[] | null; stage?: number; stage_name?: string; message?: string;
  gates: ValidationGate[];
  research_data?: { real_1min_option_candles?: number; from?: string; to?: string; error?: string };
  research?: ScalpResearch | null;
}

export interface ScalpResearchRow {
  id: string; title: string; n: number | null; exp_pts: number | null; rs_per_lot: number | null; pf: number | null;
  win_pct: number | null; pess_exp_pts: number | null; p: number | null; model_n: number | null; model_exp_pts: number | null;
  passed: boolean; status: 'PASS' | 'FAIL' | 'NOT PROVEN'; failed_checks: string[];
}

export interface ScalpResearchBlock {
  label: string; generated_at: string; days: [string, string] | null; n_days: number;
  random_baseline_exp_pts: number | null; passed: string[]; rows: ScalpResearchRow[];
}

export interface ScalpResearch { blocks: ScalpResearchBlock[]; passed: string[]; n_tested: number; doc: string }

export interface ScalpTrade {
  id: number; source: 'MANUAL' | 'STRATEGY'; strategy: string | null; symbol: string; token: string;
  expiry: string; strike: number; side: 'CE' | 'PE'; lots: number; qty: number;
  opened_at: string; entry_price: number; entry_bid: number; entry_ask: number; entry_spot: number | null;
  target_price: number | null; stop_price: number | null; note: string | null; status: 'OPEN' | 'CLOSED';
  closed_at: string | null; exit_price: number | null; exit_reason: string | null;
  last_bid: number | null; last_seen: string | null; max_bid: number | null; min_bid: number | null;
  costs_rs: number | null; gross_rs: number | null; net_rs: number | null; net_pts: number | null;
  // open-position extras
  bid_now?: number | null; ask_now?: number | null; quote_live?: boolean; quote_age_sec?: number | null;
  unrealized_gross_rs?: number; unrealized_net_rs?: number; unrealized_pts?: number;
}

export interface ScalpOverview {
  server_time: string; scope: string;
  stream: { connected?: boolean; seconds_since_last_message?: number | null; market_window?: boolean; reconnects?: number };
  market: ScalpMarket; momentum: ScalpMomentum; board: ScalpBoard; strategy: ScalpStrategy;
  opportunities: { status: 'NO_DATA' | 'NO_OPPORTUNITY' | 'OPPORTUNITY'; items: unknown[]; reason: string };
  positions: ScalpTrade[];
  pnl_today: { realized_rs: number; unrealized_rs: number; total_rs: number };
  config: { lot: number; entry_window: [string, string]; force_exit: string; max_open_positions: number; max_lots: number; max_tick_age_sec: number };
}

export interface ScalpMetrics {
  n: number; wins?: number; win_pct?: number; net_rs?: number; gross_rs?: number; costs_rs?: number; net_rs_current_charges?: number | null;
  avg_net_rs?: number; avg_net_pts?: number; avg_win_rs?: number | null; avg_loss_rs?: number | null;
  profit_factor?: number | null; max_drawdown_rs?: number; best_rs?: number; worst_rs?: number;
  avg_hold_min?: number | null; avg_mfe_pts?: number; avg_mae_pts?: number;
  by_side?: Record<string, { n: number; net_rs: number }>; equity_rs?: number[];
}

export interface ScalpAnalytics {
  strategy: ScalpMetrics; manual: ScalpMetrics; today_realized_rs: number;
  validation: { strategy_paper_trades: number; required: number; gate: string; note: string };
}
