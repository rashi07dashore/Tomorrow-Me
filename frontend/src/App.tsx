import { useHealth } from './hooks/useHealth'

export default function App() {
  const { status, loading } = useHealth()

  return (
    <div style={{ padding: '2rem', maxWidth: '600px', margin: '0 auto' }}>
      <h1 style={{ fontSize: '1.75rem', marginBottom: '0.5rem' }}>Tomorrow Me</h1>
      <p style={{ color: '#94a3b8', marginBottom: '2rem' }}>
        Your AI-powered evening briefing
      </p>
      <div style={{ padding: '1rem', background: '#1e293b', borderRadius: '8px' }}>
        <strong>API status: </strong>
        {loading ? 'checking…' : status ?? 'unavailable'}
      </div>
    </div>
  )
}
