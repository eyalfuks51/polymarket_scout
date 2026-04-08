export interface MarketOut {
  condition_id: string
  question: string
  category: string | null
  volume_24h: number
  liquidity: number
  end_date: string
  yes_price: number
  no_price: number
  edge: number | null
}

export interface RecommendationOut {
  id: number
  condition_id: string
  question: string
  side: string
  ai_probability: number
  market_price: number
  edge: number
  confidence: string
  reasoning: string
  composite_score: number | null
  status: string
  created_at: string
}

export interface PositionOut {
  id: number
  condition_id: string
  question: string
  side: string
  entry_price: number
  current_price: number
  shares: number
  size_usd: number
  unrealized_pnl: number
  status: string
  opened_at: string
}

export interface PortfolioOut {
  balance: number
  total_value: number
  unrealized_pnl: number
  realized_pnl: number
  roi: number
  win_rate: number
  open_positions: PositionOut[]
}

export interface SnapshotOut {
  id: number
  balance: number
  unrealized_pnl: number
  realized_pnl: number
  roi: number
  win_rate: number
  open_positions: number
  snapshot_at: string
}

export interface CalibrationBucketOut {
  label: string
  count: number
  avg_predicted: number
  avg_actual: number
  calibration_error: number
}

export interface PerformanceOut {
  win_rate: number
  avg_edge: number
  roi: number
  total_trades: number
  calibration_buckets: CalibrationBucketOut[]
}

export interface BrierScoreOut {
  category: string
  score: number
  count: number
  sufficient: boolean
  avg_predicted: number
  avg_actual: number
  bias: number
}

export interface CalibrationOut {
  total_resolved: number
  sufficient_for_tuning: boolean
  brier_scores: BrierScoreOut[]
  buckets: CalibrationBucketOut[]
}

export interface WhaleTradeOut {
  id: number
  condition_id: string
  question: string
  token_id: string
  side: string
  size_usd: number
  price: number
  detected_at: string
}

export interface AgentUsageOut {
  agent: string
  input_tokens: number
  output_tokens: number
}

export interface RunUsageOut {
  run_id: string
  pipeline: string
  markets_analyzed: number
  logged_at: string
  agents: AgentUsageOut[]
  total_input: number
  total_output: number
}

export interface DailyTotalOut {
  date: string
  input_tokens: number
  output_tokens: number
  runs: number
}

export interface TokenUsageOut {
  runs: RunUsageOut[]
  daily_totals: DailyTotalOut[]
  agent_breakdown: AgentUsageOut[]
}

export interface PaperTradeOut {
  id: number
  condition_id: string
  market_question: string
  side: string
  domain_label: string
  market_price_at_signal: number
  fair_value_phase1: number
  calibrated_prob_phase2: number
  confidence: string
  recommendation: string
  edge: number
  quarter_kelly_stake: number
  resolution_date: string | null
  actual_outcome: string | null
  pnl: number | null
  logged_at: string
  resolved_at: string | null
  status: string  // "open" or "resolved"
}

export interface CalibrationPointOut {
  predicted: number
  actual: number
}

export interface DomainStatsOut {
  domain_label: string
  trade_count: number
  win_rate: number
  avg_edge: number
  brier_score: number | null
}

export interface PaperTradesStatsOut {
  win_rate: number
  total_roi: number
  total_pnl: number
  open_count: number
  per_domain: DomainStatsOut[]
  calibration_scatter: CalibrationPointOut[]
}

export interface WhaleSignalOut {
  condition_id: string
  yes_whale_count: number
  no_whale_count: number
  direction: string | null   // "YES", "NO", or null
  total_volume_usd: number
  aligned: boolean
}
