import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Copy,
  ExternalLink,
  LoaderCircle,
  QrCode,
  RefreshCw,
  ShieldAlert,
  Smartphone,
  Wifi,
} from 'lucide-react'
import { BrowserQRCodeSvgWriter } from '@zxing/browser'
import { API_BASE_URL } from './apiBaseUrl.js'
import BrandLogo from './BrandLogo.jsx'
import './MobilePreview.css'

const configuredPublicUrl = import.meta.env.VITE_PUBLIC_BASE_URL?.trim()
const detectedLanIp = __HUBIYE_DEV_LAN_IP__

function isPrivateIpv4(address) {
  const octets = address.split('.').map(Number)
  if (octets.length !== 4 || octets.some((part) => !Number.isInteger(part) || part < 0 || part > 255)) {
    return false
  }
  const [first, second] = octets
  return first === 10 || (first === 172 && second >= 16 && second <= 31) || (first === 192 && second === 168)
}

function validateLanUrl(value) {
  if (!value.trim()) return { valid: false, error: 'Enter the computer’s private LAN URL to create a QR code.' }
  try {
    const url = new URL(value.trim())
    if (!['http:', 'https:'].includes(url.protocol)) {
      return { valid: false, error: 'Use an http:// or https:// LAN URL.' }
    }
    if (!isPrivateIpv4(url.hostname)) {
      return { valid: false, error: 'Use the computer’s private LAN IPv4 address, not localhost or a public host.' }
    }
    if (!url.port) {
      return { valid: false, error: 'Include the development-server port, usually :5173.' }
    }
    if (url.username || url.password || (url.pathname !== '/' && url.pathname) || url.search || url.hash) {
      return { valid: false, error: 'Enter only the base website URL without credentials, path, query, or fragment.' }
    }
    if (url.port && (Number(url.port) < 1 || Number(url.port) > 65535)) {
      return { valid: false, error: 'Enter a valid development-server port.' }
    }
    return { valid: true, url: `${url.origin}/` }
  } catch {
    return { valid: false, error: 'Enter a valid URL such as http://192.168.1.20:5173.' }
  }
}

function getInitialUrl() {
  if (configuredPublicUrl) return configuredPublicUrl
  const currentHost = window.location.hostname
  const lanIp = isPrivateIpv4(currentHost) ? currentHost : detectedLanIp
  return lanIp ? `${window.location.protocol}//${lanIp}:${window.location.port || '5173'}` : ''
}

async function readBackendStatus(signal) {
  const response = await fetch(`${API_BASE_URL}/health/database`, { signal })
  if (!response.ok) {
    const message = response.status === 503
      ? 'The API is reachable, but its database connection is unavailable.'
      : `The API returned HTTP ${response.status}.`
    throw new Error(message)
  }
  const payload = await response.json()
  return {
    state: 'connected',
    message: payload.database === 'connected' ? 'API and database are connected.' : 'API is reachable.',
  }
}

function backendErrorStatus(error) {
  return {
    state: 'disconnected',
    message: error instanceof TypeError
      ? `Unable to reach the API at ${new URL(API_BASE_URL).origin}.`
      : error.message,
  }
}

function MobilePreview({ theme = 'light' }) {
  const [urlInput, setUrlInput] = useState(getInitialUrl)
  const [refreshVersion, setRefreshVersion] = useState(0)
  const [copyMessage, setCopyMessage] = useState('')
  const [backendStatus, setBackendStatus] = useState({ state: 'checking', message: 'Checking API and database…' })
  const qrContainerRef = useRef(null)
  const healthRequestRef = useRef(null)
  const urlResult = useMemo(() => validateLanUrl(urlInput), [urlInput])
  const publicUrl = urlResult.valid ? urlResult.url : ''

  const checkBackend = useCallback(async () => {
    healthRequestRef.current?.abort()
    const controller = new AbortController()
    healthRequestRef.current = controller
    try {
      const status = await readBackendStatus(controller.signal)
      if (!controller.signal.aborted) setBackendStatus(status)
    } catch (error) {
      if (controller.signal.aborted) return
      setBackendStatus(backendErrorStatus(error))
    }
  }, [])

  useEffect(() => {
    if (!publicUrl || !qrContainerRef.current) return
    try {
      const svg = new BrowserQRCodeSvgWriter().write(publicUrl, 300, 300)
      svg.setAttribute('role', 'img')
      svg.setAttribute('aria-label', `QR code for ${publicUrl}`)
      qrContainerRef.current.replaceChildren(svg)
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'Unexpected QR encoder error.'
      const alert = document.createElement('p')
      alert.setAttribute('role', 'alert')
      alert.className = 'mobile-preview-error'
      alert.textContent = `Unable to generate QR code: ${errorMessage}`
      qrContainerRef.current.replaceChildren(alert)
    }
  }, [publicUrl, refreshVersion])

  useEffect(() => {
    const controller = new AbortController()
    healthRequestRef.current = controller
    readBackendStatus(controller.signal)
      .then((status) => {
        if (!controller.signal.aborted) setBackendStatus(status)
      })
      .catch((error) => {
        if (!controller.signal.aborted) setBackendStatus(backendErrorStatus(error))
      })
    return () => controller.abort()
  }, [])

  async function copyUrl() {
    if (!publicUrl) return
    try {
      await navigator.clipboard.writeText(publicUrl)
      setCopyMessage('LAN URL copied.')
    } catch {
      setCopyMessage('Clipboard access is unavailable in this browser. Copy the URL from the field above.')
    }
  }

  function refreshQr() {
    setCopyMessage('')
    setBackendStatus({ state: 'checking', message: 'Checking API and database…' })
    setRefreshVersion((version) => version + 1)
    void checkBackend()
  }

  return (
    <section aria-labelledby="mobile-preview-title" className="mobile-preview-page">
      <header className="mobile-preview-heading">
        <span className="public-eyebrow"><Smartphone size={15} /> DEVELOPMENT TOOL</span>
        <h1 id="mobile-preview-title">Mobile Preview / QR Testing</h1>
        <p>Scan with a phone on the same trusted Wi-Fi network to open the real HUBIYE PRO public website.</p>
      </header>

      <div className="mobile-preview-grid">
        <article className="mobile-preview-card mobile-preview-qr-card">
          <div className="mobile-preview-brand">
            <BrandLogo className="mobile-preview-brand-logo" surface={theme === 'dark' ? 'green' : 'light'} />
          </div>
          <div aria-label="Generated LAN URL QR code" className="mobile-preview-qr">
            {publicUrl
              ? <div className="mobile-preview-qr-output" ref={qrContainerRef} />
              : <div className="mobile-preview-qr-empty"><QrCode size={38} /><span>Configure a valid LAN URL</span></div>}
          </div>
          <p className="mobile-preview-qr-caption">This code is generated from the URL below; localhost addresses are rejected.</p>
          {copyMessage && <p className="mobile-preview-inline-message" role="status">{copyMessage}</p>}
        </article>

        <article className="mobile-preview-card mobile-preview-controls-card">
          <div className="mobile-preview-section-heading">
            <span className="mobile-preview-icon"><Wifi size={19} /></span>
            <div><h2>Local network address</h2><p>Use your computer’s private LAN IPv4 address.</p></div>
          </div>

          <label className="mobile-preview-field-label" htmlFor="mobile-preview-url">Public website URL</label>
          <input
            autoComplete="url"
            id="mobile-preview-url"
            onChange={(event) => {
              setUrlInput(event.target.value)
              setCopyMessage('')
            }}
            placeholder="http://192.168.1.20:5173"
            spellCheck="false"
            type="url"
            value={urlInput}
          />
          {!urlResult.valid && <p className="mobile-preview-error" role="alert"><AlertCircle size={15} />{urlResult.error}</p>}

          <dl className="mobile-preview-details">
            <div><dt>Frontend port</dt><dd>{publicUrl ? new URL(publicUrl).port : '5173 (Vite)'}</dd></div>
            <div><dt>Backend / database</dt><dd className={`mobile-preview-status status-${backendStatus.state}`}>
              {backendStatus.state === 'checking' ? <LoaderCircle className="spin" size={14} /> :
                backendStatus.state === 'connected' ? <CheckCircle2 size={14} /> : <ShieldAlert size={14} />}
              {backendStatus.message}
            </dd></div>
            <div><dt>API endpoint</dt><dd className="mobile-preview-api-url">{API_BASE_URL}</dd></div>
          </dl>

          <div className="mobile-preview-actions">
            <button className="mobile-preview-primary" disabled={!publicUrl} onClick={() => window.open(publicUrl, '_blank', 'noopener,noreferrer')} type="button">
              <ExternalLink size={16} /> Open Preview
            </button>
            <button disabled={!publicUrl} onClick={() => void copyUrl()} type="button">
              <Copy size={16} /> Copy URL
            </button>
            <button onClick={refreshQr} type="button">
              <RefreshCw size={16} /> Refresh QR
            </button>
          </div>
        </article>
      </div>

      <aside className="mobile-preview-notes">
        <h2>Phone testing notes</h2>
        <ul>
          <li>Connect the phone and development computer to the same trusted Wi-Fi network.</li>
          <li>Open the QR URL in Safari or Chrome. Windows Firewall may need to allow ports 5173 and 8000 on private networks.</li>
          <li>Do not use router port forwarding or expose these development servers to the public internet.</li>
          <li>Camera scanning on mobile browsers usually requires HTTPS. Configure local HTTPS with a trusted certificate; image upload and manual verification remain available over HTTP.</li>
        </ul>
      </aside>
    </section>
  )
}

export default MobilePreview
