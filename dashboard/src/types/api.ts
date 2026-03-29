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
