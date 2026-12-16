import { useCallback, useEffect, useState } from 'react'
import { apiRequest } from './api'

export function useResource<T>(path: string) {
  const [response, setResponse] = useState<{ path: string; data?: T; error?: string }>()
  const [revision, setRevision] = useState(0)
  const refresh = useCallback(() => setRevision((n) => n + 1), [])
  useEffect(() => {
    let current = true
    apiRequest<T>(path).then(
      (data) => { if (current) setResponse({ path, data }) },
      (error: Error) => { if (current) setResponse({ path, error: error.message }) },
    )
    return () => { current = false }
  }, [path, revision])
  const matched = response?.path === path ? response : undefined
  return { data: matched?.data, error: matched?.error, loading: !matched, refresh }
}

export function queryString(values: Record<string, string | number | undefined>) {
  const result = new URLSearchParams()
  for (const [name, value] of Object.entries(values)) {
    if (value !== undefined && value !== '') result.set(name, String(value))
  }
  return result.toString()
}
