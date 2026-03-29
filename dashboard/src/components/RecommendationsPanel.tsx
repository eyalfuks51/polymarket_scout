import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { fmt } from '../lib/format'
import { Badge, ConfidenceBadge, StatusBadge } from './Badge'

export function RecommendationsPanel() {
  const { data: recommendations, isLoading } = useQuery({
    queryKey: ['recommendations'],
    queryFn: api.recommendations,
    refetchInterval: 60_000,
  })

  const [expandedId, setExpandedId] = useState<number | null>(null)

  const sorted = recommendations
    ? [...recommendations].sort(
        (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
      )
    : []

  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3">
      <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
        Active Recommendations
      </div>

      {isLoading && (
        <div className="text-slate-500 text-sm py-8 text-center">Loading recommendations...</div>
      )}

      {!isLoading && sorted.length === 0 && (
        <div className="text-slate-500 text-sm py-8 text-center">
          No recommendations yet — run a scan to generate
        </div>
      )}

      {!isLoading && sorted.length > 0 && (
        <div className="space-y-1">
          {sorted.map((rec) => {
            const isExpanded = expandedId === rec.id
            const isResolved =
              rec.status === 'resolved_win' || rec.status === 'resolved_loss'

            return (
              <div key={rec.id}>
                <div
                  className="flex items-center gap-2 py-1.5 px-2 rounded cursor-pointer hover:bg-slate-700/50 transition-colors"
                  onClick={() => setExpandedId(isExpanded ? null : rec.id)}
                >
                  {/* Question */}
                  <span className="flex-1 text-sm text-slate-200 truncate min-w-0">
                    {rec.question.length > 50
                      ? rec.question.slice(0, 50) + '…'
                      : rec.question}
                  </span>

                  {/* Side badge */}
                  <Badge variant={rec.side === 'YES' ? 'blue' : 'red'}>
                    {rec.side}
                  </Badge>

                  {/* Confidence badge */}
                  <ConfidenceBadge confidence={rec.confidence} />

                  {/* Edge */}
                  <span className="font-mono text-xs text-slate-300">
                    {fmt.pct(rec.edge)}
                  </span>

                  {/* Composite score */}
                  <span className="font-mono text-xs text-slate-400">
                    {rec.composite_score != null
                      ? rec.composite_score.toFixed(2)
                      : '—'}
                  </span>

                  {/* Status or resolved outcome */}
                  {isResolved ? (
                    <Badge variant={rec.status === 'resolved_win' ? 'green' : 'red'}>
                      {rec.status === 'resolved_win' ? 'WIN' : 'LOSS'}
                    </Badge>
                  ) : (
                    <StatusBadge status={rec.status} />
                  )}

                  {/* Expand indicator */}
                  <span className="text-slate-600 text-xs ml-1">{isExpanded ? '▲' : '▼'}</span>
                </div>

                {/* Expandable reasoning */}
                {isExpanded && (
                  <div className="text-xs text-slate-400 mt-1 pl-4 pb-2 border-l border-slate-600 ml-2 leading-relaxed">
                    {rec.reasoning}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
