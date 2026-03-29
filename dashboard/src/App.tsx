import { useQuery } from '@tanstack/react-query'
import { api } from './api/client'
import { fmt } from './lib/format'
import { StatCard } from './components/StatCard'
import type { ValueColor } from './components/StatCard'

function App() {
  const { data: portfolio, isLoading } = useQuery({
    queryKey: ['portfolio'],
    queryFn: api.portfolio,
  })

  const balance = isLoading || !portfolio ? '--' : fmt.compact(portfolio.balance)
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
          <button
            disabled
            className="px-4 py-2 bg-blue-500 text-white text-sm font-mono rounded opacity-50 cursor-not-allowed"
          >
            Scan
          </button>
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

        {/* Row 3: Charts placeholder */}
        <div className="grid grid-cols-2 gap-3">
          <div className="bg-slate-800 border border-slate-700 rounded p-3">
            <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
              P&L Over Time
            </div>
            <div className="text-slate-500 text-sm py-8 text-center">Chart placeholder</div>
          </div>
          <div className="bg-slate-800 border border-slate-700 rounded p-3">
            <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
              AI Calibration
            </div>
            <div className="text-slate-500 text-sm py-8 text-center">Chart placeholder</div>
          </div>
        </div>

        {/* Row 4: Recommendations placeholder */}
        <div className="bg-slate-800 border border-slate-700 rounded p-3">
          <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
            Active Recommendations
          </div>
          <div className="text-slate-500 text-sm py-8 text-center">Panel placeholder</div>
        </div>

        {/* Row 5: Markets table placeholder */}
        <div className="bg-slate-800 border border-slate-700 rounded p-3">
          <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
            Scanned Markets
          </div>
          <div className="text-slate-500 text-sm py-8 text-center">Panel placeholder</div>
        </div>

        {/* Row 6: Whale Activity + Open Positions */}
        <div className="grid grid-cols-2 gap-3">
          <div className="bg-slate-800 border border-slate-700 rounded p-3">
            <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
              Whale Activity
            </div>
            <div className="text-slate-500 text-sm py-8 text-center">Panel placeholder</div>
          </div>
          <div className="bg-slate-800 border border-slate-700 rounded p-3">
            <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
              Open Positions
            </div>
            <div className="text-slate-500 text-sm py-8 text-center">Panel placeholder</div>
          </div>
        </div>

      </div>
    </div>
  )
}

export default App
