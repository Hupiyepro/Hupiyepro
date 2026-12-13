import { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  BadgeDollarSign,
  CalendarDays,
  CheckCircle2,
  ClipboardCheck,
  FileImage,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import './PriceMonitoring.css'
import { useNotifications } from './notification-context.js'

const priceTypes = [
  ['MAXIMUM_RETAIL', 'Maximum retail price'],
  ['WHOLESALE', 'Wholesale price'],
  ['APPROVED_SELLING', 'Approved selling price'],
]

const TODAY = new Date().toISOString().slice(0, 10)

const reportStatuses = [
  'SUBMITTED',
  'UNDER_REVIEW',
  'INVESTIGATING',
  'VERIFIED',
  'ACTION_REQUIRED',
  'RESOLVED',
  'REJECTED',
]

function formatPrice(amount, currency) {
  const value = Number(amount)
  if (!Number.isFinite(value)) return 'Price unavailable'
  return `${currency || '—'} ${value.toFixed(2)}`
}

function statusLabel(status) {
  return (status || 'UNKNOWN').replaceAll('_', ' ')
}

function formatAdminDate(value) {
  if (!value) return 'Date unavailable'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleDateString('en-GB')
}

function formatAdminDateTime(value) {
  if (!value) return 'Date unavailable'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleString('en-GB')
}

function pricePeriodStatus(price) {
  if (price.status !== 'ACTIVE') return 'Inactive'
  const now = Date.now()
  const start = new Date(price.effective_from).getTime()
  if (!Number.isFinite(start)) return 'Date unavailable'
  if (start > now) return 'Scheduled'
  const end = price.effective_until ? new Date(price.effective_until).getTime() : null
  if (end !== null && Number.isFinite(end) && end <= now) return 'Expired'
  return 'Current'
}

function EmptyPanel({ children }) {
  return <p className="pm-stage5-empty">{children}</p>
}

function SummaryCard({ label, value, caption, icon: Icon }) {
  return (
    <article className="pm-stage5-summary">
      <span className="pm-stage5-summary-icon"><Icon size={19} /></span>
      <div><p>{label}</p><strong>{Number(value).toLocaleString()}</strong><small>{caption}</small></div>
    </article>
  )
}

function PriceChart({ title, data, color = '#16a34a', line = false }) {
  return (
    <article className="pm-stage5-panel pm-stage5-chart-panel">
      <div className="pm-stage5-panel-heading"><h2>{title}</h2><span>LIVE DATABASE</span></div>
      {data.length === 0 ? (
        <EmptyPanel>No records are available for this chart yet.</EmptyPanel>
      ) : (
        <div className="pm-stage5-chart">
          <ResponsiveContainer width="100%" height="100%">
            {line ? (
              <LineChart data={data} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                <CartesianGrid stroke="#edf1eb" strokeDasharray="3 5" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: '#778174', fontSize: 10 }} tickLine={false} axisLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#778174', fontSize: 10 }} tickLine={false} axisLine={false} width={34} />
                <Tooltip />
                <Line dataKey="count" name="Price changes" stroke={color} strokeWidth={2.5} dot={{ r: 3 }} />
              </LineChart>
            ) : (
              <BarChart data={data} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                <CartesianGrid stroke="#edf1eb" strokeDasharray="3 5" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: '#778174', fontSize: 10 }} tickLine={false} axisLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#778174', fontSize: 10 }} tickLine={false} axisLine={false} width={34} />
                <Tooltip />
                <Bar dataKey="count" name="Reports" fill={color} radius={[5, 5, 0, 0]} />
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      )}
    </article>
  )
}

export default function PriceMonitoring({
  apiRequest,
  onPageChange,
  page,
  session,
  setSession,
}) {
  const notifications = useNotifications()
  const [analytics, setAnalytics] = useState(null)
  const [products, setProducts] = useState(null)
  const [categories, setCategories] = useState(null)
  const [prices, setPrices] = useState([])
  const [reports, setReports] = useState([])
  const [officers, setOfficers] = useState(null)
  const [productsError, setProductsError] = useState('')
  const [categoriesError, setCategoriesError] = useState('')
  const [officersError, setOfficersError] = useState('')
  const [selectedReport, setSelectedReport] = useState(null)
  const [history, setHistory] = useState([])
  const [receiptPreview, setReceiptPreview] = useState('')
  const [filterStatus, setFilterStatus] = useState('')
  const [reportSearchDraft, setReportSearchDraft] = useState('')
  const [reportSearch, setReportSearch] = useState('')
  const [reportPage, setReportPage] = useState(1)
  const [reportResultTotal, setReportResultTotal] = useState(0)
  const [priceSearchDraft, setPriceSearchDraft] = useState('')
  const [priceSearch, setPriceSearch] = useState('')
  const [priceStatus, setPriceStatus] = useState('')
  const [priceType, setPriceType] = useState('')
  const [priceCategory, setPriceCategory] = useState('')
  const [pricePage, setPricePage] = useState(1)
  const [priceTotal, setPriceTotal] = useState(0)
  const [reload, setReload] = useState(0)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [priceForm, setPriceForm] = useState({
    product_id: '',
    price_type: 'MAXIMUM_RETAIL',
    amount: '',
    currency: '',
    effective_from: TODAY,
    effective_until: '',
  })
  const [reportForm, setReportForm] = useState({
    status: 'SUBMITTED',
    assigned_to_user_id: '',
    investigation_note: '',
    investigation_outcome: '',
  })

  useEffect(() => {
    let active = true
    async function load() {
      setError('')
      setLoading(true)
      try {
        if (page === 'prices') {
          const params = new URLSearchParams({ page: String(pricePage), page_size: '25' })
          if (priceSearch) params.set('search', priceSearch)
          if (priceStatus) params.set('status', priceStatus)
          if (priceType) params.set('price_type', priceType)
          if (priceCategory) params.set('category_id', priceCategory)
          const priceResult = await apiRequest(`/admin/prices?${params}`, {}, session, setSession)
          if (!active) return
          setPrices(priceResult.payload.items)
          setPriceTotal(priceResult.payload.total)
        } else {
          const params = new URLSearchParams({ page: String(reportPage), page_size: '25' })
          if (filterStatus) params.set('status', filterStatus)
          if (reportSearch) params.set('search', reportSearch)
          const reportResult = await apiRequest(`/admin/price-reports?${params}`, {}, session, setSession)
          if (!active) return
          setReports(reportResult.payload.items)
          setReportResultTotal(reportResult.payload.total)
          setSelectedReport((current) => current
            ? reportResult.payload.items.find((item) => item.id === current.id) ?? current
            : current)
        }
      } catch (requestError) {
        if (active) setError(requestError.message)
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => { active = false }
  }, [
    apiRequest,
    filterStatus,
    page,
    priceCategory,
    pricePage,
    priceSearch,
    priceStatus,
    priceType,
    reload,
    reportPage,
    reportSearch,
    session,
    setSession,
  ])

  useEffect(() => {
    let active = true
    apiRequest('/admin/price-analytics', {}, session, setSession)
      .then(({ payload }) => {
        if (active) setAnalytics(payload)
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
    return () => { active = false }
  }, [apiRequest, page, reload, session, setSession])

  useEffect(() => {
    if (page !== 'prices' || products !== null) return undefined
    let active = true
    apiRequest('/admin/price-products', {}, session, setSession)
      .then(({ payload }) => {
        if (active) {
          setProducts(payload)
          setProductsError('')
        }
      })
      .catch((requestError) => {
        if (active) {
          setProductsError(requestError.message)
          setError(requestError.message)
        }
      })
    return () => { active = false }
  }, [apiRequest, page, products, reload, session, setSession])

  useEffect(() => {
    if (page !== 'prices' || categories !== null) return undefined
    let active = true
    apiRequest('/admin/products/categories', {}, session, setSession)
      .then(({ payload }) => {
        if (active) {
          setCategories(payload)
          setCategoriesError('')
        }
      })
      .catch((requestError) => {
        if (active) {
          setCategoriesError(requestError.message)
          setError(requestError.message)
        }
      })
    return () => { active = false }
  }, [apiRequest, categories, page, reload, session, setSession])

  useEffect(() => {
    if (page !== 'priceReports' || officers !== null) return undefined
    let active = true
    apiRequest('/admin/officers', {}, session, setSession)
      .then(({ payload }) => {
        if (active) {
          setOfficers(payload)
          setOfficersError('')
        }
      })
      .catch((requestError) => {
        if (active) {
          setOfficersError(requestError.message)
          setError(requestError.message)
        }
      })
    return () => { active = false }
  }, [apiRequest, officers, page, reload, session, setSession])

  useEffect(() => () => {
    if (receiptPreview) URL.revokeObjectURL(receiptPreview)
  }, [receiptPreview])

  const heading = page === 'prices' ? 'Official price control' : 'Customer price reports'
  const reportCounts = useMemo(
    () => Object.fromEntries((analytics?.reports_by_status ?? []).map(({ name, count }) => [name, count])),
    [analytics],
  )
  const priceCategories = categories ?? []
  const productOptions = products ?? []
  const officerOptions = officers ?? []
  const productsLoading = products === null && !productsError
  const categoriesLoading = categories === null && !categoriesError
  const officersLoading = officers === null && !officersError

  function applyPriceSearch(event) {
    event.preventDefault()
    setPricePage(1)
    setPriceSearch(priceSearchDraft.trim())
  }

  function applyReportSearch(event) {
    event.preventDefault()
    setReportPage(1)
    setReportSearch(reportSearchDraft.trim())
  }

  async function submitPrice(event) {
    event.preventDefault()
    if (busy) return
    setError('')
    setNotice('')
    setBusy(true)
    try {
      await apiRequest('/admin/prices', {
        method: 'POST',
        body: JSON.stringify({
          ...priceForm,
          amount: priceForm.amount,
          currency: priceForm.currency.trim().toUpperCase(),
          effective_until: priceForm.effective_until || null,
        }),
      }, session, setSession)
      setNotice('A new price-history record has been created.')
      notifications.success('Price saved successfully!', 'The official price record has been published.')
      setPriceForm((current) => ({ ...current, amount: '', effective_until: '' }))
      setReload((current) => current + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to save price', requestError.message || 'Please check the required fields and try again.')
    } finally {
      setBusy(false)
    }
  }

  async function changePriceStatus(price) {
    if (busy) return
    setError('')
    setNotice('')
    setBusy(true)
    try {
      await apiRequest(`/admin/prices/${price.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: price.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' }),
      }, session, setSession)
      setNotice('Price record status updated. Historical amounts remain preserved.')
      notifications.success('Price updated successfully!', 'The price record status has been saved.')
      setReload((current) => current + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to update price', requestError.message || 'Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function openReport(report) {
    setError('')
    setNotice('')
    setSelectedReport(report)
    setHistory([])
    setReceiptPreview('')
    setReportForm({
      status: report.status,
      assigned_to_user_id: report.assigned_to_user_id ?? '',
      investigation_note: '',
      investigation_outcome: report.investigation_outcome ?? '',
    })
    if (report.receipt_url) {
      try {
        const { payload } = await apiRequest(
          report.receipt_url,
          { responseType: 'blob' },
          session,
          setSession,
        )
        setReceiptPreview(URL.createObjectURL(payload))
      } catch (requestError) {
        setError(requestError.message)
      }
    }
    try {
      const historyResult = await apiRequest(
        `/admin/price-reports/${report.id}/history`,
        {},
        session,
        setSession,
      )
      setHistory(historyResult.payload)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function saveReportUpdate(event) {
    event.preventDefault()
    if (!selectedReport) return
    if (busy) return
    setError('')
    setNotice('')
    setBusy(true)
    const body = {}
    if (reportForm.status !== selectedReport.status) body.status = reportForm.status
    if (reportForm.assigned_to_user_id !== (selectedReport.assigned_to_user_id ?? '')) {
      body.assigned_to_user_id = reportForm.assigned_to_user_id || null
    }
    if (reportForm.investigation_note.trim()) body.investigation_note = reportForm.investigation_note.trim()
    if (reportForm.investigation_outcome.trim() !== (selectedReport.investigation_outcome ?? '')) {
      if (reportForm.investigation_outcome.trim()) body.investigation_outcome = reportForm.investigation_outcome.trim()
    }
    if (Object.keys(body).length === 0) {
      setError('Choose a status, officer, note, or outcome change first.')
      notifications.warning('No changes to save', 'Choose a status, officer, note, or outcome change first.')
      setBusy(false)
      return
    }
    try {
      await apiRequest(`/admin/price-reports/${selectedReport.id}`, {
        method: 'PATCH',
        body: JSON.stringify(body),
      }, session, setSession)
      notifications.success('Customer report updated successfully!', 'The report changes were saved to investigation history.')
      setReportForm((current) => ({ ...current, investigation_note: '' }))
      setReload((current) => current + 1)
      try {
        const historyResult = await apiRequest(
          `/admin/price-reports/${selectedReport.id}/history`,
          {},
          session,
          setSession,
        )
        setHistory(historyResult.payload)
        setNotice('Investigation update recorded in the report history.')
      } catch (refreshError) {
        notifications.warning(
          'Report saved',
          'The report was updated, but the latest history could not be refreshed.',
        )
        setError(refreshError.message)
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to update customer report', requestError.message || 'Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function downloadReceipt() {
    if (!selectedReport?.receipt_url) return
    setError('')
    try {
      const { payload } = await apiRequest(
        selectedReport.receipt_url,
        { responseType: 'blob' },
        session,
        setSession,
      )
      setReceiptPreview(URL.createObjectURL(payload))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <section className="pm-stage5">
      <div className="pm-stage5-heading">
        <div>
          <span className="pm-stage5-eyebrow">GOVERNMENT PRICE MONITORING</span>
          <h1>{heading}</h1>
          <p>Publish transparent official prices and support evidence-based investigations.</p>
        </div>
        <div className="pm-stage5-heading-actions">
          <button className="pm-stage5-button pm-stage5-button-light" onClick={() => onPageChange(page === 'prices' ? 'priceReports' : 'prices')} type="button">
            {page === 'prices' ? <><ClipboardCheck size={16} /> Customer reports</> : <><BadgeDollarSign size={16} /> Price records</>}
          </button>
          <button aria-label="Refresh price monitoring data" className="pm-stage5-icon-button" onClick={() => setReload((current) => current + 1)} type="button"><RefreshCw size={17} /></button>
        </div>
      </div>

      {error && (
        <div className="pm-stage5-message is-error" role="alert">
          <AlertCircle size={16} />
          {error}
          <button className="pm-stage5-text-button" onClick={() => setReload((current) => current + 1)} type="button">Retry</button>
        </div>
      )}
      {notice && <div className="pm-stage5-message" role="status"><CheckCircle2 size={16} />{notice}</div>}

      {analytics && (
        <div className="pm-stage5-summary-grid">
          <SummaryCard caption="Products with a current published price" icon={BadgeDollarSign} label="Priced products" value={analytics.products_with_active_prices} />
          <SummaryCard caption="New price records · past 30 days" icon={CalendarDays} label="Price changes" value={analytics.price_changes_30_days} />
          <SummaryCard caption="All submitted price concerns" icon={ClipboardCheck} label="Customer reports" value={analytics.customer_price_reports} />
          <SummaryCard caption="Unresolved investigation queue" icon={ShieldCheck} label="Awaiting review" value={analytics.reports_awaiting_investigation} />
        </div>
      )}

      {page === 'prices' ? (
        <>
          <article className="pm-stage5-panel pm-stage5-form-panel">
            <div className="pm-stage5-panel-heading"><div><h2>Publish an official price</h2><p>Each submission adds a new record; prior prices stay in history.</p></div></div>
            <form className="pm-stage5-form" onSubmit={submitPrice}>
              <label>Product<select disabled={productsLoading || Boolean(productsError)} onChange={(event) => setPriceForm({ ...priceForm, product_id: event.target.value })} required value={priceForm.product_id}><option value="">{productsLoading ? 'Loading products…' : productsError ? 'Products unavailable' : 'Choose a product'}</option>{productOptions.map((product) => <option key={product.id} value={product.id}>{product.name} — {product.product_code} · {product.category_name} ({statusLabel(product.approval_status)})</option>)}</select></label>
              <label>Price type<select onChange={(event) => setPriceForm({ ...priceForm, price_type: event.target.value })} value={priceForm.price_type}>{priceTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
              <label>Official amount<input min="0.01" name="amount" onChange={(event) => setPriceForm({ ...priceForm, amount: event.target.value })} required step="0.01" type="number" value={priceForm.amount} /></label>
              <label>Currency code<input autoCapitalize="characters" maxLength="3" onChange={(event) => setPriceForm({ ...priceForm, currency: event.target.value.toUpperCase() })} pattern="[A-Z]{3}" placeholder="e.g. SOS" required value={priceForm.currency} /></label>
              <label>Effective from<input onChange={(event) => setPriceForm({ ...priceForm, effective_from: event.target.value })} required type="date" value={priceForm.effective_from} /></label>
              <label>Expires on <span>(optional)</span><input onChange={(event) => setPriceForm({ ...priceForm, effective_until: event.target.value })} type="date" value={priceForm.effective_until} /></label>
              <button className="pm-stage5-button" disabled={busy || productsLoading || productOptions.length === 0} type="submit">{busy ? 'Saving…' : 'Publish price record'}</button>
            </form>
            {!productsLoading && !productsError && productOptions.length === 0 && <EmptyPanel>Register an active product before publishing a price.</EmptyPanel>}
          </article>
          <article className="pm-stage5-panel">
            <div className="pm-stage5-panel-heading"><div><h2>Price history</h2><p>Records are retained when a price expires, changes, or is deactivated.</p></div><span>{priceTotal.toLocaleString()} RECORDS</span></div>
            <form className="pm-stage5-filters" onSubmit={applyPriceSearch}>
              <label>Search products or category<input aria-label="Search prices by product or category" maxLength={180} onChange={(event) => setPriceSearchDraft(event.target.value)} placeholder="Product name or code" value={priceSearchDraft} /></label>
              <label>Category<select disabled={categoriesLoading || Boolean(categoriesError)} onChange={(event) => { setPricePage(1); setPriceCategory(event.target.value) }} value={priceCategory}><option value="">{categoriesLoading ? 'Loading categories…' : categoriesError ? 'Categories unavailable' : 'All categories'}</option>{priceCategories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select></label>
              <label>Price type<select onChange={(event) => { setPricePage(1); setPriceType(event.target.value) }} value={priceType}><option value="">All types</option>{priceTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
              <label>Status<select onChange={(event) => { setPricePage(1); setPriceStatus(event.target.value) }} value={priceStatus}><option value="">All statuses</option><option value="ACTIVE">Active</option><option value="INACTIVE">Inactive</option></select></label>
              <button className="pm-stage5-button pm-stage5-button-light" type="submit">Search</button>
            </form>
            {loading ? <EmptyPanel>Loading price records…</EmptyPanel> : prices.length === 0 ? <EmptyPanel>{priceSearch || priceStatus || priceType || priceCategory ? 'No price records match these filters.' : 'No official prices have been recorded.'}</EmptyPanel> : (
              <div className="pm-stage5-table-scroll">
                <table className="pm-stage5-table">
                  <thead><tr><th>PRODUCT</th><th>PRICE TYPE</th><th>AMOUNT</th><th>EFFECTIVE PERIOD</th><th>STATUS</th><th /></tr></thead>
                  <tbody>{prices.map((price) => (
                    <tr key={price.id}>
                      <td><strong>{price.product_name}</strong><small>{price.product_code} · {price.category_name}</small></td>
                      <td>{priceTypes.find(([value]) => value === price.price_type)?.[1] ?? statusLabel(price.price_type)}</td>
                      <td><strong>{formatPrice(price.amount, price.currency)}</strong></td>
                      <td>{formatAdminDate(price.effective_from)}<small>{price.effective_until ? `Until ${formatAdminDate(price.effective_until)}` : 'No expiration date'}</small></td>
                      <td><span className={`pm-stage5-status ${price.status === 'ACTIVE' ? 'is-active' : ''}`}>{statusLabel(price.status)}</span><small>{pricePeriodStatus(price)}</small></td>
                      <td><button className="pm-stage5-text-button" disabled={busy} onClick={() => changePriceStatus(price)} type="button">{price.status === 'ACTIVE' ? 'Deactivate' : 'Reactivate'}</button></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
            {!loading && prices.length > 0 && (
              <div className="pm-stage5-pagination">
                <span>Showing {(pricePage - 1) * 25 + 1}–{Math.min(pricePage * 25, priceTotal)} of {priceTotal.toLocaleString()}</span>
                <div>
                  <button disabled={pricePage <= 1} onClick={() => setPricePage((current) => current - 1)} type="button">Previous</button>
                  <span>Page {pricePage} of {Math.max(1, Math.ceil(priceTotal / 25))}</span>
                  <button disabled={pricePage >= Math.ceil(priceTotal / 25)} onClick={() => setPricePage((current) => current + 1)} type="button">Next</button>
                </div>
              </div>
            )}
          </article>
          {analytics && <div className="pm-stage5-chart-grid"><PriceChart data={analytics.price_changes_by_day} line title="Price changes · past 30 days" /><PriceChart color="#69b982" data={analytics.reports_by_category} title="Customer reports by category" /></div>}
        </>
      ) : (
        <>
          {analytics && (
            <div className="pm-stage5-chart-grid">
              <PriceChart data={analytics.reports_by_city} title="Reports by city or region" />
              <PriceChart color="#22a35a" data={analytics.reports_by_category} title="Reports by product category" />
              <PriceChart color="#6eb88a" data={analytics.reports_by_status} title="Reports by status" />
              <SummaryCard caption="Reports with a recorded verification date" icon={CheckCircle2} label="Verified overpricing cases" value={analytics.verified_overpricing_cases} />
            </div>
          )}
          <form className="pm-stage5-filters" onSubmit={applyReportSearch}>
            <label>Search reports<input aria-label="Search customer price reports" maxLength={180} onChange={(event) => setReportSearchDraft(event.target.value)} placeholder="Product, seller, customer, or description" value={reportSearchDraft} /></label>
            <button className="pm-stage5-button pm-stage5-button-light" type="submit">Search</button>
          </form>
          <article className="pm-stage5-panel">
            <div className="pm-stage5-panel-heading"><div><h2>Investigation queue</h2><p>Receipt evidence and case notes are available only to government administrators.</p></div><label className="pm-stage5-filter">Status<select onChange={(event) => { setReportPage(1); setFilterStatus(event.target.value) }} value={filterStatus}><option value="">All statuses</option>{reportStatuses.map((status) => <option key={status} value={status}>{statusLabel(status)} · {reportCounts[status] ?? 0}</option>)}</select></label></div>
            {loading ? <EmptyPanel>Loading customer price reports…</EmptyPanel> : reports.length === 0 ? <EmptyPanel>{reportSearch || filterStatus ? 'No customer price reports match these filters.' : 'No customer price reports have been submitted.'}</EmptyPanel> : (
              <div className="pm-stage5-table-scroll">
                <table className="pm-stage5-table">
                  <thead><tr><th>PRODUCT / SELLER</th><th>LOCATION</th><th>OFFICIAL PRICE</th><th>REPORTED PRICE</th><th>STATUS</th><th /></tr></thead>
                  <tbody>{reports.map((report) => (
                    <tr key={report.id}>
                      <td><strong>{report.product_name}</strong><small>{report.seller_name} · {report.reporter_name || 'Customer'}</small></td>
                      <td>{report.city || report.region || '—'}<small>{formatAdminDate(report.report_date)}</small></td>
                      <td>{report.official_price_snapshot == null ? 'Not published' : formatPrice(report.official_price_snapshot, report.official_price_currency)}</td>
                      <td><strong>{formatPrice(report.actual_price, report.currency)}</strong></td>
                      <td><span className={`pm-stage5-status status-${report.status.toLowerCase()}`}>{statusLabel(report.status)}</span></td>
                      <td><button className="pm-stage5-text-button" onClick={() => openReport(report)} type="button">Review</button></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
            {!loading && reports.length > 0 && (
              <div className="pm-stage5-pagination">
                <span>Showing {(reportPage - 1) * 25 + 1}–{Math.min(reportPage * 25, reportResultTotal)} of {reportResultTotal.toLocaleString()}</span>
                <div>
                  <button disabled={reportPage <= 1} onClick={() => setReportPage((current) => current - 1)} type="button">Previous</button>
                  <span>Page {reportPage} of {Math.max(1, Math.ceil(reportResultTotal / 25))}</span>
                  <button disabled={reportPage >= Math.ceil(reportResultTotal / 25)} onClick={() => setReportPage((current) => current + 1)} type="button">Next</button>
                </div>
              </div>
            )}
          </article>

          {selectedReport && (
            <div className="pm-stage5-review-backdrop" onClick={() => { setSelectedReport(null); setReceiptPreview('') }} role="presentation">
              <section aria-label={`Review ${selectedReport.product_name} price report`} aria-modal="true" className="pm-stage5-review-dialog" onClick={(event) => event.stopPropagation()} role="dialog">
                <div className="pm-stage5-panel-heading"><div><span className="pm-stage5-eyebrow">INVESTIGATION RECORD</span><h2>{selectedReport.product_name}</h2></div><button aria-label="Close report review" className="pm-stage5-icon-button" onClick={() => { setSelectedReport(null); setReceiptPreview('') }} type="button">×</button></div>
                <dl className="pm-stage5-report-facts">
                  <div><dt>Seller</dt><dd>{selectedReport.seller_name}</dd></div>
                  <div><dt>Location</dt><dd>{selectedReport.city || selectedReport.region || 'Not provided'}</dd></div>
                  <div><dt>Customer-reported price</dt><dd>{formatPrice(selectedReport.actual_price, selectedReport.currency)}</dd></div>
                  <div><dt>Official maximum retail price</dt><dd>{selectedReport.official_price_snapshot == null ? 'Not published' : formatPrice(selectedReport.official_price_snapshot, selectedReport.official_price_currency)}</dd></div>
                  <div className="pm-stage5-fact-wide"><dt>Customer description</dt><dd>{selectedReport.description}</dd></div>
                </dl>
                {selectedReport.receipt_url && (
                  <div className="pm-stage5-receipt">
                    <div className="pm-stage5-panel-heading"><h3><FileImage size={16} /> Receipt evidence</h3><button className="pm-stage5-text-button" onClick={downloadReceipt} type="button">Load receipt securely</button></div>
                    {receiptPreview ? <img alt="Customer-submitted receipt evidence" src={receiptPreview} /> : <p>The receipt has not been loaded into this review session.</p>}
                  </div>
                )}
                <form className="pm-stage5-form pm-stage5-review-form" onSubmit={saveReportUpdate}>
                  <label>Status<select onChange={(event) => setReportForm({ ...reportForm, status: event.target.value })} value={reportForm.status}>{reportStatuses.map((status) => <option key={status} value={status}>{statusLabel(status)}</option>)}</select></label>
                  <label>Responsible officer<select disabled={officersLoading || Boolean(officersError)} onChange={(event) => setReportForm({ ...reportForm, assigned_to_user_id: event.target.value })} value={reportForm.assigned_to_user_id}><option value="">{officersLoading ? 'Loading officers…' : officersError ? 'Officers unavailable' : 'Unassigned'}</option>{officerOptions.map((officer) => <option key={officer.id} value={officer.id}>{officer.username}</option>)}</select></label>
                  <label className="pm-stage5-form-wide">Investigation note<textarea maxLength="4000" onChange={(event) => setReportForm({ ...reportForm, investigation_note: event.target.value })} value={reportForm.investigation_note} /></label>
                  <label className="pm-stage5-form-wide">Investigation outcome<textarea maxLength="4000" onChange={(event) => setReportForm({ ...reportForm, investigation_outcome: event.target.value })} value={reportForm.investigation_outcome} /></label>
                  <button className="pm-stage5-button" disabled={busy} type="submit">{busy ? 'Saving…' : 'Save investigation update'}</button>
                </form>
                <div className="pm-stage5-history">
                  <h3>Audit history</h3>
                  {history.length ? history.map((entry) => (
                    <div key={entry.id}><strong>{statusLabel(entry.event_type)}</strong><small>{entry.actor_username || 'System'} · {formatAdminDateTime(entry.created_at)}</small>{entry.previous_status && <span>{statusLabel(entry.previous_status)} → {statusLabel(entry.new_status)}</span>}{entry.note && <p>{entry.note}</p>}{entry.investigation_outcome && <p>{entry.investigation_outcome}</p>}</div>
                  )) : <EmptyPanel>Investigation history will appear here.</EmptyPanel>}
                </div>
                {busy && <span className="pm-stage5-busy"><LoaderCircle className="spin" size={14} /> Saving data…</span>}
              </section>
            </div>
          )}
        </>
      )}

      <p className="pm-stage5-limitation">HUBIYE publishes official price records and supports investigations. It cannot automatically prevent a retailer from charging a different price; enforcement requires inspections or retailer/POS integration.</p>
    </section>
  )
}
