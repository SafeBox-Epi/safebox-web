import { useCallback, useEffect, useState } from 'react'
import { api } from '../services/api'

export function useLoad<T>(path: string, intervalMs?: number) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const reload = useCallback(() => {
    setLoading(true)
    api<T>(path).then(value => { setData(value); setError('') }).catch(err => setError(err.message)).finally(() => setLoading(false))
  }, [path])
  useEffect(() => {
    reload()
    if (!intervalMs) return
    const timer = window.setInterval(() => { if (!document.hidden) reload() }, intervalMs)
    return () => window.clearInterval(timer)
  }, [reload, intervalMs])
  return { data, error, loading, reload }
}
