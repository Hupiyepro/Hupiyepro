import { useCallback, useEffect, useRef, useState } from 'react'
import { BrowserCodeReader, BrowserQRCodeReader } from '@zxing/browser'
import { API_BASE_URL } from './apiBaseUrl.js'
import {
  AlertCircle,
  BadgeCheck,
  CalendarDays,
  Camera,
  CheckCircle2,
  ImageUp,
  QrCode,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from 'lucide-react'
import { usePublicPreferences } from './PublicPreferencesContext.js'
import { productQualityLabels } from './productQuality.js'
import ProductImage from './ProductImage.jsx'
import './ProductScanner.css'

const resultLabels = {
  VERIFIED: 'Product record verified',
  NOT_APPROVED: 'Product not approved',
  EXPIRED: 'Batch expired',
  RECALLED: 'Product recalled',
  SUSPENDED: 'Verification suspended',
  INVALID_QR: 'QR code not recognized',
  SUSPICIOUS_QR: 'QR credential inactive',
  UNDER_INVESTIGATION: 'Additional review required',
}

function extractToken(value) {
  const raw = value.trim()
  if (!raw) return ''
  try {
    const parsed = new URL(raw, window.location.origin)
    const match = parsed.pathname.match(/\/verify\/([^/]+)\/?$/)
    if (match) return decodeURIComponent(match[1])
  } catch {
    return raw
  }
  return raw
}

function createRequestId() {
  if (typeof globalThis.crypto?.randomUUID === 'function') {
    return globalThis.crypto.randomUUID()
  }
  if (typeof globalThis.crypto?.getRandomValues !== 'function') {
    throw new Error('Secure request IDs are unavailable in this browser.')
  }
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = [...bytes].map((byte) => byte.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

function formatDisplayDate(value) {
  const match = typeof value === 'string' ? value.match(/^(\d{4})-(\d{2})-(\d{2})$/) : null
  return match ? `${match[3]}/${match[2]}/${match[1]}` : null
}

function cameraErrorMessage(error) {
  if (error?.name === 'NotAllowedError' || error?.name === 'PermissionDeniedError') {
    return 'Camera permission was denied. Allow camera access in your browser settings, or upload an image.'
  }
  if (error?.name === 'NotFoundError' || error?.name === 'DevicesNotFoundError') {
    return 'No camera was found. Upload a QR image instead.'
  }
  if (error?.name === 'NotReadableError' || error?.name === 'TrackStartError') {
    return 'The camera is busy or unavailable. Close other camera apps and try again.'
  }
  return error instanceof Error
    ? `Unable to start the camera: ${error.message}`
    : 'Unable to start the camera. You can upload an image instead.'
}

function ProductScanner({ session, customerRequest, initialToken = '', onSignIn }) {
  const { t } = usePublicPreferences()
  const [reader] = useState(() => new BrowserQRCodeReader())
  const videoRef = useRef(null)
  const fileInputRef = useRef(null)
  const controlsRef = useRef(null)
  const cameraRequestRef = useRef(0)
  const scanSubmittedRef = useRef(false)
  const verifyingRef = useRef(false)
  const initialVerificationStartedRef = useRef(false)
  const [isScanning, setIsScanning] = useState(false)
  const [isVerifying, setIsVerifying] = useState(false)
  const [cameraError, setCameraError] = useState('')
  const [inputError, setInputError] = useState('')
  const [verificationError, setVerificationError] = useState('')
  const [cameraDevices, setCameraDevices] = useState([])
  const [selectedCamera, setSelectedCamera] = useState('')
  const [serialNumber, setSerialNumber] = useState('')
  const [verification, setVerification] = useState(null)

  function stopCamera(updateState = true) {
    cameraRequestRef.current += 1
    controlsRef.current?.stop()
    controlsRef.current = null
    if (updateState) setIsScanning(false)
  }

  const verifyToken = useCallback(async (value) => {
    const token = extractToken(value)
    if (!token || verifyingRef.current) return
    verifyingRef.current = true
    setInputError('')
    setVerificationError('')
    setVerification(null)
    setIsVerifying(true)
    try {
      const { payload } = await customerRequest(
        '/public/verify',
        {
          method: 'POST',
          body: JSON.stringify({ token, request_id: createRequestId() }),
        },
        session,
      )
      setVerification(payload)
    } catch (error) {
      setVerificationError(t(error instanceof Error ? error.message : 'Verification request failed.'))
    } finally {
      verifyingRef.current = false
      setIsVerifying(false)
    }
  }, [customerRequest, session, t])

  const verifySerial = useCallback(async (value) => {
    const serial = value.trim()
    if (!serial || verifyingRef.current) return
    verifyingRef.current = true
    setInputError('')
    setVerificationError('')
    setVerification(null)
    setIsVerifying(true)
    try {
      const { payload } = await customerRequest(`/public/verify/serial/${encodeURIComponent(serial)}`, {}, session)
      setVerification({ ...payload, scan_id: null, repeated_scan: false, repeated_scan_count: 0 })
    } catch (error) {
      setVerificationError(t(error instanceof Error ? error.message : 'Serial-number verification failed.'))
    } finally {
      verifyingRef.current = false
      setIsVerifying(false)
    }
  }, [customerRequest, session, t])

  async function startCamera(deviceId = selectedCamera) {
    setCameraError('')
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError(t('Camera access requires a supported, secure browser. Upload an image instead.'))
      return
    }
    stopCamera(false)
    const requestId = ++cameraRequestRef.current
    scanSubmittedRef.current = false
    setIsScanning(true)
    try {
      const controls = await reader.decodeFromVideoDevice(
        deviceId || undefined,
        videoRef.current,
        (result, _error, scannerControls) => {
          if (!result || scanSubmittedRef.current) return
          scanSubmittedRef.current = true
          scannerControls.stop()
          controlsRef.current = null
          setIsScanning(false)
          void verifyToken(result.getText())
        },
      )
      if (requestId !== cameraRequestRef.current) {
        controls.stop()
        return
      }
      controlsRef.current = controls
      setCameraDevices(await BrowserCodeReader.listVideoInputDevices())
    } catch (error) {
      if (requestId !== cameraRequestRef.current) return
      setCameraError(t(cameraErrorMessage(error)))
      setIsScanning(false)
    }
  }

  async function handleImageUpload(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (!file.type.startsWith('image/')) {
      setInputError(t('Choose an image file containing a QR code.'))
      return
    }
    if (file.size > 12 * 1024 * 1024) {
      setInputError(t('The selected image is larger than 12 MB.'))
      return
    }
    setInputError('')
    setCameraError('')
    stopCamera()
    setVerification(null)
    setVerificationError('')
    const imageUrl = URL.createObjectURL(file)
    try {
      const result = await reader.decodeFromImageUrl(imageUrl)
      await verifyToken(result.getText())
    } catch {
      setInputError(t('No readable QR code was found in that image. Try another image.'))
    } finally {
      URL.revokeObjectURL(imageUrl)
    }
  }

  useEffect(() => {
    if (initialToken && !initialVerificationStartedRef.current) {
      initialVerificationStartedRef.current = true
      void verifyToken(initialToken)
    }
    return () => {
      cameraRequestRef.current += 1
      controlsRef.current?.stop()
      controlsRef.current = null
    }
  }, [initialToken, reader, verifyToken])

  const imageBaseUrl = API_BASE_URL.replace(/\/api\/v1\/?$/, '')
  const verified = verification?.result === 'VERIFIED'
  const product = verification?.product
  const approvalStatus = verification?.approval_status ?? product?.approval_status ?? null
  const expiryDate = verification?.expiry_date ?? verification?.batch?.expiry_date
  const expiryDay = expiryDate && /^\d{4}-\d{2}-\d{2}$/.test(expiryDate)
    ? Date.parse(`${expiryDate}T00:00:00Z`)
    : Number.NaN
  const verificationDate = verification?.verification_date ? new Date(verification.verification_date) : null
  const verificationDay = verificationDate && Number.isFinite(verificationDate.getTime())
    ? Date.UTC(verificationDate.getUTCFullYear(), verificationDate.getUTCMonth(), verificationDate.getUTCDate())
    : Number.NaN
  const expiryDaysRemaining = Number.isFinite(expiryDay)
    ? Number.isFinite(verificationDay) ? Math.ceil((expiryDay - verificationDay) / 86400000) : null
    : null
  const formattedExpiryDate = formatDisplayDate(expiryDate)
  const expiryStatus = expiryDaysRemaining === null
    ? t('Expiry date unavailable')
    : expiryDaysRemaining < 0
      ? t('EXPIRED')
      : expiryDaysRemaining <= 30
        ? t('NEAR EXPIRY')
        : t('Not expired')

  return (
    <section className="scanner-page" aria-labelledby="scanner-title">
      <header className="scanner-heading">
        <span className="public-eyebrow"><ShieldCheck size={15} /> {t('PRODUCT VERIFICATION')}</span>
        <h1 id="scanner-title">HUBIYE PRO Scan</h1>
        <p>{t('Scan the package code or upload an image to check it against government records.')}</p>
      </header>

      {verification && (
        <section
          className={`verification-expiry-card ${expiryDaysRemaining !== null && expiryDaysRemaining < 0 ? 'is-expired' : expiryDaysRemaining !== null && expiryDaysRemaining <= 30 ? 'is-near-expiry' : !formattedExpiryDate ? 'is-unavailable' : ''}`}
          aria-label={t('Expiry date')}
        >
          <CalendarDays aria-hidden="true" size={24} />
          <div>
            <span>{t('EXPIRY DATE')}</span>
            <strong>{formattedExpiryDate || t('Expiry date unavailable')}</strong>
            <small>
              {expiryStatus}
              {expiryDaysRemaining !== null && expiryDaysRemaining >= 0
                ? ` · ${expiryDaysRemaining} ${t('days remaining')}`
                : ''}
            </small>
          </div>
        </section>
      )}
      {verificationError && (
        <>
          <section className="verification-expiry-card is-unavailable" aria-label={t('Expiry date')}>
            <CalendarDays aria-hidden="true" size={24} />
            <div>
              <span>{t('EXPIRY DATE')}</span>
              <strong>{t('Expiry date unavailable')}</strong>
              <small>{t('Product verification could not be completed.')}</small>
            </div>
          </section>
          <article className="verification-unavailable" role="alert">
            <strong>{t('NOT VERIFIED')}</strong>
            <p>{t('Product verification could not be completed.')}</p>
            <small>{verificationError}</small>
          </article>
        </>
      )}

      <div className="scanner-grid scanner-vertical">
        <section className="scanner-method">
        <h2><QrCode size={21} /> Product QR Code Scanner</h2>
        <article className="scanner-card scanner-camera-card">
          <div className="scanner-card-heading">
            <span className="scanner-card-icon"><Camera size={19} /></span>
            <div><h2>{t('Live camera scan')}</h2><p>{t('Allow camera access to scan a package')}</p></div>
          </div>
          <div className={`scanner-video-frame ${isScanning ? 'scanner-is-live' : ''}`}>
            <video aria-label={t('Live QR scanner preview')} autoPlay muted playsInline ref={videoRef} />
            {isScanning ? (
              <span className="scanner-frame-corner scanner-corner-top-left" />
            ) : (
              <div className="scanner-video-empty">
                <span><QrCode aria-hidden="true" size={26} /></span>
                <strong>{t('Camera preview')}</strong>
                <small>{t('Position a QR code inside the frame')}</small>
              </div>
            )}
            {isScanning && <span className="scanner-line" aria-hidden="true" />}
          </div>
          {cameraDevices.length > 1 && (
            <label className="scanner-camera-select">
              {t('Camera')}
              <select
                onChange={(event) => {
                  setSelectedCamera(event.target.value)
                  void startCamera(event.target.value)
                }}
                value={selectedCamera}
              >
                <option value="">{t('Default camera')}</option>
                {cameraDevices.map((device, index) => (
                  <option key={device.deviceId} value={device.deviceId}>
                    {device.label || `Camera ${index + 1}`}
                  </option>
                ))}
              </select>
            </label>
          )}
          {cameraError && <p className="scanner-error" role="alert"><AlertCircle size={16} />{cameraError}</p>}
          <button
            className="public-button scanner-camera-button"
            disabled={isVerifying}
            onClick={() => (isScanning ? stopCamera() : void startCamera())}
            type="button"
          >
            {isScanning ? <><RefreshCw size={17} /> {t('Stop camera')}</> : <><Camera size={17} /> {t('Start camera')}</>}
          </button>
        </article>

        <div className="scanner-side-column">
          <article className="scanner-card scanner-upload-card">
            <div className="scanner-card-heading">
              <span className="scanner-card-icon"><ImageUp size={19} /></span>
              <div><h2>{t('Upload a QR image')}</h2><p>{t('PNG, JPG, or another image format · up to 12 MB')}</p></div>
            </div>
            <input
              accept="image/*"
              className="scanner-file-input"
              onChange={handleImageUpload}
              ref={fileInputRef}
              type="file"
            />
            <button
              className="scanner-upload-button"
              disabled={isVerifying}
              onClick={() => fileInputRef.current?.click()}
              type="button"
            >
              <Upload size={17} /> {t('Choose image')}
            </button>
          </article>
        </div>
        </section>
        <section className="scanner-method">
        <h2><BadgeCheck size={21} /> Product Serial Number Scanner</h2>
        <form className="scanner-card scanner-serial-card" onSubmit={(event) => { event.preventDefault(); void verifySerial(serialNumber) }}>
          <div className="scanner-card-heading"><span className="scanner-card-icon"><BadgeCheck size={19} /></span><div><h2>{t('Verify Product by Serial Number')}</h2><p>{t('Enter the serial number printed underneath the QR code.')}</p></div></div>
          <label className="scanner-manual-label" htmlFor="product-serial-number">{t('Product serial number')}</label>
          <input id="product-serial-number" onChange={(event) => setSerialNumber(event.target.value)} placeholder={t('Enter product serial number...')} required value={serialNumber} />
          <button className="public-button scanner-submit-button" disabled={isVerifying} type="submit">{isVerifying ? t('Checking records…') : t('Verify Product')}</button>
        </form>
        </section>
      </div>

      {inputError && <p className="scanner-error" role="alert"><AlertCircle size={16} />{inputError}</p>}

      {verification && (
        <article className={`verification-result result-${verification.result.toLowerCase()}`} aria-live="polite">
          <div className="verification-result-heading">
            <span className="verification-result-icon">
              {verified ? <CheckCircle2 size={25} /> : <ShieldAlert size={25} />}
            </span>
            <div>
              <span className="public-eyebrow">{t('GOVERNMENT RECORD CHECK')}</span>
              <h2>{t('Verification Status')}: {t(verified ? 'VERIFIED' : 'NOT VERIFIED')}</h2>
              <p className="verification-result-detail">{t(resultLabels[verification.result] ?? 'Verification result')}</p>
              <p>{t(verification.message)}</p>
            </div>
          </div>
          <section className="verification-information-section">
            <h3>{t('Product Information')}</h3>
            <div className="verification-product-details">
              <div className="verification-product-hero">
                <ProductImage
                  alt={product?.name || t('Product image')}
                  baseUrl={imageBaseUrl}
                  fallback={<span className="verification-image-fallback"><QrCode aria-hidden="true" size={32} /></span>}
                  primaryUrl={product?.primary_image_url || product?.secondary_image_url}
                  legacyUrl={product?.image_url}
                />
                {product?.secondary_image_url && (
                  <ProductImage
                    alt={`${product.name} secondary view`}
                    className="verification-secondary-image"
                    primaryUrl={product.secondary_image_url}
                  />
                )}
              </div>
              <div className="verification-product-info">
                <h4>{product?.name || t('Not listed')}</h4>
                <dl>
                  <div><dt>{t('Brand')}</dt><dd>{product?.brand || t('Not listed')}</dd></div>
                  <div><dt>{t('Category')}</dt><dd>{product?.category || t('Not listed')}</dd></div>
                  <div><dt>{t('Product Quality')}</dt><dd>{product?.product_quality ? productQualityLabels[product.product_quality] || t('Not listed') : t('Not listed')}</dd></div>
                  {product?.quality_information && <div><dt>{t('Quality notes')}</dt><dd>{product.quality_information}</dd></div>}
                  {product?.official_prices?.length ? product.official_prices.map((price) => (
                    <div key={price.price_type}>
                      <dt>{t(price.price_type === 'MAXIMUM_RETAIL' ? 'Official maximum retail price' : price.price_type === 'WHOLESALE' ? 'Official wholesale price' : 'Approved selling price')}</dt>
                      <dd>{price.currency} {Number(price.amount).toFixed(2)}</dd>
                    </div>
                  )) : product?.official_mrp != null && (
                    <div><dt>{t('Official maximum retail price')}</dt><dd>{product.currency} {Number(product.official_mrp).toFixed(2)}</dd></div>
                  )}
                </dl>
              </div>
            </div>
          </section>
          <section className="verification-information-section">
            <h3>{t('Product Details')}</h3>
            <dl className="verification-fields">
              <div><dt>{t('Country of Origin')}</dt><dd>{product?.country_of_origin || t('Not listed')}</dd></div>
              <div><dt>{t('Description')}</dt><dd>{product?.description || t('Not listed')}</dd></div>
              <div><dt>{t('Net Weight')}</dt><dd>{product?.net_weight || t('Not listed')}</dd></div>
              <div><dt>{t('Packaging Information')}</dt><dd>{product?.packaging_information || t('Not listed')}</dd></div>
            </dl>
          </section>
          <section className="verification-information-section">
            <h3>{t('Manufacturer')}</h3>
            <dl className="verification-fields">
              <div><dt>{t('Manufacturer company name')}</dt><dd>{product?.manufacturer || t('Not listed')}</dd></div>
            </dl>
          </section>
          <section className="verification-information-section">
            <h3>{t('Importer')}</h3>
            <dl className="verification-fields">
              <div><dt>{t('Importer name')}</dt><dd>{product?.importer || t('Not listed')}</dd></div>
            </dl>
          </section>
          <section className="verification-information-section">
            <h3>{t('Batch Information')}</h3>
            <dl className="verification-fields">
              <div><dt>{t('Batch Number')}</dt><dd>{verification.batch?.batch_code || t('Not listed')}</dd></div>
              <div><dt>{t('Production Date')}</dt><dd>{formatDisplayDate(verification.batch?.manufacture_date) || t('Not listed')}</dd></div>
              {verification.batch?.inspection_status && (
                <div><dt>{t('Inspection')}</dt><dd>{t(verification.batch.inspection_status.replaceAll('_', ' '))}{verification.batch.inspection_result ? ` · ${t(verification.batch.inspection_result)}` : ''}</dd></div>
              )}
              {verification.batch?.quality_status && (
                <div><dt>{t('Batch Quality')}</dt><dd>{t(verification.batch.quality_status.replaceAll('_', ' '))}</dd></div>
              )}
              {verification.serial_number && <div><dt>{t('Package serial')}</dt><dd>{verification.serial_number}</dd></div>}
            </dl>
          </section>
          <section className="verification-information-section verification-approval-section">
            <h3>{t('Approval Status')}</h3>
            <dl className="verification-fields">
              <div><dt>{t('Product Approved')}</dt><dd>{approvalStatus ? t(approvalStatus.replaceAll('_', ' ')) : t('Not available')}</dd></div>
            </dl>
          </section>
          <dl className="verification-scan-meta">
            <div><dt>{t('Scan reference')}</dt><dd>{verification.scan_id}</dd></div>
            <div><dt>{t('Checked')}</dt><dd>{new Date(verification.verification_date).toLocaleString()}</dd></div>
          </dl>
          {verification.repeated_scan && (
            <p className="verification-repeat-note">
              <AlertCircle size={16} />
              {t('This code has been scanned repeatedly ({count} recorded scans). Repeated scans are a review signal only and do not prove a counterfeit product.').replace('{count}', verification.repeated_scan_count)}
            </p>
          )}
          <p className="verification-disclaimer">
            {t('A QR result reports government records only. It cannot independently establish that a physical package is genuine, unopened, or safe. Check the packaging and contact the relevant authority if anything appears wrong.')}
          </p>
          <button className="scanner-scan-again" onClick={() => { setVerification(null); setVerificationError(''); setInputError(''); void startCamera() }} type="button">
            <RefreshCw size={16} /> {t('Scan another product')}
          </button>
          {!session && onSignIn && (
            <button className="scanner-signin-link" onClick={onSignIn} type="button">{t('Sign in to view your scan history')}</button>
          )}
        </article>
      )}
    </section>
  )
}

export default ProductScanner
