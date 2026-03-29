import { useState, useEffect, useRef } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../api/client'

export function useScan() {
  const [scanning, setScanning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const errorTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    return () => {
      if (intervalRef.current !== null) {
        clearInterval(intervalRef.current)
      }
      if (errorTimerRef.current !== null) {
        clearTimeout(errorTimerRef.current)
      }
    }
  }, [])

  const triggerScan = async (): Promise<void> => {
    if (scanning) return

    try {
      setScanning(true)

      const result = await api.scan()
      const runId = result.run_id

      // Poll every 2 seconds for completion
      intervalRef.current = setInterval(async () => {
        try {
          const status = await api.scanStatus(runId)
          if (
            status.status === 'complete' ||
            status.status === 'error' ||
            status.status === 'failed'
          ) {
            if (intervalRef.current !== null) {
              clearInterval(intervalRef.current)
              intervalRef.current = null
            }
            setScanning(false)
            await queryClient.invalidateQueries()
          }
        } catch {
          // Polling error — stop polling
          if (intervalRef.current !== null) {
            clearInterval(intervalRef.current)
            intervalRef.current = null
          }
          setScanning(false)
        }
      }, 2000)
    } catch (err: unknown) {
      setScanning(false)
      const message =
        err instanceof ApiError && err.status === 409
          ? 'Scan already running'
          : 'Scan failed'
      setError(message)
      if (errorTimerRef.current !== null) clearTimeout(errorTimerRef.current)
      errorTimerRef.current = setTimeout(() => setError(null), 5000)
    }
  }

  return { scanning, triggerScan, error }
}
