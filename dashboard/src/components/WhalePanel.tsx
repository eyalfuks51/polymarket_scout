import type { ReactElement } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { fmt } from '../lib/format'
import { Badge } from './Badge'

function shortDate(iso: string): string {
  const d = new Date(iso)
  const now = new Date()
  const diffMs = now.getTime() - d.getTime()
  const diffMin = Math.floor(diffMs / 60_000)
  if (diffMin < 60) return `${diffMin}m ago`
  const diffHr = Math.floor(diffMin / 60)
  if (diffHr < 24) return `${diffHr}h ago`
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

export function WhalePanel() {
  const { data: whales, isLoading: whalesLoading } = useQuery({
    queryKey: ['whales'],
    queryFn: api.whales,
    refetchInterval: 60_000,
  })

  const { data: recommendations } = useQuery({
    queryKey: ['recommendations'],
    queryFn: api.recommendations,
    refetchInterval: 60_000,
  })

  const activeRecs = recommendations?.filter((r) => r.status === 'active') ?? []

  const displayWhales = whales?.slice(0, 20) ?? []

  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3">
      <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
        Whale Activity
      </div>

      {whalesLoading && (
        <div className="text-slate-500 text-xs py-8 text-center">Loading whale trades...</div>
      )}

      {!whalesLoading && displayWhales.length === 0 && (
        <div className="text-slate-500 text-xs py-8 text-center">No whale trades detected</div>
      )}

      {!whalesLoading && displayWhales.length > 0 && (
        <div className="space-y-0.5">
          {displayWhales.map((whale) => {
            const matchingRec = activeRecs.find(
              (r) => r.condition_id === whale.condition_id,
            )

            let alignmentBadge: ReactElement
            if (!matchingRec) {
              alignmentBadge = <Badge variant="gray">NO REC</Badge>
            } else if (whale.side === matchingRec.side) {
              alignmentBadge = <Badge variant="green">ALIGNED</Badge>
            } else {
              alignmentBadge = <Badge variant="red">OPPOSED</Badge>
            }

            return (
              <div
                key={whale.id}
                className="flex items-center gap-1.5 py-1 px-1.5 text-xs rounded hover:bg-slate-700/30"
              >
                {/* Question */}
                <span className="flex-1 text-slate-300 truncate min-w-0">
                  {whale.question.length > 40
                    ? whale.question.slice(0, 40) + '…'
                    : whale.question}
                </span>

                {/* Side badge */}
                <Badge variant={whale.side === 'YES' ? 'blue' : 'red'}>
                  {whale.side}
                </Badge>

                {/* Size */}
                <span className="font-mono text-slate-200 whitespace-nowrap">
                  {fmt.compact(whale.size_usd)}
                </span>

                {/* Price */}
                <span className="font-mono text-slate-400 whitespace-nowrap">
                  {fmt.price(whale.price)}
                </span>

                {/* Time */}
                <span className="font-mono text-slate-500 whitespace-nowrap">
                  {shortDate(whale.detected_at)}
                </span>

                {/* Alignment badge */}
                {alignmentBadge}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
