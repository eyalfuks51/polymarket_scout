export type ValueColor = 'green' | 'red' | 'neutral'

const colorClasses: Record<ValueColor, string> = {
  green: 'text-green-400',
  red: 'text-red-400',
  neutral: 'text-slate-50',
}

interface StatCardProps {
  label: string
  value: string
  valueColor?: ValueColor
}

export function StatCard({ label, value, valueColor = 'neutral' }: StatCardProps) {
  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3">
      <div className="text-xs text-slate-400 uppercase tracking-wide mb-1">{label}</div>
      <div className={`text-xl font-bold font-mono ${colorClasses[valueColor]}`}>{value}</div>
    </div>
  )
}
