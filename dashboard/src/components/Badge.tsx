type BadgeVariant = 'green' | 'yellow' | 'gray' | 'blue' | 'red'

const variantClasses: Record<BadgeVariant, string> = {
  green: 'bg-green-500/20 text-green-400 border border-green-500/30',
  yellow: 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/30',
  gray: 'bg-slate-600/40 text-slate-400 border border-slate-600',
  blue: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  red: 'bg-red-500/20 text-red-400 border border-red-500/30',
}

interface BadgeProps {
  variant: BadgeVariant
  children: React.ReactNode
}

export function Badge({ variant, children }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-mono font-medium ${variantClasses[variant]}`}
    >
      {children}
    </span>
  )
}

const confidenceVariant: Record<string, BadgeVariant> = {
  HIGH: 'green',
  MEDIUM: 'yellow',
  LOW: 'gray',
}

export function ConfidenceBadge({ confidence }: { confidence: string }) {
  const variant = confidenceVariant[confidence.toUpperCase()] ?? 'gray'
  return <Badge variant={variant}>{confidence}</Badge>
}

const statusVariant: Record<string, BadgeVariant> = {
  active: 'blue',
  resolved_win: 'green',
  resolved_loss: 'red',
}

export function StatusBadge({ status }: { status: string }) {
  const variant = statusVariant[status.toLowerCase()] ?? 'gray'
  return <Badge variant={variant}>{status.replace('_', ' ')}</Badge>
}
