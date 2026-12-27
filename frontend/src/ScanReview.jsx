import { useEffect, useState } from 'react'
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Image as ImageIcon,
  QrCode,
  RefreshCw,
  Search,
  ShieldAlert,
} from 'lucide-react'
import ProductImage from './ProductImage.jsx'
import { safeProductImageUrl } from './productImageUrls.js'
import './ScanReview.css'

const resultOptions = [
  'VERIFIED',
  'NOT_APPROVED',
  'EXPIRED',
  'RECALLED',
  'SUSPENDED',
  'INVALID_QR',
  'SUSPICIOUS_QR',
  'UNDER_INVESTIGATION',
  'SUSPICIOUS',
  'UNKNOWN',
]

const scanTypes = [
  ['CUSTOMER_QR_SCAN', 'Customer QR scan'],
  ['ADMIN_VERIFICATION', 'Admin verification'],
  ['SYSTEM_REGISTRATION', 'System registration'],
]

function ScanThumbnail({ apiRequest, externalUrl, path, session, setSession, title }) {
  const [imageState, setImageState] = useState(null)
  const directUrl = safeProductImageUrl(externalUrl)

  useEffect(() => {
    let active = true
    let objectUrl = ''
    if (!path || directUrl) return undefined

    apiRequest(path, { responseType: 'blob' }, session, setSession)
      .then(({ payload }) => {
        if (active) {
          objectUrl = URL.createObjectURL(payload)
          setImageState({ path, url: objectUrl, failed: false })
        }
      })
      .catch(() => {
        if (active) setImageState({ path, url: '', failed: true })
      })

    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [apiRequest, directUrl, path, session, setSession])

  if (directUrl) {
    return (
      <ProductImage
        alt={`${title} product`}
        className="scan-product-image"
        fallback={<span aria-label="Product image unavailable" className="scan-product-image-placeholder scan-image-error"><AlertCircle size={16} /></span>}
        primaryUrl={directUrl}
      />
    )
  }
  const imageUrl = imageState?.path === path ? imageState.url : ''
  const failed = imageState?.path === path && imageState.failed
  if (imageUrl) return <img alt={`${title} product`} className="scan-product-image" src={imageUrl} />
  if (!path) {
    return <span aria-label="No product image" className="scan-product-image-placeholder"><ImageIcon size={16} /></span>
  }
  return (
    <span
      aria-label={failed ? 'Product image unavailable' : 'Product image loading'}
      className={`scan-product-image-placeholder${failed ? ' scan-image-error' : ''}`}
      title={failed ? 'Product image could not be loaded' : 'Loading product image'}
    >
      {failed ? <AlertCircle size={16} /> : <ImageIcon size={16} />}
    </span>
  )
}

function ScanReview({ apiRequest, session, setSession, topbarSearch }) {
  const [resultFilter, setResultFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [search, setSearch] = useState(null)
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [page, setPage] = useState(1)
  const [scanData, setScanData] = useState({ items: [], total: 0, page_size: 25 })
  const [loadedQuery, setLoadedQuery] = useState('')
  const [error, setError] = useState('')
  const [refreshVersion, setRefreshVersion] = useState(0)
  const searchValue = (search ?? topbarSearch).trim()
  const queryKey = [
    page,
    resultFilter,
    typeFilter,
    searchValue,
    dateFrom,
    dateTo,
    session?.accessToken ?? '',
    refreshVersion,
  ].join(':')
  const isLoading = loadedQuery !== queryKey

  useEffect(() => {
    let active = true
    const request = () => {
      const params = new URLSearchParams({ page: String(page), page_size: '25' })
      if (resultFilter) params.set('result', resultFilter)
      if (typeFilter) params.set('scan_type', typeFilter)
      if (searchValue) params.set('search', searchValue)
      if (dateFrom) params.set('date_from', dateFrom)
      if (dateTo) params.set('date_to', dateTo)

      apiRequest(`/admin/scans?${params.toString()}`, {}, session, setSession)
        .then(({ payload }) => {
          if (active) {
            setScanData(payload)
            setError('')
          }
        })
        .catch((requestError) => {
          if (active) setError(requestError.message || 'Scan activity could not be loaded.')
        })
        .finally(() => {
          if (active) setLoadedQuery(queryKey)
        })
    }
    request()
    const timer = window.setInterval(request, 15000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [
    apiRequest,
    dateFrom,
    dateTo,
    page,
    queryKey,
    resultFilter,
    searchValue,
    session,
    setSession,
    typeFilter,
  ])

  const pageCount = Math.max(1, Math.ceil(scanData.total / scanData.page_size))

  return (
    <section className="scan-review-page">
      <header className="scan-review-heading">
        <div>
          <span className="welcome-pill"><QrCode size={15} /> GOVERNMENT REVIEW</span>
          <h1>Scans &amp; registrations</h1>
          <p>Product registrations and backend-verified QR activity, refreshed automatically.</p>
        </div>
        <button
          aria-label="Refresh scan activity"
          className="scan-review-refresh"
          onClick={() => setRefreshVersion((current) => current + 1)}
          type="button"
        ><RefreshCw size={15} /> Refresh</button>
      </header>

      <div className="scan-review-notice">
        <ShieldAlert size={18} />
        <p>System registration records are not customer scans. Repeated scans and inactive QR credentials are review signals, not proof that a package is counterfeit.</p>
      </div>

      <article className="content-card scan-review-card">
        <div className="scan-review-filters">
          <label className="scan-review-search">
            <Search size={16} />
            <input
              aria-label="Search scan history"
              onChange={(event) => {
                setSearch(event.target.value)
                setPage(1)
              }}
              placeholder="Search product, code, serial…"
              value={search ?? topbarSearch}
            />
          </label>
          <label className="scan-review-filter">
            Result
            <select onChange={(event) => { setResultFilter(event.target.value); setPage(1) }} value={resultFilter}>
              <option value="">All results</option>
              {resultOptions.map((result) => <option key={result} value={result}>{result.replaceAll('_', ' ')}</option>)}
            </select>
          </label>
          <label className="scan-review-filter">
            Record type
            <select onChange={(event) => { setTypeFilter(event.target.value); setPage(1) }} value={typeFilter}>
              <option value="">All types</option>
              {scanTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="scan-review-filter">
            From
            <input aria-label="From date" onChange={(event) => { setDateFrom(event.target.value); setPage(1) }} type="date" value={dateFrom} />
          </label>
          <label className="scan-review-filter">
            To
            <input aria-label="To date" onChange={(event) => { setDateTo(event.target.value); setPage(1) }} type="date" value={dateTo} />
          </label>
        </div>

        <div className="section-heading">
          <div className="section-title">
            <span className="section-icon section-icon-mint"><QrCode size={17} /></span>
            <div><h2>Verification history</h2><p>{scanData.total.toLocaleString()} recorded events · auto-refreshes every 15 seconds</p></div>
          </div>
          <span className="table-count">PAGE {page} OF {pageCount}</span>
        </div>

        {error ? (
          <p className="scan-review-error" role="alert"><AlertCircle size={16} />{error}</p>
        ) : isLoading ? (
          <p className="scan-review-loading">Loading scan activity…</p>
        ) : scanData.items.length === 0 ? (
          <div className="empty-state">
            <span className="empty-state-icon"><QrCode size={19} /></span>
            <p>{scanData.total === 0 ? 'No scan or registration records match these filters.' : 'No records on this page match your search.'}</p>
          </div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr><th>PRODUCT</th><th>PRODUCT CODE</th><th>BATCH / SERIAL</th><th>QR / APPROVAL</th><th>TYPE / RESULT</th><th>RECORDED</th><th>ACCOUNT</th></tr>
              </thead>
              <tbody>
                {scanData.items.map((scan) => (
                  <tr key={scan.id}>
                    <td className="scan-product-cell">
                      <ScanThumbnail apiRequest={apiRequest} externalUrl={scan.primary_image_url || scan.secondary_image_url} path={scan.product_image_url} session={session} setSession={setSession} title={scan.product_name || 'Unknown'} />
                      <span className="scan-product">{scan.product_name || 'Unrecognized QR code'}</span>
                    </td>
                    <td className="scan-code">{scan.product_code || '—'}</td>
                    <td>
                      <span className="scan-review-batch">{scan.batch_code || '—'}</span>
                      <small className="scan-review-serial">{scan.serial_number || 'No serial record'}</small>
                      {scan.repeat_count > 1 && <small className="scan-review-repeat-count">{scan.repeat_count} verification requests · review signal</small>}
                    </td>
                    <td>
                      <span className={`scan-qr-status scan-qr-${scan.qr_status.toLowerCase()}`}>{scan.qr_status.replaceAll('_', ' ')}</span>
                      <small className="scan-review-serial">{scan.approval_status?.replaceAll('_', ' ') || 'No product record'}</small>
                    </td>
                    <td>
                      <span className="scan-review-type">{scan.scan_type === 'SYSTEM_REGISTRATION' ? 'System registration' : scan.scan_type === 'ADMIN_VERIFICATION' ? 'Admin verification' : 'Customer QR scan'}</span>
                      <span className={`result-badge result-${scan.result.toLowerCase()}`}>{scan.result.replaceAll('_', ' ')}</span>
                    </td>
                    <td className="scan-time">{new Date(scan.scanned_at).toLocaleString()}</td>
                    <td className="scan-review-account">
                      {scan.scan_type === 'SYSTEM_REGISTRATION' ? 'Government record' : scan.customer_id ? 'Signed-in account' : 'Anonymous'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="scan-review-pagination">
          <button
            aria-label="Previous page"
            disabled={page <= 1 || isLoading}
            onClick={() => setPage((current) => Math.max(1, current - 1))}
            type="button"
          ><ChevronLeft size={16} /> Previous</button>
          <span>{page} / {pageCount}</span>
          <button
            aria-label="Next page"
            disabled={page >= pageCount || isLoading}
            onClick={() => setPage((current) => Math.min(pageCount, current + 1))}
            type="button"
          >Next <ChevronRight size={16} /></button>
        </div>
      </article>
    </section>
  )
}

export default ScanReview
