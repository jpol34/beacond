import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { formatSourceType } from './sourceTypeLabel'
import './History.css'

type View = 'sightings' | 'events'

type SightingRow = {
  identifier: string
  source_type: string
  first_seen: number | null
  last_seen: number | null
  count: number
  vendor: string | null
}

type EventRow = {
  id: number
  ts: number
  source_type: string
  identifier: string
  rssi: number | null
}

type Row = SightingRow | EventRow

type HistoryResponse = { rows: Row[]; total: number }

const SIGHTINGS_SORT_FIELDS = [
  'identifier',
  'source_type',
  'first_seen',
  'last_seen',
  'count',
  'vendor',
] as const

const EVENTS_SORT_FIELDS = ['id', 'ts', 'source_type', 'identifier', 'rssi'] as const

const PAGE_SIZE = 50

function toUnixTimestamp(dateLocal: string): number | null {
  if (!dateLocal) return null
  const ms = new Date(dateLocal).getTime()
  return Number.isNaN(ms) ? null : Math.floor(ms / 1000)
}

function formatTimestamp(ts: number | null): string {
  if (ts === null || ts === undefined) return ''
  return new Date(ts * 1000).toLocaleString()
}

const SORT_FIELD_LABELS: Record<string, string> = {
  identifier: 'Identifier',
  source_type: 'Source type',
  first_seen: 'First seen',
  last_seen: 'Last seen',
  count: 'Count',
  vendor: 'Vendor',
  id: 'ID',
  ts: 'Timestamp',
  rssi: 'RSSI',
}

function formatFieldLabel(field: string): string {
  return SORT_FIELD_LABELS[field] ?? field
}

function History() {
  const [view, setView] = useState<View>('sightings')
  const [identifier, setIdentifier] = useState('')
  const [vendor, setVendor] = useState('')
  const [sourceType, setSourceType] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [sort, setSort] = useState('last_seen')
  const [dir, setDir] = useState<'asc' | 'desc'>('desc')
  const [offset, setOffset] = useState(0)

  const [rows, setRows] = useState<Row[]>([])
  const [total, setTotal] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Populated from /ui/stats so the filter covers whatever source_type
  // values actually exist rather than a hardcoded list — source_type is an
  // exact-match query param, so a dropdown of known values avoids typos/case
  // mismatches a free-text field would silently return zero results for.
  const [knownSourceTypes, setKnownSourceTypes] = useState<string[]>([])

  useEffect(() => {
    let cancelled = false
    async function fetchSourceTypes() {
      try {
        const response = await fetch('/ui/stats', { credentials: 'same-origin' })
        if (cancelled || !response.ok) return
        const data: { devices_by_type: { source_type: string }[] } = await response.json()
        if (cancelled) return
        setKnownSourceTypes([...new Set(data.devices_by_type.map((d) => d.source_type))].sort())
      } catch {
        // The filter just falls back to "Any" only — not worth surfacing an
        // error banner for a secondary dropdown population.
      }
    }
    fetchSourceTypes()
    return () => {
      cancelled = true
    }
  }, [])

  async function runQuery(nextOffset: number) {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (identifier) params.set('identifier', identifier)
      if (sourceType) params.set('source_type', sourceType)
      if (view === 'sightings' && vendor) params.set('vendor', vendor)

      const fromTs = toUnixTimestamp(dateFrom)
      const toTs = toUnixTimestamp(dateTo)
      if (view === 'sightings') {
        if (fromTs !== null) params.set('last_seen_from', String(fromTs))
        if (toTs !== null) params.set('last_seen_to', String(toTs))
      } else {
        if (fromTs !== null) params.set('ts_from', String(fromTs))
        if (toTs !== null) params.set('ts_to', String(toTs))
      }

      params.set('sort', sort)
      params.set('dir', dir)
      params.set('limit', String(PAGE_SIZE))
      params.set('offset', String(nextOffset))

      const response = await fetch(`/ui/${view}?${params.toString()}`, {
        credentials: 'same-origin',
      })
      if (!response.ok) {
        setError(`Query failed (${response.status}).`)
        setRows([])
        setTotal(null)
        return
      }
      const body: HistoryResponse = await response.json()
      setRows(body.rows)
      setTotal(body.total)
      setOffset(nextOffset)
    } finally {
      setLoading(false)
    }
  }

  function handleViewChange(nextView: View) {
    setView(nextView)
    setSort(nextView === 'sightings' ? 'last_seen' : 'ts')
    setRows([])
    setTotal(null)
    setOffset(0)
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    runQuery(0)
  }

  const sortFields = view === 'sightings' ? SIGHTINGS_SORT_FIELDS : EVENTS_SORT_FIELDS
  const hasQueried = total !== null
  const hasPrev = offset > 0
  const hasNext = total !== null && offset + PAGE_SIZE < total

  return (
    <section className="history">
      <h2>History</h2>
      <div className="history-tabs" role="tablist" aria-label="History view">
        <button
          type="button"
          className="history-tab"
          aria-pressed={view === 'sightings'}
          onClick={() => handleViewChange('sightings')}
        >
          Sightings
        </button>
        <button
          type="button"
          className="history-tab"
          aria-pressed={view === 'events'}
          onClick={() => handleViewChange('events')}
        >
          Events
        </button>
      </div>

      <form className="history-filters" onSubmit={handleSubmit}>
        <div className="history-field">
          <label htmlFor="history-identifier">Identifier contains</label>
          <input
            id="history-identifier"
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
          />
        </div>

        {view === 'sightings' && (
          <div className="history-field">
            <label htmlFor="history-vendor">Vendor contains</label>
            <input
              id="history-vendor"
              value={vendor}
              onChange={(e) => setVendor(e.target.value)}
            />
          </div>
        )}

        <div className="history-field">
          <label htmlFor="history-source-type">Source type</label>
          <select
            id="history-source-type"
            value={sourceType}
            onChange={(e) => setSourceType(e.target.value)}
          >
            <option value="">Any</option>
            {knownSourceTypes.map((t) => (
              <option key={t} value={t}>
                {formatSourceType(t)}
              </option>
            ))}
          </select>
        </div>

        <div className="history-field">
          <label htmlFor="history-from">From</label>
          <input
            id="history-from"
            type="datetime-local"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
          />
        </div>

        <div className="history-field">
          <label htmlFor="history-to">To</label>
          <input
            id="history-to"
            type="datetime-local"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
          />
        </div>

        <div className="history-field">
          <label htmlFor="history-sort">Sort by</label>
          <select id="history-sort" value={sort} onChange={(e) => setSort(e.target.value)}>
            {sortFields.map((field) => (
              <option key={field} value={field}>
                {formatFieldLabel(field)}
              </option>
            ))}
          </select>
        </div>

        <div className="history-field">
          <label htmlFor="history-dir">Direction</label>
          <select
            id="history-dir"
            value={dir}
            onChange={(e) => setDir(e.target.value as 'asc' | 'desc')}
          >
            <option value="desc">Descending</option>
            <option value="asc">Ascending</option>
          </select>
        </div>

        <button className="history-submit" type="submit" disabled={loading}>
          {loading ? 'Searching…' : 'Search'}
        </button>
      </form>

      {error && (
        <p className="history-error" role="alert">
          {error}
        </p>
      )}

      {hasQueried && (
        <>
          <p className="history-count">
            {total} total result{total === 1 ? '' : 's'}
          </p>
          <div className="history-table-wrap">
            <table className="history-table">
              <thead>
                {view === 'sightings' ? (
                  <tr>
                    <th>Identifier</th>
                    <th>Type</th>
                    <th>Vendor</th>
                    <th>First seen</th>
                    <th>Last seen</th>
                    <th>Count</th>
                  </tr>
                ) : (
                  <tr>
                    <th>Timestamp</th>
                    <th>Type</th>
                    <th>Identifier</th>
                    <th>RSSI</th>
                  </tr>
                )}
              </thead>
              <tbody>
                {view === 'sightings'
                  ? (rows as SightingRow[]).map((row) => (
                      <tr key={row.identifier}>
                        <td>{row.identifier}</td>
                        <td>{formatSourceType(row.source_type)}</td>
                        <td>{row.vendor ?? ''}</td>
                        <td>{formatTimestamp(row.first_seen)}</td>
                        <td>{formatTimestamp(row.last_seen)}</td>
                        <td>{row.count}</td>
                      </tr>
                    ))
                  : (rows as EventRow[]).map((row) => (
                      <tr key={row.id}>
                        <td>{formatTimestamp(row.ts)}</td>
                        <td>{formatSourceType(row.source_type)}</td>
                        <td>{row.identifier}</td>
                        <td>{row.rssi ?? ''}</td>
                      </tr>
                    ))}
              </tbody>
            </table>
          </div>

          <div className="history-pagination">
            <button
              type="button"
              className="history-page-button"
              disabled={!hasPrev || loading}
              onClick={() => runQuery(offset - PAGE_SIZE)}
            >
              Previous
            </button>
            <button
              type="button"
              className="history-page-button"
              disabled={!hasNext || loading}
              onClick={() => runQuery(offset + PAGE_SIZE)}
            >
              Next
            </button>
          </div>
        </>
      )}
    </section>
  )
}

export default History
