import { useState, useEffect, useRef } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'

export function useScan() {
  const [scanning, setScanning] = useState(false)
  const queryClient = useQueryClient()
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    return () => {
      if (intervalRef.current !== null) {
        clearInterval(intervalRef.current)
      }
    }
  }, [])

  const triggerScan = async (): Promise<void> => {
    if (scanning) return

    try {
      setScanning(true)

      let runId: string
      try {
        const result = await api.scan()
        runId = result.run_id

        // If scan already running from a 409 scenario, api.scan still returns run_id
        if (result.status === 'running' || result.status === 'pending') {
          // Already scanning — keep scanning state and poll
        }
      } catch (err: unknown) {
        // Handle 409 conflict (scan already running)
        const error = err as { status?: number; message?: string }
        if (error?.status === 409) {
          // Already scanning — maintain scanning state but can't poll without run_id
          // Just reset since we don't have a run_id to poll
          setScanning(false)
          return
        }
        throw err
      }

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
    } catch {
      setScanning(false)
    }
  }

  return { scanning, triggerScan }
}
