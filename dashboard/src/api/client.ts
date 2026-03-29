import type {
  MarketOut,
  RecommendationOut,
  PortfolioOut,
  SnapshotOut,
  PerformanceOut,
  WhaleTradeOut,
} from '../types/api'

const BASE = '/api'

export const api = {
  markets: (): Promise<MarketOut[]> =>
    fetch(`${BASE}/markets`).then((r) => r.json()),

  recommendations: (): Promise<RecommendationOut[]> =>
    fetch(`${BASE}/recommendations`).then((r) => r.json()),

  portfolio: (): Promise<PortfolioOut> =>
    fetch(`${BASE}/portfolio`).then((r) => r.json()),

  portfolioHistory: (): Promise<SnapshotOut[]> =>
    fetch(`${BASE}/portfolio/history`).then((r) => r.json()),

  performance: (): Promise<PerformanceOut> =>
    fetch(`${BASE}/performance`).then((r) => r.json()),

  whales: (): Promise<WhaleTradeOut[]> =>
    fetch(`${BASE}/whales`).then((r) => r.json()),

  scan: (): Promise<{ run_id: string; status: string }> =>
    fetch(`${BASE}/scan`, { method: 'POST' }).then((r) => r.json()),

  scanStatus: (runId: string): Promise<{ run_id: string; status: string }> =>
    fetch(`${BASE}/scan/${runId}/status`).then((r) => r.json()),
}
