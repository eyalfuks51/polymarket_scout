import type {
  MarketOut,
  RecommendationOut,
  PortfolioOut,
  SnapshotOut,
  PerformanceOut,
  CalibrationOut,
  WhaleTradeOut,
  TokenUsageOut,
  PaperTradeOut,
  PaperTradesStatsOut,
  WhaleSignalOut,
} from '../types/api'

const BASE = '/api'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function checkOk(response: Response): Promise<Response> {
  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      // body not JSON — use status text
    }
    throw new ApiError(response.status, detail)
  }
  return response
}

export const api = {
  markets: (): Promise<MarketOut[]> =>
    fetch(`${BASE}/markets`).then(checkOk).then((r) => r.json()),

  recommendations: (): Promise<RecommendationOut[]> =>
    fetch(`${BASE}/recommendations`).then(checkOk).then((r) => r.json()),

  portfolio: (): Promise<PortfolioOut> =>
    fetch(`${BASE}/portfolio`).then(checkOk).then((r) => r.json()),

  portfolioHistory: (): Promise<SnapshotOut[]> =>
    fetch(`${BASE}/portfolio/history`).then(checkOk).then((r) => r.json()),

  performance: (): Promise<PerformanceOut> =>
    fetch(`${BASE}/performance`).then(checkOk).then((r) => r.json()),

  calibration: (): Promise<CalibrationOut> =>
    fetch(`${BASE}/calibration`).then(checkOk).then((r) => r.json()),

  whales: (): Promise<WhaleTradeOut[]> =>
    fetch(`${BASE}/whales`).then(checkOk).then((r) => r.json()),

  scan: (): Promise<{ run_id: string; status: string }> =>
    fetch(`${BASE}/scan`, { method: 'POST' }).then(checkOk).then((r) => r.json()),

  scanStatus: (runId: string): Promise<{ run_id: string; status: string }> =>
    fetch(`${BASE}/scan/${runId}/status`).then(checkOk).then((r) => r.json()),

  tokenUsage: (days: number = 7): Promise<TokenUsageOut> =>
    fetch(`${BASE}/token-usage?days=${days}`).then(checkOk).then((r) => r.json()),

  paperTrades: (params?: { domain?: string; status?: string }): Promise<PaperTradeOut[]> => {
    const qs = new URLSearchParams()
    if (params?.domain) qs.set('domain', params.domain)
    if (params?.status) qs.set('status', params.status)
    const query = qs.toString() ? `?${qs.toString()}` : ''
    return fetch(`${BASE}/paper-trades${query}`).then(checkOk).then((r) => r.json())
  },

  paperTradesStats: (): Promise<PaperTradesStatsOut> =>
    fetch(`${BASE}/paper-trades/stats`).then(checkOk).then((r) => r.json()),

  paperTradeWhaleSignals: (): Promise<WhaleSignalOut[]> =>
    fetch(`${BASE}/paper-trades/whale-signals`).then(checkOk).then((r) => r.json()),
}
