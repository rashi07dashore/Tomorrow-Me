import { useEffect, useState } from 'react'
import { api } from '../services/api'

interface HealthResponse {
  status: string
  environment: string
  mock_providers: boolean
}

export function useHealth() {
  const [status, setStatus] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .get<HealthResponse>('/health')
      .then((r) => setStatus(r.status))
      .catch(() => setStatus(null))
      .finally(() => setLoading(false))
  }, [])

  return { status, loading }
}
