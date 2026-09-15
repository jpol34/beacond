import { useMemo } from 'react'
import './ActivityChart.css'

const WINDOW_MINUTES = 60
const BUCKET_SECONDS = 60
const SOURCE_TYPES = ['wifi', 'ble', 'tpms'] as const

// CSS custom property names, not literal colors — consumed via var() so the
// waterfall stays on the token system from tokens.css.
const SOURCE_COLOR_VARS: Record<(typeof SOURCE_TYPES)[number], string> = {
  wifi: 'var(--wifi)',
  ble: 'var(--ble)',
  tpms: 'var(--tpms)',
}

// Floor so a zero-count minute still reads as a dim cell in the grid rather
// than vanishing into the surface background.
const MIN_INTENSITY = 0.08

// Percentile (not the raw max) used as the color ceiling for each source
// type, computed over the full retained history rather than the visible
// 60-minute window. At sustained real traffic a source type's per-bucket
// count sits near its own windowed max almost continuously, which washes
// out the waterfall into solid stripes; anchoring to a percentile of a much
// longer history instead lets brief lulls read as dim and real spikes read
// as bright, matching how SDR/heatmap waterfalls handle skewed data.
const CEILING_PERCENTILE = 0.9

export interface ActivityBucket {
  bucket: number
  source_type: string
  count: number
}

interface ActivityChartProps {
  /** Full retained buffer (up to several hours) used only to derive the
   * per-source-type color ceiling — not rendered directly. */
  buckets: ActivityBucket[]
  /** Live per-source-type device counts shown in the legend. */
  deviceCounts?: Partial<Record<(typeof SOURCE_TYPES)[number], number>>
}

function percentile(values: number[], p: number): number {
  if (values.length === 0) return 0
  const sorted = [...values].sort((a, b) => a - b)
  const index = Math.min(sorted.length - 1, Math.floor(p * sorted.length))
  return sorted[index]
}

function formatSourceType(sourceType: string): string {
  if (sourceType === 'ble') return 'BLE'
  if (sourceType === 'tpms') return 'TPMS'
  if (sourceType === 'wifi') return 'WiFi'
  return sourceType
}

function formatBucketLabel(bucketTs: number): string {
  return new Date(bucketTs * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

/** Zero-fills the last WINDOW_MINUTES one-minute buckets for every known
 * source type, so the stack renders a continuous scrolling window even when
 * most minutes have no events.
 */
function buildWindow(buckets: ActivityBucket[]): {
  bucketStarts: number[]
  countsByBucket: Map<number, Record<string, number>>
} {
  const nowBucket = Math.floor(Date.now() / 1000 / BUCKET_SECONDS) * BUCKET_SECONDS
  const oldestBucket = nowBucket - (WINDOW_MINUTES - 1) * BUCKET_SECONDS

  const countsByBucket = new Map<number, Record<string, number>>()
  for (let b = oldestBucket; b <= nowBucket; b += BUCKET_SECONDS) {
    countsByBucket.set(b, Object.fromEntries(SOURCE_TYPES.map((t) => [t, 0])))
  }

  for (const row of buckets) {
    if (row.bucket < oldestBucket || row.bucket > nowBucket) continue
    const entry = countsByBucket.get(row.bucket)
    if (!entry) continue
    entry[row.source_type] = (entry[row.source_type] ?? 0) + row.count
  }

  return { bucketStarts: [...countsByBucket.keys()].sort((a, b) => a - b), countsByBucket }
}

function ActivityChart({ buckets, deviceCounts }: ActivityChartProps) {
  // The visible 60-minute grid: bucketing/zero-fill logic is unchanged.
  const { bucketStarts, countsByBucket } = useMemo(() => buildWindow(buckets), [buckets])

  // The color ceiling per source type, in contrast, is derived from the
  // *entire* retained buffer passed in via `buckets` (Dashboard.tsx keeps up
  // to MAX_ACTIVITY_BUCKETS), not just the visible window above — a rolling
  // 90th-percentile of that longer history, so a type sitting near its own
  // recent max no longer pins every visible cell at full brightness.
  const ceilingByType = useMemo(() => {
    const countsByType = Object.fromEntries(SOURCE_TYPES.map((t) => [t, [] as number[]])) as Record<
      (typeof SOURCE_TYPES)[number],
      number[]
    >
    for (const row of buckets) {
      if (!(row.source_type in countsByType)) continue
      countsByType[row.source_type as (typeof SOURCE_TYPES)[number]].push(row.count)
    }
    const ceilings = Object.fromEntries(SOURCE_TYPES.map((t) => [t, 1])) as Record<
      (typeof SOURCE_TYPES)[number],
      number
    >
    for (const t of SOURCE_TYPES) {
      ceilings[t] = Math.max(1, percentile(countsByType[t], CEILING_PERCENTILE))
    }
    return ceilings
  }, [buckets])

  return (
    <div className="activity-chart">
      <div className="activity-chart-header">
        <h3>Activity (last hour)</h3>
        <ul className="activity-chart-legend">
          {SOURCE_TYPES.map((t) => (
            <li key={t}>
              <span className="legend-swatch" style={{ backgroundColor: SOURCE_COLOR_VARS[t] }} />
              {formatSourceType(t)}
              {deviceCounts?.[t] !== undefined && (
                <span className="legend-count">{deviceCounts[t]}</span>
              )}
            </li>
          ))}
        </ul>
      </div>
      <div
        className="activity-waterfall"
        style={{ gridTemplateColumns: `repeat(${bucketStarts.length || 1}, 1fr)` }}
        role="img"
        aria-label="Waterfall of events per minute over the last hour, by source type, encoded as color intensity"
      >
        {SOURCE_TYPES.map((t) =>
          bucketStarts.map((bucketStart) => {
            const count = countsByBucket.get(bucketStart)![t]
            const intensity =
              count === 0
                ? 0
                : MIN_INTENSITY + (1 - MIN_INTENSITY) * Math.min(1, count / ceilingByType[t])
            return (
              <div
                key={`${t}-${bucketStart}`}
                className="activity-waterfall-cell"
                style={{ backgroundColor: SOURCE_COLOR_VARS[t], opacity: intensity }}
                title={`${formatBucketLabel(bucketStart)} · ${formatSourceType(t)}: ${count}`}
              />
            )
          })
        )}
      </div>
      <div className="activity-chart-axis">
        <span>{bucketStarts.length > 0 ? formatBucketLabel(bucketStarts[0]) : ''}</span>
        <span>
          {bucketStarts.length > 0 ? formatBucketLabel(bucketStarts[bucketStarts.length - 1]) : ''}
        </span>
      </div>
    </div>
  )
}

export default ActivityChart
