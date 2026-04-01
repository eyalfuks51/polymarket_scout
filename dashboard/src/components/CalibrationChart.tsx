import { useQuery } from '@tanstack/react-query'
import {
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
} from 'recharts'
import { api } from '../api/client'
import type { CalibrationBucketOut, BrierScoreOut } from '../types/api'

const CATEGORY_COLORS: Record<string, string> = {
  sports: '#f97316',
  politics: '#3b82f6',
  crypto: '#a855f7',
  geopolitics: '#ef4444',
  culture: '#22c55e',
  science: '#06b6d4',
  other: '#94a3b8',
}

function BrierScoreBar({ brier }: { brier: BrierScoreOut }) {
  const color = CATEGORY_COLORS[brier.category] ?? CATEGORY_COLORS.other
  // Brier score 0 = perfect, 0.25 = coin flip. Map to a 0-100% bar width.
  const pct = Math.min(brier.score / 0.25, 1.0) * 100
  const biasLabel =
    brier.bias > 0.02 ? 'over' : brier.bias < -0.02 ? 'under' : 'calibrated'

  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-16 text-right text-slate-400 capitalize truncate">
        {brier.category}
      </span>
      <div className="flex-1 h-3 bg-slate-700 rounded overflow-hidden">
        {brier.sufficient ? (
          <div
            className="h-full rounded"
            style={{ width: `${pct}%`, backgroundColor: color }}
          />
        ) : (
          <div className="h-full w-full bg-slate-600/30 flex items-center justify-center text-[9px] text-slate-500">
            n={brier.count}, need 5
          </div>
        )}
      </div>
      <span className="w-12 text-right font-mono" style={{ color }}>
        {brier.sufficient ? brier.score.toFixed(3) : '—'}
      </span>
      <span className="w-14 text-slate-500">
        {brier.sufficient ? `${biasLabel} (${brier.count})` : ''}
      </span>
    </div>
  )
}

export function CalibrationChart() {
  const { data: performance } = useQuery({
    queryKey: ['performance'],
    queryFn: api.performance,
    refetchInterval: 60_000,
  })

  const { data: calibration } = useQuery({
    queryKey: ['calibration'],
    queryFn: api.calibration,
    refetchInterval: 60_000,
  })

  const calibrationBuckets: CalibrationBucketOut[] =
    performance?.calibration_buckets ?? []
  const brierScores: BrierScoreOut[] = calibration?.brier_scores ?? []

  const totalCount = calibrationBuckets.reduce((sum, b) => sum + b.count, 0)
  const hasScatter = calibrationBuckets.length > 0 && totalCount >= 5
  const hasBrier = brierScores.length > 0

  if (!hasScatter && !hasBrier) {
    return (
      <div className="text-slate-500 text-sm py-8 text-center">
        Insufficient data — calibration improves as markets resolve
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {/* Brier scores by category */}
      {hasBrier && (
        <div className="space-y-1">
          <div className="text-[10px] text-slate-500 uppercase tracking-wider">
            Brier Score by Category (lower = better, 0.25 = coin flip)
          </div>
          {brierScores.map((b) => (
            <BrierScoreBar key={b.category} brier={b} />
          ))}
        </div>
      )}

      {/* Reliability diagram scatter */}
      {hasScatter && (
        <div className="h-36">
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart>
              <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
              <XAxis
                type="number"
                dataKey="avg_predicted"
                domain={[0, 1]}
                stroke="#94a3b8"
                tick={{ fontSize: 10 }}
                label={{
                  value: 'Predicted',
                  position: 'insideBottom',
                  offset: -2,
                  fill: '#94a3b8',
                  fontSize: 10,
                }}
              />
              <YAxis
                type="number"
                dataKey="avg_actual"
                domain={[0, 1]}
                stroke="#94a3b8"
                tick={{ fontSize: 10 }}
                label={{
                  value: 'Actual',
                  angle: -90,
                  position: 'insideLeft',
                  fill: '#94a3b8',
                  fontSize: 10,
                }}
              />
              <Tooltip
                contentStyle={{
                  background: '#1e293b',
                  border: '1px solid #334155',
                  color: '#f8fafc',
                }}
                formatter={(value) => {
                  if (typeof value !== 'number') return String(value)
                  return `${(value * 100).toFixed(1)}%`
                }}
              />
              <ReferenceLine
                segment={[
                  { x: 0, y: 0 },
                  { x: 1, y: 1 },
                ]}
                stroke="#334155"
                strokeDasharray="4 4"
              />
              <Scatter data={calibrationBuckets} fill="#60a5fa" />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}
