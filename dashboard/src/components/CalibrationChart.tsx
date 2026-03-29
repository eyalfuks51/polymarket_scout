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
import type { CalibrationBucketOut } from '../types/api'

export function CalibrationChart() {
  const { data: performance } = useQuery({
    queryKey: ['performance'],
    queryFn: api.performance,
    refetchInterval: 60_000,
  })

  const calibrationBuckets: CalibrationBucketOut[] =
    performance?.calibration_buckets ?? []

  const totalCount = calibrationBuckets.reduce((sum, b) => sum + b.count, 0)
  const hasData = calibrationBuckets.length > 0 && totalCount >= 5

  if (!hasData) {
    return (
      <div className="text-slate-500 text-sm py-8 text-center">
        Insufficient data — calibration improves as markets resolve
      </div>
    )
  }

  return (
    <div className="h-48">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart>
          <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
          <XAxis
            type="number"
            dataKey="avg_predicted"
            domain={[0, 1]}
            stroke="#94a3b8"
            tick={{ fontSize: 10 }}
            label={{ value: 'Predicted', position: 'insideBottom', offset: -2, fill: '#94a3b8', fontSize: 10 }}
          />
          <YAxis
            type="number"
            dataKey="avg_actual"
            domain={[0, 1]}
            stroke="#94a3b8"
            tick={{ fontSize: 10 }}
            label={{ value: 'Actual', angle: -90, position: 'insideLeft', fill: '#94a3b8', fontSize: 10 }}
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
            segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]}
            stroke="#334155"
            strokeDasharray="4 4"
          />
          <Scatter data={calibrationBuckets} fill="#60a5fa" />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
