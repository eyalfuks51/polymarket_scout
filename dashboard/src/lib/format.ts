const absUsd = (n: number): string =>
  new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Math.abs(n))

export const fmt = {
  /** Signed dollar format: "+$12.34" or "-$5.67" */
  usd: (n: number): string => (n >= 0 ? `+${absUsd(n)}` : `-${absUsd(n)}`),

  /** Signed percent: "+12.3%" or "-5.1%" */
  pct: (n: number): string => {
    const sign = n >= 0 ? '+' : '-'
    return `${sign}${Math.abs(n * 100).toFixed(1)}%`
  },

  /** 3 decimal places for Polymarket prices: "0.634" */
  price: (n: number): string => n.toFixed(3),

  /** Compact large numbers: "$1.2M", "$45.3K" */
  compact: (n: number): string => {
    const abs = Math.abs(n)
    if (abs >= 1_000_000) return `$${(n / 1_000_000).toFixed(1)}M`
    if (abs >= 1_000) return `$${(n / 1_000).toFixed(1)}K`
    return `$${n.toFixed(2)}`
  },
}
