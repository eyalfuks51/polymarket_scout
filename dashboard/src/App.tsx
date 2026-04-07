import { useQuery } from '@tanstack/react-query'
import { api } from './api/client'
import { fmt } from './lib/format'
import { StatCard } from './components/StatCard'
import type { ValueColor } from './components/StatCard'
import { PnlChart } from './components/PnlChart'
import { CalibrationChart } from './components/CalibrationChart'
import { ScanButton } from './components/ScanButton'
import { MarketsTable } from './components/MarketsTable'
import { RecommendationsPanel } from './components/RecommendationsPanel'
import { WhalePanel } from './components/WhalePanel'
import { PortfolioPanel } from './components/PortfolioPanel'
import { TokenUsagePanel } from './components/TokenUsagePanel'
import { PaperTradesPanel } from './components/PaperTradesPanel'

function App() {
  const { data: portfolio, isLoading } = useQuery({
    queryKey: ['portfolio'],
    queryFn: api.portfolio,
  })

  const balance = isLoading || !portfolio ? '--' : fmt.compact(portfolio.total_value)
  const unrealizedPnl = isLoading || !portfolio ? '--' : fmt.usd(portfolio.unrealized_pnl)
  const realizedPnl = isLoading || !portfolio ? '--' : fmt.usd(portfolio.realized_pnl)
  const roi = isLoading || !portfolio ? '--' : fmt.pct(portfolio.roi)
  const winRate = isLoading || !portfolio ? '--' : fmt.pct(portfolio.win_rate)

  const pnlColor = (n: number | undefined): ValueColor => {
    if (n === undefined) return 'neutral'
    return n >= 0 ? 'green' : 'red'
  }

  return (
    <div className="min-h-screen bg-slate-900 text-slate-50">
      <div className="max-w-screen-2xl mx-auto p-4 space-y-4">

        {/* Row 1: Header */}
        <div className="flex items-center justify-between">
          <span className="text-lg font-bold text-blue-400 font-mono tracking-widest">
            POLYMARKET SCOUT
          </span>
          <ScanButton />
        </div>

        {/* Row 2: Portfolio Stat Cards */}
        <div className="grid grid-cols-5 gap-3">
          <StatCard label="Balance" value={balance} valueColor="neutral" />
          <StatCard
            label="Unrealized P&L"
            value={unrealizedPnl}
            valueColor={pnlColor(portfolio?.unrealized_pnl)}
          />
          <StatCard
            label="Realized P&L"
            value={realizedPnl}
            valueColor={pnlColor(portfolio?.realized_pnl)}
          />
          <StatCard
            label="ROI"
            value={roi}
            valueColor={pnlColor(portfolio?.roi)}
          />
          <StatCard label="Win Rate" value={winRate} valueColor="neutral" />
        </div>

        {/* Row 3: Charts (Plan 03) */}
        <div className="grid grid-cols-2 gap-3">
          <div className="bg-slate-800 border border-slate-700 rounded p-3">
            <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
              P&L Over Time
            </div>
            <PnlChart />
          </div>
          <div className="bg-slate-800 border border-slate-700 rounded p-3">
            <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
              AI Calibration
            </div>
            <CalibrationChart />
          </div>
        </div>

        {/* Row 4: Recommendations */}
        <RecommendationsPanel />

        {/* Row 5: Markets table */}
        <MarketsTable />

        {/* Row 6: Whale Activity + Open Positions */}
        <div className="grid grid-cols-2 gap-3">
          <WhalePanel />
          <PortfolioPanel positions={portfolio?.open_positions ?? []} />
        </div>

        {/* Row 7: Token Usage */}
        <TokenUsagePanel />

        {/* Row 8: V2.0 Paper Trades */}
        <PaperTradesPanel />

      </div>
    </div>
  )
}

export default App
