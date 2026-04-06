import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts'
import { api } from '../api/client'

function fmtTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`
  return String(n)
}

const PERIOD_OPTIONS = [
  { label: '7d', days: 7 },
  { label: '14d', days: 14 },
  { label: '30d', days: 30 },
]

export function TokenUsagePanel() {
  const [days, setDays] = useState(7)

  const { data, isLoading } = useQuery({
    queryKey: ['token-usage', days],
    queryFn: () => api.tokenUsage(days),
    refetchInterval: 60_000,
    staleTime: 60_000,
  })

  const totalTokens =
    (data?.agent_breakdown ?? []).reduce(
      (sum, a) => sum + a.input_tokens + a.output_tokens,
      0,
    )
  const totalRuns = (data?.daily_totals ?? []).reduce((sum, d) => sum + d.runs, 0)
  const avgPerRun = totalRuns > 0 ? Math.round(totalTokens / totalRuns) : 0

  const chartData = (data?.daily_totals ?? []).map((d) => ({
    date: d.date.slice(5), // "04-06" from "2026-04-06"
    Input: d.input_tokens,
    Output: d.output_tokens,
  }))

  const agentTotal = (data?.agent_breakdown ?? []).reduce(
    (sum, a) => sum + a.input_tokens + a.output_tokens,
    0,
  )

  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3">
      {/* Header row */}
      <div className="flex items-center justify-between mb-3">
        <div className="text-xs text-slate-400 uppercase tracking-wide">
          Token Usage
        </div>
        <div className="flex gap-1">
          {PERIOD_OPTIONS.map((opt) => (
            <button
              key={opt.days}
              onClick={() => setDays(opt.days)}
              className={`px-2 py-0.5 text-xs rounded ${
                days === opt.days
                  ? 'bg-blue-600 text-white'
                  : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {isLoading && (
        <div className="text-slate-500 text-xs py-8 text-center">
          Loading token usage...
        </div>
      )}

      {!isLoading && totalRuns === 0 && (
        <div className="text-slate-500 text-xs py-8 text-center">
          No usage data yet — run a scan to start tracking
        </div>
      )}

      {!isLoading && totalRuns > 0 && (
        <>
          {/* Summary stat cards */}
          <div className="grid grid-cols-3 gap-2 mb-4">
            <div className="bg-slate-700/50 rounded p-2">
              <div className="text-xs text-slate-400">Total Tokens</div>
              <div className="text-sm font-mono text-slate-100 mt-0.5">
                {fmtTokens(totalTokens)}
              </div>
            </div>
            <div className="bg-slate-700/50 rounded p-2">
              <div className="text-xs text-slate-400">Runs</div>
              <div className="text-sm font-mono text-slate-100 mt-0.5">
                {totalRuns}
              </div>
            </div>
            <div className="bg-slate-700/50 rounded p-2">
              <div className="text-xs text-slate-400">Avg / Run</div>
              <div className="text-sm font-mono text-slate-100 mt-0.5">
                {fmtTokens(avgPerRun)}
              </div>
            </div>
          </div>

          {/* Daily bar chart */}
          <div className="mb-4">
            <ResponsiveContainer width="100%" height={140}>
              <BarChart data={chartData} margin={{ top: 0, right: 0, bottom: 0, left: 0 }}>
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 10, fill: '#94a3b8' }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  tickFormatter={fmtTokens}
                  tick={{ fontSize: 10, fill: '#94a3b8' }}
                  axisLine={false}
                  tickLine={false}
                  width={40}
                />
                <Tooltip
                  formatter={(value) => fmtTokens(typeof value === 'number' ? value : 0)}
                  contentStyle={{
                    backgroundColor: '#1e293b',
                    border: '1px solid #334155',
                    borderRadius: '4px',
                    fontSize: '11px',
                  }}
                />
                <Legend
                  wrapperStyle={{ fontSize: '10px', color: '#94a3b8' }}
                />
                <Bar dataKey="Input" stackId="a" fill="#60a5fa" radius={[0, 0, 0, 0]} />
                <Bar dataKey="Output" stackId="a" fill="#34d399" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Agent breakdown table */}
          <div className="space-y-1">
            {(data?.agent_breakdown ?? []).map((a) => {
              const total = a.input_tokens + a.output_tokens
              const pct = agentTotal > 0 ? (total / agentTotal) * 100 : 0
              return (
                <div key={a.agent} className="flex items-center gap-2 text-xs">
                  <span className="w-20 text-slate-400 font-mono capitalize">
                    {a.agent}
                  </span>
                  <div className="flex-1 bg-slate-700 rounded-full h-1.5">
                    <div
                      className="bg-blue-500 h-1.5 rounded-full"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <span className="w-12 text-right font-mono text-slate-300">
                    {fmtTokens(total)}
                  </span>
                  <span className="w-8 text-right font-mono text-slate-500">
                    {pct.toFixed(0)}%
                  </span>
                </div>
              )
            })}
          </div>
        </>
      )}
    </div>
  )
}
