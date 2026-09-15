import { useEffect, useState } from 'react'

const POLL_INTERVAL_MS = 20_000

interface DeviceTypeCount {
  source_type: string
  device_count: number
}

interface Stats {
  total_devices: number
  devices_by_type: DeviceTypeCount[]
  events_last_24h: number
  unique_devices_last_24h: number
}

interface DashboardProps {
  onSessionExpired: () => void
}

function formatSourceType(sourceType: string): string {
  if (sourceType === 'ble') return 'BLE'
  if (sourceType === 'tpms') return 'TPMS'
  if (sourceType === 'wifi') return 'WiFi'
  return sourceType
}

function Dashboard({ onSessionExpired }: DashboardProps) {
  const [stats, setStats] = useState<Stats | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    async function fetchStats() {
      try {
        const response = await fetch('/ui/stats', { credentials: 'same-origin' })
        if (cancelled) return
        if (response.status === 401) {
          onSessionExpired()
          return
        }
        if (!response.ok) {
          setError('Could not load stats.')
          return
        }
        const data: Stats = await response.json()
        setStats(data)
        setError(null)
      } catch {
        if (!cancelled) setError('Could not load stats.')
      }
    }

    fetchStats()
    const intervalId = setInterval(fetchStats, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      clearInterval(intervalId)
    }
  }, [onSessionExpired])

  return (
    <section className="dashboard">
      <h2>Dashboard</h2>
      {error && <p role="alert">{error}</p>}
      <div className="stat-tiles">
        <div className="stat-tile">
          <span className="stat-value">{stats?.total_devices ?? '—'}</span>
          <span className="stat-label">Total Devices</span>
        </div>
        <div className="stat-tile">
          <span className="stat-value">{stats?.events_last_24h ?? '—'}</span>
          <span className="stat-label">Events (24h)</span>
        </div>
        <div className="stat-tile">
          <span className="stat-value">{stats?.unique_devices_last_24h ?? '—'}</span>
          <span className="stat-label">Unique Devices (24h)</span>
        </div>
        <div className="stat-tile">
          <span className="stat-label">Devices by Type</span>
          {stats && stats.devices_by_type.length > 0 ? (
            <ul className="device-type-list">
              {stats.devices_by_type.map((entry) => (
                <li key={entry.source_type}>
                  <span>{formatSourceType(entry.source_type)}</span>
                  <span>{entry.device_count}</span>
                </li>
              ))}
            </ul>
          ) : (
            <span className="stat-value">—</span>
          )}
        </div>
      </div>
    </section>
  )
}

export default Dashboard
