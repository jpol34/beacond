import { useMemo } from 'react'

const WINDOW_MINUTES = 60
const BUCKET_SECONDS = 60
const SOURCE_TYPES = ['wifi', 'ble', 'tpms'] as const

const SOURCE_COLORS: Record<(typeof SOURCE_TYPES)[number], string> = {
  wifi: '#4f7cff',
  ble: '#33b17a',
  tpms: '#e0a72a',
}

export interface ActivityBucket {
  bucket: number
  source_type: string
  count: number
}

interface ActivityChartProps {
  buckets: ActivityBucket[]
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

function ActivityChart({ buckets }: ActivityChartProps) {
  const { bucketStarts, countsByBucket } = useMemo(() => buildWindow(buckets), [buckets])

  const maxTotal = useMemo(
    () =>
      Math.max(
        1,
        ...bucketStarts.map((b) => {
          const counts = countsByBucket.get(b)!
          return SOURCE_TYPES.reduce((sum, t) => sum + counts[t], 0)
        })
      ),
    [bucketStarts, countsByBucket]
  )

  const chartHeight = 120
  const barWidth = 100 / bucketStarts.length

  return (
    <div className="activity-chart">
      <div className="activity-chart-header">
        <h3>Activity (last hour)</h3>
        <ul className="activity-chart-legend">
          {SOURCE_TYPES.map((t) => (
            <li key={t}>
              <span className="legend-swatch" style={{ backgroundColor: SOURCE_COLORS[t] }} />
              {formatSourceType(t)}
            </li>
          ))}
        </ul>
      </div>
      <svg
        className="activity-chart-svg"
        style={{ width: '100%', height: chartHeight }}
        viewBox={`0 0 100 ${chartHeight}`}
        preserveAspectRatio="none"
        role="img"
        aria-label="Stacked bar chart of events per minute over the last hour, by source type"
      >
        {bucketStarts.map((bucketStart, i) => {
          const counts = countsByBucket.get(bucketStart)!
          let yOffset = chartHeight
          return (
            <g key={bucketStart}>
              {SOURCE_TYPES.map((t) => {
                const count = counts[t]
                if (count === 0) return null
                const barHeight = (count / maxTotal) * chartHeight
                yOffset -= barHeight
                return (
                  <rect
                    key={t}
                    x={i * barWidth}
                    y={yOffset}
                    width={Math.max(barWidth - 0.15, 0)}
                    height={barHeight}
                    fill={SOURCE_COLORS[t]}
                  >
                    <title>
                      {formatBucketLabel(bucketStart)} · {formatSourceType(t)}: {count}
                    </title>
                  </rect>
                )
              })}
            </g>
          )
        })}
      </svg>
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
