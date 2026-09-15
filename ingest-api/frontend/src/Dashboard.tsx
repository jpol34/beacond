import { useEffect, useRef, useState } from 'react'
import ActivityChart, { type ActivityBucket } from './ActivityChart'

const POLL_INTERVAL_MS = 20_000
const MAX_LIVE_SIGHTINGS = 20
// Bounds memory for the client-side activity window: comfortably more than
// the 60 one-minute buckets x 3 source types ActivityChart actually renders.
const MAX_ACTIVITY_BUCKETS = 500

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

interface LiveSighting {
  identifier: string
  source_type: string
  first_seen: number
  last_seen: number
  count: number
  vendor: string | null
  is_new: boolean
  site: string | null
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
  const [liveSightings, setLiveSightings] = useState<LiveSighting[]>([])
  const [activityBuckets, setActivityBuckets] = useState<ActivityBucket[]>([])
  const onSessionExpiredRef = useRef(onSessionExpired)
  onSessionExpiredRef.current = onSessionExpired

  useEffect(() => {
    let cancelled = false

    async function fetchActivity() {
      try {
        const response = await fetch('/ui/activity', { credentials: 'same-origin' })
        if (cancelled) return
        if (response.status === 401) {
          onSessionExpiredRef.current()
          return
        }
        if (!response.ok) return
        const data: { buckets: ActivityBucket[] } = await response.json()
        setActivityBuckets(data.buckets)
      } catch {
        // The chart just stays empty/stale; the stat tiles' own error
        // banner above already covers "something's wrong" for this view.
      }
    }

    fetchActivity()
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    let cancelled = false

    async function fetchStats() {
      try {
        const response = await fetch('/ui/stats', { credentials: 'same-origin' })
        if (cancelled) return
        if (response.status === 401) {
          onSessionExpiredRef.current()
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

    // Backstop alongside the SSE subscription below: keeps the tiles fresh
    // if the stream connection has dropped and not yet reconnected, or if
    // nothing has been ingested recently (the stream only pushes on ingest).
    fetchStats()
    const intervalId = setInterval(fetchStats, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      clearInterval(intervalId)
    }
  }, [])

  useEffect(() => {
    const source = new EventSource('/ui/stream', { withCredentials: true })

    source.addEventListener('stats', (event) => {
      setStats(JSON.parse((event as MessageEvent).data))
      setError(null)
    })

    source.addEventListener('sighting', (event) => {
      const sighting: LiveSighting = JSON.parse((event as MessageEvent).data)
      setLiveSightings((prev) => [sighting, ...prev].slice(0, MAX_LIVE_SIGHTINGS))
    })

    source.addEventListener('activity_bucket', (event) => {
      const payload: { buckets: ActivityBucket[] } = JSON.parse((event as MessageEvent).data)
      setActivityBuckets((prev) => {
        // Upsert by (bucket, source_type): the broadcast resends the current
        // minute's full per-source-type counts on every ingest, so a
        // matching key replaces its stale count instead of duplicating it.
        const merged = new Map(prev.map((b) => [`${b.bucket}:${b.source_type}`, b]))
        for (const b of payload.buckets) {
          merged.set(`${b.bucket}:${b.source_type}`, b)
        }
        return [...merged.values()].slice(-MAX_ACTIVITY_BUCKETS)
      })
    })

    source.onerror = () => {
      // The browser retries automatically on a dropped connection; a session
      // that's no longer valid instead fails the request outright, which
      // EventSource surfaces by leaving readyState at CLOSED (no retry).
      if (source.readyState === EventSource.CLOSED) {
        onSessionExpiredRef.current()
      }
    }

    return () => {
      source.close()
    }
  }, [])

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
      <ActivityChart buckets={activityBuckets} />
      <div className="live-sightings">
        <h3>Live Sightings</h3>
        {liveSightings.length === 0 ? (
          <p>Waiting for new sightings…</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Identifier</th>
                <th>Type</th>
                <th>Vendor</th>
                <th>Count</th>
                <th>Last Seen</th>
              </tr>
            </thead>
            <tbody>
              {liveSightings.map((sighting, index) => (
                <tr key={`${sighting.identifier}-${sighting.last_seen}-${index}`}>
                  <td>{sighting.identifier}</td>
                  <td>{formatSourceType(sighting.source_type)}</td>
                  <td>{sighting.vendor ?? '—'}</td>
                  <td>{sighting.count}</td>
                  <td>{new Date(sighting.last_seen * 1000).toLocaleTimeString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  )
}

export default Dashboard
