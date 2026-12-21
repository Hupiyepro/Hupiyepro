import { useEffect, useState } from 'react'
import { AlertCircle, ChevronLeft, ChevronRight, ClipboardList } from 'lucide-react'

function formatDate(value) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

export default function AuditLogManagement({
  apiRequest,
  session,
  setSession,
  topbarSearch,
  onSearchChange,
}) {
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [result, setResult] = useState({ items: [], page: 1, page_size: 25, total: 0 })
  const search = topbarSearch || ''

  useEffect(() => {
    let active = true
    const query = new URLSearchParams({ page: String(page), page_size: '25' })
    if (search.trim()) query.set('search', search.trim())

    apiRequest(`/admin/audit-logs?${query}`, {}, session, setSession)
      .then(({ payload }) => {
        if (!active) return
        setResult(payload)
        setError('')
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => { active = false }
  }, [apiRequest, page, search, session, setSession])

  const pageCount = Math.max(1, Math.ceil(result.total / result.page_size))

  return (
    <section className="user-management-page audit-logs-page">
      <header className="um-heading">
        <div>
          <span className="public-eyebrow">SECURITY &amp; OVERSIGHT</span>
          <h1>Audit Logs</h1>
          <p>Review administrative and staff security events recorded by HUBIYE PRO.</p>
        </div>
      </header>
      <div className="um-toolbar">
        <label>
          <span>Search activity</span>
          <input
            onChange={(event) => {
              onSearchChange(event.target.value)
              setPage(1)
            }}
            placeholder="Event, actor, or resource"
            value={search}
          />
        </label>
      </div>
      {error && <div className="um-message is-error" role="alert"><AlertCircle size={16} /> {error}</div>}
      <article className="content-card um-table-card">
        <div className="section-heading">
          <div className="section-title">
            <span className="section-icon"><ClipboardList size={17} /></span>
            <div><h2>Staff activity</h2><p>Events are ordered newest first.</p></div>
          </div>
          <span className="table-count">{result.total} EVENTS</span>
        </div>
        {loading ? (
          <div className="um-loading">Loading audit events…</div>
        ) : result.items.length === 0 ? (
          <div className="empty-state"><p>No audit events match your search.</p></div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead><tr><th>EVENT</th><th>ACTOR</th><th>RESOURCE</th><th>DETAILS</th><th>DATE</th></tr></thead>
              <tbody>
                {result.items.map((item) => (
                  <tr key={item.id}>
                    <td><strong>{item.event_type}</strong></td>
                    <td>{item.actor_username || 'System'}</td>
                    <td>{item.resource_type ? `${item.resource_type}${item.resource_id ? ` · ${item.resource_id}` : ''}` : '—'}</td>
                    <td>{item.metadata ? <details><summary>View details</summary><pre>{JSON.stringify(item.metadata, null, 2)}</pre></details> : '—'}</td>
                    <td>{formatDate(item.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="um-pagination">
          <button disabled={page <= 1} onClick={() => setPage((value) => Math.max(1, value - 1))} type="button"><ChevronLeft size={15} /> Previous</button>
          <span>Page {page} of {pageCount}</span>
          <button disabled={page >= pageCount} onClick={() => setPage((value) => value + 1)} type="button">Next <ChevronRight size={15} /></button>
        </div>
      </article>
    </section>
  )
}
