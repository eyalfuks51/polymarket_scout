import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from '@tanstack/react-table'
import { api } from '../api/client'
import { fmt } from '../lib/format'
import { Badge } from './Badge'
import type { MarketOut } from '../types/api'

const columnHelper = createColumnHelper<MarketOut>()

const columns = [
  columnHelper.accessor('question', {
    header: 'Market',
    cell: (info) => {
      const q = info.getValue()
      return (
        <span className="text-sm text-slate-200">
          {q.length > 60 ? q.slice(0, 60) + '…' : q}
        </span>
      )
    },
    enableSorting: false,
  }),
  columnHelper.accessor('yes_price', {
    header: 'YES',
    cell: (info) => (
      <span className="font-mono text-slate-300">{fmt.price(info.getValue())}</span>
    ),
  }),
  columnHelper.accessor('edge', {
    header: 'Edge',
    id: 'edge',
    cell: (info) => {
      const edge = info.getValue()
      if (edge === null) return <span className="font-mono text-slate-500">—</span>
      if (edge > 0) {
        return <Badge variant="green">{fmt.pct(edge)}</Badge>
      }
      return <span className="font-mono text-slate-400">{fmt.pct(edge)}</span>
    },
    sortingFn: (rowA, rowB) => {
      const a = rowA.original.edge ?? -Infinity
      const b = rowB.original.edge ?? -Infinity
      return a - b
    },
  }),
  columnHelper.accessor('volume_24h', {
    header: 'Vol 24h',
    cell: (info) => (
      <span className="font-mono text-slate-300">{fmt.compact(info.getValue())}</span>
    ),
  }),
  columnHelper.accessor('liquidity', {
    header: 'Liquidity',
    cell: (info) => (
      <span className="font-mono text-slate-300">{fmt.compact(info.getValue())}</span>
    ),
  }),
]

export function MarketsTable() {
  const { data: markets, isLoading } = useQuery({
    queryKey: ['markets'],
    queryFn: api.markets,
    refetchInterval: 60_000,
  })

  const [sorting, setSorting] = useState<SortingState>([{ id: 'edge', desc: true }])

  const table = useReactTable({
    data: markets ?? [],
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3">
      <div className="text-xs text-slate-400 uppercase tracking-wide mb-2">
        Scanned Markets
      </div>

      {isLoading && (
        <div className="text-slate-500 text-sm py-8 text-center">Loading markets...</div>
      )}

      {!isLoading && (!markets || markets.length === 0) && (
        <div className="text-slate-500 text-sm py-8 text-center">No markets scanned yet</div>
      )}

      {!isLoading && markets && markets.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              {table.getHeaderGroups().map((headerGroup) => (
                <tr key={headerGroup.id}>
                  {headerGroup.headers.map((header) => (
                    <th
                      key={header.id}
                      className="text-left text-xs text-slate-400 uppercase py-2 px-2 border-b border-slate-700 select-none"
                      onClick={header.column.getToggleSortingHandler()}
                      style={{ cursor: header.column.getCanSort() ? 'pointer' : 'default' }}
                    >
                      {flexRender(header.column.columnDef.header, header.getContext())}
                      {header.column.getCanSort() && (
                        <span className="ml-1 text-slate-600">
                          {header.column.getIsSorted() === 'asc'
                            ? '▲'
                            : header.column.getIsSorted() === 'desc'
                            ? '▼'
                            : '⇅'}
                        </span>
                      )}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody>
              {table.getRowModel().rows.map((row) => {
                const hasEdge =
                  row.original.edge !== null && row.original.edge > 0
                return (
                  <tr
                    key={row.id}
                    className={
                      hasEdge
                        ? 'bg-green-950/30 border-l-2 border-l-green-500'
                        : ''
                    }
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td
                        key={cell.id}
                        className="py-1.5 px-2 border-b border-slate-800"
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
