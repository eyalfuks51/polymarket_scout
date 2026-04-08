import { useState } from 'react'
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
import { fmt } from '../lib/format'
import { StatCard } from './StatCard'
import type { PaperTradeOut, DomainStatsOut, WhaleSignalOut } from '../types/api'

function TradeRow({ trade, whale }: { trade: PaperTradeOut; whale?: WhaleSignalOut }) {
  const pnlColor =
    trade.pnl === null
      ? 'text-slate-400'
      : trade.pnl >= 0
      ? 'text-green-400'
      : 'text-red-400'
  return (
    <tr className="border-b border-slate-700/50 hover:bg-slate-700/30">
      <td
        className="py-1 pr-3 max-w-[200px] truncate text-slate-300"
        title={trade.market_question}
      >
        {trade.market_question}
      </td>
      <td className="py-1 pr-3 text-slate-400">{trade.domain_label}</td>
      <td className="py-1 pr-3 text-right font-mono">{trade.side}</td>
      <td className="py-1 pr-3 text-right font-mono text-blue-400">{fmt.pct(trade.edge)}</td>
      <td className="py-1 pr-3 text-right font-mono">{fmt.pct(trade.market_price_at_signal)}</td>
      <td className="py-1 pr-3 text-right font-mono">{fmt.pct(trade.calibrated_prob_phase2)}</td>
      <td className={`py-1 pr-3 text-right font-mono ${pnlColor}`}>
        {trade.pnl !== null ? fmt.usd(trade.pnl) : '—'}
      </td>
      <td className="py-1 pr-3 text-right">
        <span
          className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${
            trade.status === 'open'
              ? 'bg-blue-500/20 text-blue-400'
              : 'bg-slate-600/50 text-slate-400'
          }`}
        >
          {trade.status}
        </span>
      </td>
      <td className="py-1 text-right">
        {trade.status === 'open' && whale ? (
          <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${
            whale.direction === 'YES'
              ? 'bg-green-500/20 text-green-400'
              : whale.direction === 'NO'
              ? 'bg-red-500/20 text-red-400'
              : 'bg-slate-600/50 text-slate-400'
          }`}>
            {whale.direction ?? '—'} {whale.aligned ? `${Math.max(whale.yes_whale_count, whale.no_whale_count)}w` : ''}
          </span>
        ) : (
          <span className="text-slate-600">—</span>
        )}
      </td>
    </tr>
  )
}

function DomainRow({ domain }: { domain: DomainStatsOut }) {
  return (
    <tr className="border-b border-slate-700/50">
      <td className="py-1 pr-2 text-slate-300 truncate max-w-[140px]">{domain.domain_label}</td>
      <td className="py-1 pr-2 text-right font-mono text-slate-400">{domain.trade_count}</td>
      <td className="py-1 pr-2 text-right font-mono">{fmt.pct(domain.win_rate)}</td>
      <td className="py-1 pr-2 text-right font-mono text-blue-400">{fmt.pct(domain.avg_edge)}</td>
      <td className="py-1 text-right font-mono text-slate-400">
        {domain.brier_score !== null ? domain.brier_score.toFixed(3) : '—'}
      </td>
    </tr>
  )
}

export function PaperTradesPanel() {
  const [domainFilter, setDomainFilter] = useState<string>('all')
  const [statusFilter, setStatusFilter] = useState<string>('all')

  // Stats query — always unfiltered (KPIs + domain table + scatter are global)
  const { data: stats } = useQuery({
    queryKey: ['paperTradesStats'],
    queryFn: api.paperTradesStats,
    refetchInterval: 60_000,
  })

  // Trades query — filtered by dropdown selections
  const tradeParams = {
    domain: domainFilter !== 'all' ? domainFilter : undefined,
    status: statusFilter !== 'all' ? statusFilter : undefined,
  }
  const { data: trades = [] } = useQuery({
    queryKey: ['paperTrades', domainFilter, statusFilter],
    queryFn: () => api.paperTrades(tradeParams),
    refetchInterval: 60_000,
  })

  // Whale signals query — 2-min refresh (whale signals change slowly)
  const { data: whaleSignals } = useQuery({
    queryKey: ['paperTradeWhaleSignals'],
    queryFn: api.paperTradeWhaleSignals,
    refetchInterval: 120_000,
  })

  // Build lookup map: condition_id -> WhaleSignalOut
  const whaleMap = new Map<string, WhaleSignalOut>(
    (whaleSignals ?? []).map((w) => [w.condition_id, w])
  )

  // Derive unique domain options from per_domain stats for the filter dropdown
  const domainOptions = stats?.per_domain.map((d) => d.domain_label) ?? []

  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3 space-y-4">
      {/* Panel header */}
      <div className="text-xs text-slate-400 uppercase tracking-wide">V2.0 Paper Trades</div>

      {/* KPI cards row — 4 cards */}
      <div className="grid grid-cols-4 gap-3">
        <StatCard
          label="Win Rate"
          value={stats ? fmt.pct(stats.win_rate) : '--'}
          valueColor="neutral"
        />
        <StatCard
          label="Total ROI"
          value={stats ? fmt.pct(stats.total_roi) : '--'}
          valueColor={stats && stats.total_roi >= 0 ? 'green' : 'red'}
        />
        <StatCard
          label="Total P&L"
          value={stats ? fmt.usd(stats.total_pnl) : '--'}
          valueColor={stats && stats.total_pnl >= 0 ? 'green' : 'red'}
        />
        <StatCard
          label="Open Trades"
          value={stats ? String(stats.open_count) : '--'}
          valueColor="neutral"
        />
      </div>

      {/* Trade table section */}
      <div className="space-y-2">
        {/* Filter controls */}
        <div className="flex items-center gap-3">
          <span className="text-xs text-slate-500">Filter:</span>
          <select
            value={domainFilter}
            onChange={(e) => setDomainFilter(e.target.value)}
            className="text-xs bg-slate-700 border border-slate-600 rounded px-2 py-1 text-slate-200 focus:outline-none focus:border-blue-500"
          >
            <option value="all">All Domains</option>
            {domainOptions.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="text-xs bg-slate-700 border border-slate-600 rounded px-2 py-1 text-slate-200 focus:outline-none focus:border-blue-500"
          >
            <option value="all">All Status</option>
            <option value="open">Open</option>
            <option value="resolved">Resolved</option>
          </select>
          <span className="text-xs text-slate-500 ml-auto">{trades.length} trades</span>
        </div>

        {/* Trade table */}
        {trades.length === 0 ? (
          <div className="text-slate-500 text-xs py-4 text-center">
            No trades match current filters
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-slate-500 border-b border-slate-700">
                  <th className="text-left py-1 pr-3 font-normal">Market</th>
                  <th className="text-left py-1 pr-3 font-normal">Domain</th>
                  <th className="text-right py-1 pr-3 font-normal">Side</th>
                  <th className="text-right py-1 pr-3 font-normal">Edge</th>
                  <th className="text-right py-1 pr-3 font-normal">Entry</th>
                  <th className="text-right py-1 pr-3 font-normal">Cal.Prob</th>
                  <th className="text-right py-1 pr-3 font-normal">P&L</th>
                  <th className="text-right py-1 pr-3 font-normal">Status</th>
                  <th className="text-right py-1 font-normal">Whales</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((t) => (
                  <TradeRow key={t.id} trade={t} whale={whaleMap.get(t.condition_id)} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Bottom row: per-domain table + calibration scatter */}
      <div className="grid grid-cols-2 gap-3">
        {/* Per-domain performance table */}
        <div className="space-y-1">
          <div className="text-[10px] text-slate-500 uppercase tracking-wider">
            Per-Domain Performance
          </div>
          {!stats || stats.per_domain.length === 0 ? (
            <div className="text-slate-500 text-xs py-2">No domain data yet</div>
          ) : (
            <table className="w-full text-xs">
              <thead>
                <tr className="text-slate-500 border-b border-slate-700">
                  <th className="text-left py-1 pr-2 font-normal">Domain</th>
                  <th className="text-right py-1 pr-2 font-normal">Trades</th>
                  <th className="text-right py-1 pr-2 font-normal">Win%</th>
                  <th className="text-right py-1 pr-2 font-normal">Avg Edge</th>
                  <th className="text-right py-1 font-normal">Brier</th>
                </tr>
              </thead>
              <tbody>
                {stats.per_domain.map((d) => (
                  <DomainRow key={d.domain_label} domain={d} />
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Calibration scatter plot */}
        <div className="space-y-1">
          <div className="text-[10px] text-slate-500 uppercase tracking-wider">
            Calibration (Predicted vs Actual)
          </div>
          {!stats || stats.calibration_scatter.length < 2 ? (
            <div className="text-slate-500 text-xs py-2 text-center">
              Insufficient data — needs resolved trades
            </div>
          ) : (
            <div className="h-36">
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis
                    type="number"
                    dataKey="predicted"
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
                    dataKey="actual"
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
                    formatter={(value) =>
                      typeof value === 'number' ? `${(value * 100).toFixed(1)}%` : String(value)
                    }
                  />
                  <ReferenceLine
                    segment={[
                      { x: 0, y: 0 },
                      { x: 1, y: 1 },
                    ]}
                    stroke="#334155"
                    strokeDasharray="4 4"
                  />
                  <Scatter data={stats.calibration_scatter} fill="#60a5fa" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
