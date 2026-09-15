import { useMemo } from 'react'
import { formatSourceType } from './sourceTypeLabel'
import './ActivityChart.css'

const WINDOW_MINUTES = 60
const BUCKET_SECONDS = 60

// Fixed types render first (in this order) for visual continuity with
// existing users; any other source_type discovered in the data is appended
// alphabetically after, so the row order stays deterministic across renders
// without needing to know every category in advance.
const KNOWN_TYPE_ORDER = ['wifi', 'ble', 'tpms']

// CSS custom property names, not literal colors — consumed via var() so the
// waterfall stays on the token system from tokens.css. Types outside this
// curated set fall back to FALLBACK_PALETTE below.
const CURATED_COLOR_VARS: Record<string, string> = {
  wifi: 'var(--wifi)',
  ble: 'var(--ble)',
  tpms: 'var(--tpms)',
  rf: 'var(--rf)',
}

// Cycled, by alphabetical index among not-yet-curated types, for any
// source_type beyond the curated set above — deterministic and always
// within the same phosphor-family HSL band as the curated tokens, so a
// genuinely novel category never renders unstyled.
const FALLBACK_PALETTE = ['var(--source-alt-1)', 'var(--source-alt-2)', 'var(--source-alt-3)']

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
  deviceCounts?: Partial<Record<string, number>>
}

function percentile(values: number[], p: number): number {
  if (values.length === 0) return 0
  const sorted = [...values].sort((a, b) => a - b)
  const index = Math.min(sorted.length - 1, Math.floor(p * sorted.length))
  return sorted[index]
}

function formatBucketLabel(bucketTs: number): string {
  return new Date(bucketTs * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

/** Derives the deterministic, ordered list of source types to render from
 * whatever's actually present in the buckets — falling back to the known
 * three before any data has loaded, so the waterfall doesn't render zero
 * rows on first paint. */
function deriveSourceTypes(buckets: ActivityBucket[]): string[] {
  const present = new Set(buckets.map((b) => b.source_type))
  if (present.size === 0) return [...KNOWN_TYPE_ORDER]

  const known = KNOWN_TYPE_ORDER.filter((t) => present.has(t))
  const rest = [...present].filter((t) => !KNOWN_TYPE_ORDER.includes(t)).sort()
  return [...known, ...rest]
}

/** Resolves a color var for a source type: curated types get their
 * dedicated token, anything else cycles through the fallback palette by its
 * alphabetical index among the other uncurated types — stable across
 * renders as long as the set of uncurated types doesn't change. */
function colorForType(sourceType: string, sourceTypes: string[]): string {
  const curated = CURATED_COLOR_VARS[sourceType]
  if (curated) return curated

  const uncurated = sourceTypes.filter((t) => !CURATED_COLOR_VARS[t]).sort()
  const index = uncurated.indexOf(sourceType)
  return FALLBACK_PALETTE[Math.max(0, index) % FALLBACK_PALETTE.length]
}

/** Zero-fills the last WINDOW_MINUTES one-minute buckets for every known
 * source type, so the stack renders a continuous scrolling window even when
 * most minutes have no events.
 */
function buildWindow(
  buckets: ActivityBucket[],
  sourceTypes: string[]
): {
  bucketStarts: number[]
  countsByBucket: Map<number, Record<string, number>>
} {
  const nowBucket = Math.floor(Date.now() / 1000 / BUCKET_SECONDS) * BUCKET_SECONDS
  const oldestBucket = nowBucket - (WINDOW_MINUTES - 1) * BUCKET_SECONDS

  const countsByBucket = new Map<number, Record<string, number>>()
  for (let b = oldestBucket; b <= nowBucket; b += BUCKET_SECONDS) {
    countsByBucket.set(b, Object.fromEntries(sourceTypes.map((t) => [t, 0])))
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
  // The full, ordered set of source types actually present in the data —
  // drives row count, color ceilings, and the legend below.
  const sourceTypes = useMemo(() => deriveSourceTypes(buckets), [buckets])

  // The visible 60-minute grid: bucketing/zero-fill logic is unchanged.
  const { bucketStarts, countsByBucket } = useMemo(
    () => buildWindow(buckets, sourceTypes),
    [buckets, sourceTypes]
  )

  // The color ceiling per source type, in contrast, is derived from the
  // *entire* retained buffer passed in via `buckets` (Dashboard.tsx keeps up
  // to MAX_ACTIVITY_BUCKETS), not just the visible window above — a rolling
  // 90th-percentile of that longer history, so a type sitting near its own
  // recent max no longer pins every visible cell at full brightness.
  const ceilingByType = useMemo(() => {
    const countsByType = Object.fromEntries(sourceTypes.map((t) => [t, [] as number[]]))
    for (const row of buckets) {
      if (!(row.source_type in countsByType)) continue
      countsByType[row.source_type].push(row.count)
    }
    const ceilings: Record<string, number> = Object.fromEntries(sourceTypes.map((t) => [t, 1]))
    for (const t of sourceTypes) {
      ceilings[t] = Math.max(1, percentile(countsByType[t], CEILING_PERCENTILE))
    }
    return ceilings
  }, [buckets, sourceTypes])

  return (
    <div className="activity-chart">
      <div className="activity-chart-header">
        <h3>Activity (last hour)</h3>
        <ul className="activity-chart-legend">
          {sourceTypes.map((t) => (
            <li key={t}>
              <span
                className="legend-swatch"
                style={{ backgroundColor: colorForType(t, sourceTypes) }}
              />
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
        style={{
          gridTemplateColumns: `repeat(${bucketStarts.length || 1}, 1fr)`,
          gridTemplateRows: `repeat(${sourceTypes.length || 1}, 1fr)`,
        }}
        role="img"
        aria-label="Waterfall of events per minute over the last hour, by source type, encoded as color intensity"
      >
        {sourceTypes.map((t) =>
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
                style={{ backgroundColor: colorForType(t, sourceTypes), opacity: intensity }}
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
