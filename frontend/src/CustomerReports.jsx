import { useEffect, useState } from 'react'
import { AlertCircle, RefreshCw, Search } from 'lucide-react'
import './CustomerReports.css'

const pageSize = 25
const reportStatuses = ['OPEN', 'IN_REVIEW', 'RESOLVED', 'DISMISSED']
const reportTypes = ['PRODUCT_QUALITY', 'COUNTERFEIT_SUSPECTED', 'PRICE_CONCERN', 'OTHER']

function statusLabel(status) {
  return String(status ?? 'Unknown').replaceAll('_', ' ')
}

function formatDate(value) {
  if (!value) return 'Date unavailable'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleString()
}

export default function CustomerReports({ apiRequest, session, setSession }) {
  const [result, setResult] = useState({ items: [], page: 1, page_size: pageSize, total: 0 })
  const [filters, setFilters] = useState({ search: '', status: '', report_type: '' })
  const [appliedFilters, setAppliedFilters] = useState(filters)
  const [page, setPage] = useState(1)
  const [reload, setReload] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setError('')
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
      })
      if (appliedFilters.search) params.set('search', appliedFilters.search)
      if (appliedFilters.status) params.set('status', appliedFilters.status)
      if (appliedFilters.report_type) params.set('report_type', appliedFilters.report_type)
      try {
        const { payload } = await apiRequest(
          `/admin/customer-reports?${params}`,
          {},
          session,
          setSession,
        )
        if (active) setResult(payload)
      } catch (requestError) {
        if (active) setError(requestError.message)
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => { active = false }
  }, [apiRequest, appliedFilters, page, reload, session, setSession])

  function applyFilters(event) {
    event.preventDefault()
    setPage(1)
    setAppliedFilters({
      search: filters.search.trim(),
      status: filters.status,
      report_type: filters.report_type,
    })
  }

  function clearFilters() {
    const emptyFilters = { search: '', status: '', report_type: '' }
    setFilters(emptyFilters)
    setAppliedFilters(emptyFilters)
    setPage(1)
  }

  const pageCount = Math.max(1, Math.ceil(result.total / pageSize))
  const firstItem = result.total === 0 ? 0 : (page - 1) * pageSize + 1
  const lastItem = Math.min(page * pageSize, result.total)

  return (
    <section className="customer-reports-page">
      <header className="customer-reports-heading">
        <div>
          <span className="customer-reports-eyebrow">GOVERNMENT CUSTOMER CARE</span>
          <h1>Customer reports</h1>
          <p>Review submitted product and service reports from the existing report records.</p>
        </div>
        <button
          aria-label="Refresh customer reports"
          className="customer-reports-refresh"
          onClick={() => setReload((value) => value + 1)}
          type="button"
        >
          <RefreshCw size={17} />
          <span>Refresh</span>
        </button>
      </header>

      <form className="customer-reports-filters" onSubmit={applyFilters}>
        <label>
          Search reports
          <span className="customer-reports-search">
            <Search aria-hidden="true" size={16} />
            <input
              maxLength={180}
              onChange={(event) => setFilters({ ...filters, search: event.target.value })}
              placeholder="Type, description, product, or customer"
              value={filters.search}
            />
          </span>
        </label>
        <label>
          Status
          <select
            onChange={(event) => setFilters({ ...filters, status: event.target.value })}
            value={filters.status}
          >
            <option value="">All statuses</option>
            {reportStatuses.map((status) => (
              <option key={status} value={status}>{statusLabel(status)}</option>
            ))}
          </select>
        </label>
        <label>
          Report type
          <select
            onChange={(event) => setFilters({ ...filters, report_type: event.target.value })}
            value={filters.report_type}
          >
            <option value="">All types</option>
            {reportTypes.map((type) => (
              <option key={type} value={type}>{statusLabel(type)}</option>
            ))}
          </select>
        </label>
        <div className="customer-reports-filter-actions">
          <button className="customer-reports-primary" type="submit">Apply filters</button>
          <button className="customer-reports-secondary" onClick={clearFilters} type="button">Clear</button>
        </div>
      </form>

      {error && (
        <div className="customer-reports-error" role="alert">
          <AlertCircle size={17} />
          <span>{error}</span>
          <button onClick={() => setReload((value) => value + 1)} type="button">Retry</button>
        </div>
      )}

      <div aria-live="polite" className="customer-reports-card">
        <div className="customer-reports-card-heading">
          <div>
            <h2>Submitted reports</h2>
            <p>Newest submissions appear first.</p>
          </div>
          <span>{result.total.toLocaleString()} RECORDS</span>
        </div>

        {loading ? (
          <div className="customer-reports-state" role="status">Loading customer reports…</div>
        ) : error ? (
          <div className="customer-reports-state">Reports could not be loaded. Retry to try again.</div>
        ) : result.items.length === 0 ? (
          <div className="customer-reports-state">
            {appliedFilters.search || appliedFilters.status || appliedFilters.report_type
              ? 'No reports match these filters.'
              : 'No customer reports have been submitted.'}
          </div>
        ) : (
          <>
            <div className="customer-reports-table-wrap">
              <table className="customer-reports-table">
                <thead>
                  <tr>
                    <th>CUSTOMER</th>
                    <th>REPORT TYPE</th>
                    <th>PRODUCT</th>
                    <th>DESCRIPTION</th>
                    <th>STATUS</th>
                    <th>SUBMITTED</th>
                  </tr>
                </thead>
                <tbody>
                  {result.items.map((report) => (
                    <tr key={report.id}>
                      <td>
                        <strong>{report.customer_name || 'Customer unavailable'}</strong>
                        {report.customer_phone && <small>{report.customer_phone}</small>}
                      </td>
                      <td>{statusLabel(report.report_type)}</td>
                      <td>{report.product_name || 'General report'}</td>
                      <td className="customer-reports-description">{report.description}</td>
                      <td><span className={`customer-report-status status-${report.status.toLowerCase()}`}>{statusLabel(report.status)}</span></td>
                      <td>{formatDate(report.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <footer className="customer-reports-pagination">
              <span>Showing {firstItem}–{lastItem} of {result.total.toLocaleString()}</span>
              <div>
                <button disabled={page <= 1 || loading} onClick={() => setPage((value) => value - 1)} type="button">Previous</button>
                <span>Page {page} of {pageCount}</span>
                <button disabled={page >= pageCount || loading} onClick={() => setPage((value) => value + 1)} type="button">Next</button>
              </div>
            </footer>
          </>
        )}
      </div>
    </section>
  )
}
