import { useScan } from '../hooks/useScan'

export function ScanButton() {
  const { scanning, triggerScan, error } = useScan()

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        onClick={() => void triggerScan()}
        disabled={scanning}
        className="bg-blue-500 hover:bg-blue-600 text-white text-xs font-medium px-3 py-1.5 rounded transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {scanning ? 'Scanning...' : 'Scan Markets'}
      </button>
      {error !== null && (
        <p className="text-red-500 text-xs">{error}</p>
      )}
    </div>
  )
}
