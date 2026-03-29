import { fmt } from '../lib/format'
import { Badge } from './Badge'
import type { PositionOut } from '../types/api'

interface PortfolioPanelProps {
  positions: PositionOut[]
}

export function PortfolioPanel({ positions }: PortfolioPanelProps) {
  const openPositions = positions.filter((p) => p.status === 'open')

  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3">
      <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
        Open Positions
      </div>

      {openPositions.length === 0 && (
        <div className="text-slate-500 text-xs py-8 text-center">No open positions</div>
      )}

      {openPositions.length > 0 && (
        <div className="space-y-0.5">
          {openPositions.map((pos) => {
            const pnlColor =
              pos.unrealized_pnl >= 0 ? 'text-green-400' : 'text-red-400'

            return (
              <div
                key={pos.id}
                className="flex items-center gap-1.5 py-1 px-1.5 text-xs rounded hover:bg-slate-700/30"
              >
                {/* Question */}
                <span className="flex-1 text-slate-300 truncate min-w-0">
                  {pos.question.length > 40
                    ? pos.question.slice(0, 40) + '…'
                    : pos.question}
                </span>

                {/* Side badge */}
                <Badge variant={pos.side === 'YES' ? 'blue' : 'red'}>
                  {pos.side}
                </Badge>

                {/* Entry price */}
                <span className="font-mono text-slate-400 whitespace-nowrap">
                  {fmt.price(pos.entry_price)}
                </span>

                {/* Current price */}
                <span className="font-mono text-slate-200 whitespace-nowrap">
                  {fmt.price(pos.current_price)}
                </span>

                {/* Unrealized P&L */}
                <span className={`font-mono whitespace-nowrap ${pnlColor}`}>
                  {fmt.usd(pos.unrealized_pnl)}
                </span>

                {/* Size */}
                <span className="font-mono text-slate-400 whitespace-nowrap">
                  {fmt.compact(pos.size_usd)}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
