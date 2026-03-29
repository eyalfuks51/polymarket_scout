import { useQuery } from '@tanstack/react-query'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts'
import { api } from '../api/client'

function formatDate(dateStr: string): string {
  const d = new Date(dateStr)
  return `${d.getMonth() + 1}/${d.getDate()}`
}

export function PnlChart() {
  const { data: snapshots } = useQuery({
    queryKey: ['portfolioHistory'],
    queryFn: api.portfolioHistory,
    refetchInterval: 60_000,
  })

  if (!snapshots || snapshots.length === 0) {
    return (
      <div className="text-slate-500 text-sm py-8 text-center">
        No portfolio history yet — run a scan to start tracking
      </div>
    )
  }

  return (
    <div className="h-48">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={snapshots}>
          <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
          <XAxis
            dataKey="snapshot_at"
            stroke="#94a3b8"
            tick={{ fontSize: 10 }}
            tickFormatter={formatDate}
          />
          <YAxis stroke="#94a3b8" tick={{ fontSize: 10 }} unit="%" />
          <Tooltip
            contentStyle={{
              background: '#1e293b',
              border: '1px solid #334155',
              color: '#f8fafc',
            }}
          />
          <Line
            type="monotone"
            dataKey="roi"
            stroke="#60a5fa"
            dot={false}
            strokeWidth={2}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
