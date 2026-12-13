import { useEffect, useRef, useState } from 'react'
import { ArrowDownToLine, FileSearch, Printer, RefreshCw, ShieldCheck } from 'lucide-react'
import './ProductQrPrinting.css'

const endpoint = '/admin/product-qr-printing'

function buildQuery(filters) {
  const params = new URLSearchParams({
    from_date: filters.fromDate,
    to_date: filters.toDate,
  })
  if (filters.categoryId) params.set('category_id', filters.categoryId)
  if (filters.manufacturerId) params.set('manufacturer_id', filters.manufacturerId)
  if (filters.productSearch.trim()) params.set('product_search', filters.productSearch.trim())
  return params.toString()
}

function formatRegistrationDate(value) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeZone: 'Africa/Mogadishu',
  }).format(new Date(value))
}

export default function ProductQrPrinting({ apiRequest, session, setSession }) {
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [manufacturerId, setManufacturerId] = useState('')
  const [productSearch, setProductSearch] = useState('')
  const [categories, setCategories] = useState([])
  const [manufacturers, setManufacturers] = useState([])
  const [records, setRecords] = useState([])
  const [pdfUrl, setPdfUrl] = useState('')
  const [previewOpen, setPreviewOpen] = useState(false)
  const [previewReady, setPreviewReady] = useState(false)
  const [busy, setBusy] = useState(false)
  const [noMatches, setNoMatches] = useState(false)
  const [error, setError] = useState('')
  const previewFrame = useRef(null)

  useEffect(() => {
    let active = true
    async function loadOptions() {
      try {
        const [categoryResult, manufacturerResult] = await Promise.all([
          apiRequest('/admin/products/categories?include_inactive=true', {}, session, setSession),
          apiRequest('/admin/products/manufacturers?include_inactive=true', {}, session, setSession),
        ])
        if (active) {
          setCategories(categoryResult.payload)
          setManufacturers(manufacturerResult.payload)
        }
      } catch (requestError) {
        if (active) setError(requestError.message)
      }
    }
    loadOptions()
    return () => { active = false }
  }, [apiRequest, session, setSession])

  useEffect(() => {
    if (!pdfUrl) return undefined
    return () => URL.revokeObjectURL(pdfUrl)
  }, [pdfUrl])

  function invalidateResults() {
    setRecords([])
    setPdfUrl('')
    setPreviewOpen(false)
    setPreviewReady(false)
    setNoMatches(false)
    setError('')
  }

  async function preparePdf(showPreview) {
    setError('')
    setNoMatches(false)
    setPreviewReady(false)
    if (!fromDate || !toDate) {
      setError('Choose both a From Date and a To Date.')
      return
    }
    if (fromDate > toDate) {
      setError('From Date must be on or before To Date.')
      return
    }

    setBusy(true)
    setRecords([])
    setPdfUrl('')
    setPreviewOpen(false)
    const query = buildQuery({ fromDate, toDate, categoryId, manufacturerId, productSearch })
    try {
      const recordResult = await apiRequest(
        `${endpoint}/records?${query}`,
        {},
        session,
        setSession,
      )
      setRecords(recordResult.payload)
      if (recordResult.payload.length === 0) {
        setNoMatches(true)
        return
      }
      const pdfResult = await apiRequest(
        `${endpoint}.pdf?${query}`,
        { responseType: 'blob' },
        session,
        setSession,
      )
      setPdfUrl(URL.createObjectURL(pdfResult.payload))
      setPreviewOpen(showPreview)
      setPreviewReady(false)
    } catch (requestError) {
      setError(requestError.message || 'The QR label PDF could not be generated.')
    } finally {
      setBusy(false)
    }
  }

  function downloadPdf() {
    if (!pdfUrl) return
    const link = document.createElement('a')
    link.href = pdfUrl
    link.download = 'hubiye-product-qr-labels.pdf'
    link.click()
  }

  function printPdf() {
    if (previewReady) previewFrame.current?.contentWindow?.print()
  }

  return (
    <section className="pm-shell qr-print-shell">
      <header className="pm-page-header">
        <div>
          <div className="pm-breadcrumb"><span>GOVERNMENT PORTAL</span><span aria-hidden="true">›</span><span>PRODUCTS</span></div>
          <h1>Product QR Code Printing</h1>
          <p>Prepare existing product QR labels registered during a selected date range.</p>
        </div>
      </header>

      <article className="pm-card qr-print-card">
        <div className="pm-card-heading">
          <span className="pm-card-icon"><Printer size={18} /></span>
          <div>
            <h2>Choose products to print</h2>
            <p>Dates are inclusive and use the QR registration date in East Africa Time. Existing non-revoked codes are included; inactive codes become verifiable only after approval.</p>
          </div>
        </div>

        <div className="qr-print-filters">
          <label>
            From Date
            <input onChange={(event) => { setFromDate(event.target.value); invalidateResults() }} required type="date" value={fromDate} />
          </label>
          <label>
            To Date
            <input onChange={(event) => { setToDate(event.target.value); invalidateResults() }} required type="date" value={toDate} />
          </label>
          <label>
            Product Category
            <select onChange={(event) => { setCategoryId(event.target.value); invalidateResults() }} value={categoryId}>
              <option value="">All categories</option>
              {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
            </select>
          </label>
          <label>
            Manufacturer
            <select onChange={(event) => { setManufacturerId(event.target.value); invalidateResults() }} value={manufacturerId}>
              <option value="">All manufacturers</option>
              {manufacturers.map((manufacturer) => <option key={manufacturer.id} value={manufacturer.id}>{manufacturer.name}</option>)}
            </select>
          </label>
          <label className="qr-print-search">
            Product Search
            <input
              maxLength={120}
              onChange={(event) => { setProductSearch(event.target.value); invalidateResults() }}
              placeholder="Name, serial, code, brand, category or manufacturer"
              type="search"
              value={productSearch}
            />
          </label>
        </div>

        {error && <p className="qr-print-message qr-print-error" role="alert">{error}</p>}
        {noMatches && <p className="qr-print-message qr-print-empty" role="status">No non-revoked product QR codes match the selected filters.</p>}

        <div className="qr-print-actions">
          <button className="pm-button pm-button-primary" disabled={busy} onClick={() => preparePdf(true)} type="button">
            <FileSearch size={16} /> {busy ? 'Preparing PDF…' : 'Preview PDF'}
          </button>
          <button className="pm-button pm-button-secondary" disabled={busy} onClick={() => preparePdf(false)} type="button">
            <RefreshCw size={15} /> Generate PDF
          </button>
          <button className="pm-button pm-button-secondary" disabled={!pdfUrl} onClick={downloadPdf} type="button">
            <ArrowDownToLine size={15} /> Download PDF
          </button>
          <button className="pm-button pm-button-secondary" disabled={!previewReady} onClick={printPdf} type="button">
            <Printer size={15} /> Print
          </button>
        </div>

        {records.length > 0 && (
          <div className="qr-print-results">
            <div className="qr-print-result-heading">
              <strong>{records.length.toLocaleString()} printable QR {records.length === 1 ? 'label' : 'labels'}</strong>
              <span>{Math.ceil(records.length / 12)} A4 {Math.ceil(records.length / 12) === 1 ? 'page' : 'pages'} · 12 labels per full page</span>
            </div>
            <div className="qr-print-table-wrap">
              <table className="pm-table qr-print-table">
                <thead><tr><th>Serial number</th><th>QR status</th><th>Product</th><th>Product code</th><th>Category</th><th>Manufacturer</th><th>QR registered</th></tr></thead>
                <tbody>
                  {records.map((record) => (
                    <tr key={record.qr_id}>
                      <td><strong>{record.serial_number}</strong></td>
                      <td>{record.qr_active ? 'Active' : 'Awaiting approval'}</td>
                      <td>{record.product_name}</td>
                      <td>{record.product_code}</td>
                      <td>{record.category}</td>
                      <td>{record.manufacturer}</td>
                      <td>{formatRegistrationDate(record.registered_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="qr-print-note"><ShieldCheck size={15} /> The existing QR image is paired with its product’s registered serial number. QR tokens are not regenerated; revoked codes are excluded.</p>
          </div>
        )}
      </article>

      {previewOpen && pdfUrl && (
        <article className="pm-card qr-print-preview">
          <div className="pm-card-heading pm-card-heading-compact">
            <span className="pm-card-icon"><FileSearch size={18} /></span>
            <div><h2>PDF preview</h2><p>A4 portrait · 3 columns × 4 rows · one serial under each QR code.</p></div>
          </div>
          <iframe
            onLoad={() => setPreviewReady(true)}
            ref={previewFrame}
            src={pdfUrl}
            title="Preview of product QR code labels"
          />
        </article>
      )}
    </section>
  )
}
