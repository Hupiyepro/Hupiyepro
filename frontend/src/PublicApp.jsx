import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  BadgeCheck,
  Bell,
  Check,
  ChevronLeft,
  ChevronDown,
  ChevronRight,
  CircleUserRound,
  Factory,
  FileText,
  Globe2,
  Heart,
  Home,
  LayoutGrid,
  LoaderCircle,
  LockKeyhole,
  LogIn,
  LogOut,
  Mail,
  MapPin,
  Menu,
  Moon,
  PackageCheck,
  QrCode,
  Search,
  SlidersHorizontal,
  ShieldCheck,
  Sparkles,
  Sun,
  X,
} from 'lucide-react'
import CustomerAuthPages from './CustomerAuthPages.jsx'
import { PublicPreferencesProvider } from './PublicPreferences.jsx'
import { usePublicPreferences } from './PublicPreferencesContext.js'
import { formatApiError } from './apiErrors.js'
import { translatePublicText } from './publicTranslations.js'
import { API_BASE_URL } from './apiBaseUrl.js'
import BrandLogo from './BrandLogo.jsx'
import './PublicApp.css'

const TODAY = new Date().toISOString().slice(0, 10)
const ProductScanner = lazy(() => import('./ProductScanner.jsx'))

function loadPublicPreference(key, choices, fallback) {
  try {
    const storedValue = window.localStorage.getItem(key)
    return choices.includes(storedValue) ? storedValue : fallback
  } catch (error) {
    console.warn(`Unable to read public preference "${key}".`, error)
    return fallback
  }
}

function savePublicPreference(key, value) {
  try {
    window.localStorage.setItem(key, value)
  } catch (error) {
    console.warn(`Unable to save public preference "${key}".`, error)
  }
}

function pageFromPath(pathname, emailOtpEnabled = false) {
  if (pathname.startsWith('/products/')) return 'product'
  if (pathname === '/products') return 'products'
  if (pathname === '/latest') return 'latest'
  if (pathname === '/login') return 'login'
  if (pathname === '/register') return 'register'
  if (pathname === '/verify-email') return emailOtpEnabled ? 'verifyEmail' : 'login'
  if (pathname === '/forgot-password') return 'forgotPassword'
  if (pathname === '/reset-password') return 'resetPassword'
  if (pathname === '/terms') return 'terms'
  if (pathname === '/privacy') return 'privacy'
  if (pathname === '/dashboard') return 'dashboard'
  if (pathname === '/scan-history') return 'scanHistory'
  if (pathname === '/notifications') return 'notifications'
  if (pathname === '/overpricing') return 'overpricing'
  if (pathname === '/profile' || pathname === '/customer/profile') return 'profile'
  if (pathname === '/customer/security') return 'security'
  if (pathname === '/verify' || pathname.startsWith('/verify/')) return 'verify'
  if (pathname === '/about') return 'about'
  if (pathname === '/contact') return 'contact'
  return 'home'
}

async function publicRequest(path, init = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, init)
  const payload = response.status === 204 ? null : await response.json()
  if (!response.ok) {
    throw new Error(formatApiError(payload?.detail, 'The request could not be completed.'))
  }
  return payload
}

function ProductCard({ product, onOpen, onSave, saved }) {
  const { t } = usePublicPreferences()
  const [imageFailed, setImageFailed] = useState(false)

  return (
    <article className="public-product-card">
      <button className="public-product-image" onClick={onOpen} type="button">
        {product.image_url && !imageFailed ? (
          <img
            alt=""
            loading="lazy"
            onError={() => setImageFailed(true)}
            src={`${API_BASE_URL.replace('/api/v1', '')}${product.image_url}`}
          />
        ) : (
          <PackageCheck aria-hidden="true" size={38} strokeWidth={1.35} />
        )}
        <span className="product-verified"><BadgeCheck size={14} /> {t('Official')}</span>
      </button>
      <div className="public-product-copy">
        <div className="public-product-meta">
          <span>{product.category}</span>
          {product.official_mrp != null && (
            <strong>{t('Official MRP')} · {product.currency} {Number(product.official_mrp).toFixed(2)}</strong>
          )}
        </div>
        <button className="public-product-name" onClick={onOpen} type="button">{product.name}</button>
        <p>{product.brand || product.manufacturer}</p>
        <small className="public-product-code">{t('Product code')} · {product.product_code}</small>
        {product.country_of_origin && (
          <small className="public-product-origin"><MapPin size={12} /> {product.country_of_origin}</small>
        )}
        <div className="public-product-bottom">
          <span><Factory size={14} /> {product.manufacturer}</span>
          <button className="public-product-details" onClick={onOpen} type="button">
            {t('View details')} <ArrowRight size={14} />
          </button>
          <button
            aria-label={t(saved ? 'Remove from saved products' : 'Save product')}
            className={`save-product ${saved ? 'is-saved' : ''}`}
            onClick={onSave}
            type="button"
          >
            <Heart fill={saved ? 'currentColor' : 'none'} size={17} />
          </button>
        </div>
      </div>
    </article>
  )
}

function getPublicCategoryIcon(categoryName) {
  const category = categoryName.toLowerCase()
  if (/medicine|pharma|health|drug/.test(category)) return ShieldCheck
  if (/food|grocery|drink/.test(category)) return PackageCheck
  if (/beauty|cosmetic|personal/.test(category)) return Sparkles
  return LayoutGrid
}

function BrandLoadingIcon() {
  const { theme } = usePublicPreferences()
  return <BrandLogo className="brand-loading-icon" decorative surface={theme === 'dark' ? 'dark' : 'light'} />
}

function ProductGrid({ products, error, loading, onOpen, onSave, savedIds }) {
  const { t } = usePublicPreferences()

  if (loading) {
    return <div className="public-loading"><BrandLoadingIcon /> {t('Loading approved products…')}</div>
  }
  if (error) return <p className="public-message error-message">{t(error)}</p>
  if (!products.length) {
    return (
      <div className="public-empty">
        <span><PackageCheck size={24} /></span>
        <strong>{t('No approved products found')}</strong>
        <p>{t('Try another search or check back when products are published.')}</p>
      </div>
    )
  }
  return (
    <div className="public-product-grid">
      {products.map((product) => (
        <ProductCard
          key={product.id}
          onOpen={() => onOpen(product.id)}
          onSave={() => onSave(product)}
          product={product}
          saved={savedIds.includes(product.id)}
        />
      ))}
    </div>
  )
}

function PublicApp() {
  const [routePath, setRoutePath] = useState(window.location.pathname)
  const [page, setPage] = useState(() => pageFromPath(window.location.pathname))
  const [emailOtpEnabled, setEmailOtpEnabled] = useState(false)
  const [filterSheetOpen, setFilterSheetOpen] = useState(false)
  const [notificationOpen, setNotificationOpen] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const mobileMenuTriggerRef = useRef(null)
  const filterButtonRef = useRef(null)
  const filterSheetRef = useRef(null)
  const notificationTriggerRef = useRef(null)
  const notificationPanelRef = useRef(null)
  const [recallsReloadCount, setRecallsReloadCount] = useState(0)
  const [session, setSession] = useState(null)
  const [profile, setProfile] = useState(null)
  const [products, setProducts] = useState([])
  const [catalogTotal, setCatalogTotal] = useState(0)
  const [catalogPage, setCatalogPage] = useState(1)
  const [productDetail, setProductDetail] = useState(null)
  const [locations, setLocations] = useState([])
  const [filters, setFilters] = useState({ categories: [], brands: [], manufacturers: [] })
  const [approvedProductCount, setApprovedProductCount] = useState(null)
  const [categoryCount, setCategoryCount] = useState(null)
  const [recalls, setRecalls] = useState([])
  const [recallsLoaded, setRecallsLoaded] = useState(false)
  const [recallsError, setRecallsError] = useState('')
  const [savedIds, setSavedIds] = useState([])
  const [loading, setLoading] = useState(() =>
    ['home', 'products', 'latest', 'overpricing'].includes(
      pageFromPath(window.location.pathname),
    ),
  )
  const [error, setError] = useState('')
  const [queryInput, setQueryInput] = useState('')
  const [submittedQuery, setSubmittedQuery] = useState('')
  const [category, setCategory] = useState('')
  const [brand, setBrand] = useState('')
  const [manufacturer, setManufacturer] = useState('')
  const [cityId, setCityId] = useState('')
  const [regionId, setRegionId] = useState('')
  const [passwordForm, setPasswordForm] = useState({ current_password: '', new_password: '' })
  const [customerSessions, setCustomerSessions] = useState([])
  const [sessionsLoading, setSessionsLoading] = useState(false)
  const sessionRestoreAttempted = useRef(false)
  const [reportForm, setReportForm] = useState({
    product_id: '',
    report_type: 'PRODUCT_QUALITY',
    description: '',
  })
  const [priceReportForm, setPriceReportForm] = useState({
    product_id: '',
    location_type: 'CITY',
    city_id: '',
    region_id: '',
    seller_name: '',
    actual_price: '',
    currency: '',
    report_date: TODAY,
    description: '',
  })
  const [priceReportProducts, setPriceReportProducts] = useState([])
  const [customerPriceReports, setCustomerPriceReports] = useState([])
  const [customerReports, setCustomerReports] = useState([])
  const [priceReportBusy, setPriceReportBusy] = useState(false)
  const [dashboard, setDashboard] = useState(null)
  const [scanHistory, setScanHistory] = useState({ items: [], page: 1, page_size: 20, total: 0 })
  const [scanHistoryPage, setScanHistoryPage] = useState(1)
  const [scanHistoryLoadedKey, setScanHistoryLoadedKey] = useState('')
  const [notice, setNotice] = useState('')
  const [verificationEmail, setVerificationEmail] = useState('')
  const [verificationResendAfterSeconds, setVerificationResendAfterSeconds] = useState(0)
  const [theme, setTheme] = useState(() => {
    return loadPublicPreference('hubiye.public.theme', ['light', 'dark'], 'light')
  })
  const [language, setLanguage] = useState(() => {
    return loadPublicPreference('hubiye.public.language', ['en', 'so'], 'en')
  })
  const t = useCallback((text) => translatePublicText(language, text), [language])

  useEffect(() => {
    if (routePath !== '/verify-email' || emailOtpEnabled) return undefined
    let active = true
    publicRequest('/auth/customer/email-verification/status')
      .then(({ enabled }) => {
        if (!active) return
        setEmailOtpEnabled(enabled)
        if (enabled) {
          setPage('verifyEmail')
          return
        }
        window.history.replaceState({}, '', '/login')
        setRoutePath('/login')
        setPage('login')
      })
      .catch((requestError) => {
        if (!active) return
        window.history.replaceState({}, '', '/login')
        setRoutePath('/login')
        setPage('login')
        setError(requestError.message)
      })
    return () => { active = false }
  }, [emailOtpEnabled, routePath])

  useEffect(() => {
    if (!filterSheetOpen) return undefined

    const filterSheet = filterSheetRef.current
    const filterButton = filterButtonRef.current
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const focusTimer = window.setTimeout(() => {
      filterSheet?.querySelector('select, button')?.focus()
    }, 40)
    function handleFilterKeyDown(event) {
      if (event.key === 'Escape') {
        event.preventDefault()
        setFilterSheetOpen(false)
        return
      }
      if (event.key === 'Tab' && filterSheet) {
        const focusable = [...filterSheet.querySelectorAll('select, button:not(:disabled)')]
        if (!focusable.length) return
        const first = focusable[0]
        const last = focusable[focusable.length - 1]
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault()
          last.focus()
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault()
          first.focus()
        }
      }
    }

    document.addEventListener('keydown', handleFilterKeyDown)
    return () => {
      window.clearTimeout(focusTimer)
      document.removeEventListener('keydown', handleFilterKeyDown)
      document.body.style.overflow = previousOverflow
      filterButton?.focus()
    }
  }, [filterSheetOpen])

  useEffect(() => {
    savePublicPreference('hubiye.public.theme', theme)
  }, [theme])

  useEffect(() => {
    savePublicPreference('hubiye.public.language', language)
  }, [language])

  function navigate(path, allowEmailOtpRoute = false) {
    const nextPage = pageFromPath(path, emailOtpEnabled || allowEmailOtpRoute)
    const nextPath = path === '/verify-email' && nextPage !== 'verifyEmail' ? '/login' : path
    if (['products', 'latest'].includes(nextPage)) setCatalogPage(1)
    window.history.pushState({}, '', nextPath)
    setRoutePath(nextPath)
    setPage(nextPage)
    setNotificationOpen(false)
    setMobileMenuOpen(false)
    if (['home', 'products', 'latest', 'overpricing'].includes(nextPage)) setLoading(true)
    if (nextPage === 'product') setProductDetail(null)
    setError('')
    setNotice('')
    window.scrollTo({
      top: 0,
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
    })
  }

  useEffect(() => {
    if (!mobileMenuOpen) return undefined
    function handleMenuKeyDown(event) {
      if (event.key === 'Escape') {
        setMobileMenuOpen(false)
        mobileMenuTriggerRef.current?.focus()
      }
    }
    document.addEventListener('keydown', handleMenuKeyDown)
    return () => document.removeEventListener('keydown', handleMenuKeyDown)
  }, [mobileMenuOpen])

  useEffect(() => {
    const desktopQuery = window.matchMedia('(min-width: 901px)')
    const closeMenuOnDesktop = (event) => {
      if (event.matches) setMobileMenuOpen(false)
    }
    desktopQuery.addEventListener('change', closeMenuOnDesktop)
    return () => desktopQuery.removeEventListener('change', closeMenuOnDesktop)
  }, [])

  useEffect(() => {
    const handlePopState = () => {
      const currentPath = window.location.pathname
      const nextPage = pageFromPath(currentPath, emailOtpEnabled)
      setRoutePath(currentPath)
      setPage(nextPage)
      setNotificationOpen(false)
      setMobileMenuOpen(false)
      setError('')
      if (['home', 'products', 'latest', 'overpricing'].includes(nextPage)) setLoading(true)
      if (nextPage === 'product') setProductDetail(null)
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [emailOtpEnabled])

  const customerRequest = useCallback(async (path, init = {}, currentSession = session) => {
    const send = (accessToken) =>
      fetch(`${API_BASE_URL}${path}`, {
        ...init,
        credentials: 'include',
        headers: {
          ...(init.body && !(init.body instanceof FormData)
            ? { 'Content-Type': 'application/json' }
            : {}),
          ...init.headers,
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        },
      })
    let response = await send(currentSession?.accessToken)
    let activeSession = currentSession
    if (response.status === 401 && path !== '/auth/customer/refresh') {
      const refreshResponse = await fetch(`${API_BASE_URL}/auth/customer/refresh`, {
        method: 'POST',
        credentials: 'include',
      })
      const refreshed = await refreshResponse.json()
      if (!refreshResponse.ok) {
        setSession(null)
        setProfile(null)
        const refreshError = new Error('Your session expired. Please sign in again.')
        refreshError.status = refreshResponse.status
        throw refreshError
      }
      activeSession = {
        accessToken: refreshed.access_token,
      }
      setSession(activeSession)
      setProfile(refreshed.profile)
      response = await send(activeSession.accessToken)
    }
    const payload = response.status === 204 ? null : await response.json()
    if (!response.ok) {
      const requestError = new Error(
        formatApiError(payload?.detail, 'The request could not be completed.'),
      )
      requestError.status = response.status
      throw requestError
    }
    return { payload, session: activeSession }
  }, [session])

  useEffect(() => {
    let active = true
    Promise.all([
      publicRequest('/public/locations'),
      publicRequest('/public/filters'),
    ])
      .then(([locationRows, catalogFilters]) => {
        if (!active) return
        setLocations(locationRows)
        setFilters(catalogFilters)
        setCategoryCount(catalogFilters.categories.length)
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!['home', 'products', 'latest'].includes(page)) return
    let active = true
    const params = new URLSearchParams()
    let path = '/public/products/latest?page_size=4'
    if (page === 'products') {
      path = `/public/products?page=${catalogPage}&page_size=24`
      if (submittedQuery) params.set('query', submittedQuery)
      if (category) params.set('category', category)
      if (brand) params.set('brand', brand)
      if (manufacturer) params.set('manufacturer', manufacturer)
      if (cityId) params.set('city_id', cityId)
      if (regionId) params.set('region_id', regionId)
    }
    if (page === 'latest') {
      path = `/public/products/latest?page=${catalogPage}&page_size=8`
      if (cityId) params.set('city_id', cityId)
      if (regionId) params.set('region_id', regionId)
    }
    if (page !== 'home' && params.size) path += `&${params.toString()}`
    publicRequest(path)
      .then((result) => {
        if (active) {
          setProducts(result.items)
          setCatalogTotal(result.total)
          if (page === 'home') setApprovedProductCount(result.total)
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [page, submittedQuery, category, brand, manufacturer, cityId, regionId, catalogPage])

  useEffect(() => {
    let active = true
    publicRequest('/public/recalls')
      .then((notices) => {
        if (active) {
          setRecalls(notices)
          setRecallsError('')
          setRecallsLoaded(true)
        }
      })
      .catch((requestError) => {
        if (active) {
          setRecallsError(requestError.message)
          setRecallsLoaded(true)
        }
      })
    return () => { active = false }
  }, [recallsReloadCount])

  useEffect(() => {
    if (!notificationOpen) return undefined

    const panel = notificationPanelRef.current
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const focusTimer = window.setTimeout(() => {
      panel?.querySelector('button, a[href]')?.focus()
    }, 40)
    function handleNotificationKeyDown(event) {
      if (event.key === 'Escape') {
        event.preventDefault()
        setNotificationOpen(false)
        return
      }
      if (event.key !== 'Tab' || !panel) return
      const focusable = [...panel.querySelectorAll('button:not(:disabled), a[href]')]
      if (!focusable.length) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', handleNotificationKeyDown)
    return () => {
      window.clearTimeout(focusTimer)
      document.removeEventListener('keydown', handleNotificationKeyDown)
      document.body.style.overflow = previousOverflow
      notificationTriggerRef.current?.focus()
    }
  }, [notificationOpen])

  useEffect(() => {
    if (page !== 'product') return
    const productId = routePath.split('/').pop()
    let active = true
    publicRequest(`/public/products/${encodeURIComponent(productId)}`)
      .then((product) => {
        if (active) setProductDetail(product)
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
    return () => { active = false }
  }, [page, routePath])

  useEffect(() => {
    if (page !== 'overpricing') return
    let active = true
    async function loadPriceReports() {
      try {
        const catalog = await publicRequest('/public/products?page_size=50')
        if (active) setPriceReportProducts(catalog.items)
        if (session) {
          const { payload, session: activeSession } = await customerRequest(
            '/customer/price-reports',
            {},
            session,
          )
          if (active) {
            setCustomerPriceReports(payload)
            setSession(activeSession)
          }
        } else if (active) {
          setCustomerPriceReports([])
        }
      } catch (requestError) {
        if (active) setError(requestError.message)
      } finally {
        if (active) setLoading(false)
      }
    }
    loadPriceReports()
    return () => { active = false }
  }, [customerRequest, page, session])

  useEffect(() => {
    if (page !== 'scanHistory' || !session) return
    let active = true
    const requestKey = `${session.accessToken}:${scanHistoryPage}`
    Promise.resolve()
      .then(() =>
        customerRequest(`/customer/scans?page=${scanHistoryPage}&page_size=20`, {}, session),
      )
      .then(({ payload, session: activeSession }) => {
        if (!active) return
        setSession(activeSession)
        setScanHistory(payload)
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setScanHistoryLoadedKey(requestKey)
      })
    return () => { active = false }
  }, [customerRequest, page, scanHistoryPage, session])

  const loadCustomerDashboard = useCallback(async (currentSession = session) => {
    const { payload, session: dashboardSession } = await customerRequest(
      '/customer/dashboard',
      {},
      currentSession,
    )
    const { payload: reports, session: activeSession } = await customerRequest(
      '/customer/reports',
      {},
      dashboardSession,
    )
    setSession(activeSession)
    setProfile(payload.profile)
    setDashboard(payload)
    setSavedIds(payload.saved_products.map(({ product }) => product.id))
    setCustomerReports(reports)
  }, [customerRequest, session])

  useEffect(() => {
    if (sessionRestoreAttempted.current || session || ['login', 'register'].includes(page)) return
    sessionRestoreAttempted.current = true
    async function restoreSession() {
      await Promise.resolve()
      let payload
      let restoredSession
      try {
        const refreshed = await customerRequest(
          '/auth/customer/refresh',
          { method: 'POST' },
          null,
        )
        payload = refreshed.payload
        restoredSession = refreshed.session
      } catch (requestError) {
        if (requestError instanceof TypeError) {
          setError(t('Unable to verify your remembered sign-in. Check the API connection and try again.'))
        } else if (requestError.status === 401) {
          setNotice(t('Your remembered sign-in expired. Please sign in again.'))
        } else {
          setError(`Unable to restore your customer session: ${requestError.message}`)
        }
        return
      }
      setSession(restoredSession)
      setProfile(payload.profile)
      try {
        await loadCustomerDashboard(restoredSession)
      } catch (requestError) {
        setError(`Your remembered sign-in was restored, but the dashboard could not be loaded: ${requestError.message}`)
      }
    }
    void restoreSession()
  }, [customerRequest, loadCustomerDashboard, page, session, t])

  useEffect(() => {
    if (page !== 'security' || !session) return
    let active = true
    Promise.resolve()
      .then(() => {
        if (!active) return null
        setSessionsLoading(true)
        return customerRequest('/customer/sessions')
      })
      .then((result) => {
        if (!active || !result) return
        const { payload, session: activeSession } = result
        setCustomerSessions(payload)
        setSession(activeSession)
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setSessionsLoading(false)
      })
    return () => { active = false }
  }, [customerRequest, page, session])

  async function openCustomerDashboard() {
    if (!session) {
      navigate('/login')
      return
    }
    try {
      await loadCustomerDashboard()
      navigate('/dashboard')
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function finishCustomerSignIn(payload) {
    const activeSession = {
      accessToken: payload.access_token,
    }
    setSession(activeSession)
    setProfile(payload.profile)
    setCustomerSessions([])
    navigate('/dashboard')
    try {
      await loadCustomerDashboard(activeSession)
    } catch (requestError) {
      setError(`You are signed in, but the dashboard could not be loaded: ${requestError.message}`)
    }
  }

  async function handleLogin({ identifier, password, remember_me: rememberMe }) {
    setError('')
    try {
      const { payload } = await customerRequest(
        '/auth/customer/login',
        { method: 'POST', body: JSON.stringify({ identifier, password, remember_me: rememberMe }) },
        null,
      )
      await finishCustomerSignIn(payload)
    } catch (requestError) {
      throw new Error(requestError instanceof TypeError
        ? 'Unable to reach HUBIYE. Check the API URL and server status.'
        : requestError.message)
    }
  }

  async function requestPasswordReset(identifier) {
    setError('')
    try {
      return await publicRequest('/auth/customer/password-reset/request', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier: identifier.trim() }),
      })
    } catch (requestError) {
      throw new Error(requestError instanceof TypeError
        ? 'Unable to reach HUBIYE. Check the API URL and server status.'
        : requestError.message)
    }
  }

  async function resetPassword(payload) {
    setError('')
    try {
      return await publicRequest('/auth/customer/password-reset/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
    } catch (requestError) {
      throw new Error(requestError instanceof TypeError
        ? 'Unable to reach HUBIYE. Check the API URL and server status.'
        : requestError.message)
    }
  }

  async function handleRegister(registration) {
    setError('')
    try {
      const { remember_me: rememberMe, ...registrationPayload } = registration
      const { payload } = await customerRequest(
        '/auth/customer/register',
        {
          method: 'POST',
          body: JSON.stringify({ ...registrationPayload, remember_me: rememberMe }),
        },
        null,
      )
      if (payload.access_token) {
        await finishCustomerSignIn(payload)
        return
      }
      if (payload.verification_required === false) {
        throw new Error(payload.message)
      }
      setVerificationEmail(registrationPayload.email)
      setVerificationResendAfterSeconds(payload.resend_after_seconds)
      setEmailOtpEnabled(true)
      navigate('/verify-email', true)
    } catch (requestError) {
      throw new Error(requestError instanceof TypeError
        ? 'Unable to reach HUBIYE. Check the API URL and server status.'
        : requestError.message)
    }
  }

  async function resendEmailVerification(email) {
    setError('')
    try {
      const { payload } = await customerRequest(
        '/auth/customer/email-verification/resend',
        { method: 'POST', body: JSON.stringify({ email }) },
        null,
      )
      setVerificationResendAfterSeconds(payload.resend_after_seconds)
      return payload
    } catch (requestError) {
      throw new Error(requestError instanceof TypeError
        ? 'Unable to reach HUBIYE. Check the API URL and server status.'
        : requestError.message)
    }
  }

  async function verifyCustomerEmail(payload) {
    setError('')
    try {
      return await customerRequest(
        '/auth/customer/email-verification/verify',
        { method: 'POST', body: JSON.stringify(payload) },
        null,
      )
    } catch (requestError) {
      throw new Error(requestError instanceof TypeError
        ? 'Unable to reach HUBIYE. Check the API URL and server status.'
        : requestError.message)
    }
  }

  function handleEmailVerificationRequired(identifier) {
    setVerificationEmail(identifier.includes('@') ? identifier.trim().toLowerCase() : '')
    setVerificationResendAfterSeconds(0)
    setEmailOtpEnabled(true)
    navigate('/verify-email', true)
  }

  async function handleLogout() {
    setMobileMenuOpen(false)
    let logoutError = ''
    try {
      if (session) await customerRequest('/auth/customer/logout', { method: 'POST' })
    } catch (requestError) {
      logoutError = requestError.message
    } finally {
      setSession(null)
      setProfile(null)
      setDashboard(null)
      setCustomerReports([])
      setCustomerSessions([])
      navigate('/')
      if (logoutError) setError(logoutError)
    }
  }

  async function handleSave(product) {
    if (!session) {
      navigate('/login')
      return
    }
    try {
      if (savedIds.includes(product.id)) {
        await customerRequest(`/customer/saved-products/${product.id}`, { method: 'DELETE' })
        setSavedIds((current) => current.filter((id) => id !== product.id))
        setNotice(t('Product removed from your saved list.'))
      } else {
        await customerRequest(`/customer/saved-products/${product.id}`, { method: 'POST' })
        setSavedIds((current) => [...current, product.id])
        setNotice(t('Product saved to your account.'))
      }
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function handlePasswordChange(event) {
    event.preventDefault()
    setError('')
    try {
      await customerRequest('/customer/password', {
        method: 'POST',
        body: JSON.stringify(passwordForm),
      })
      setPasswordForm({ current_password: '', new_password: '' })
      setNotice(t('Your password has been updated.'))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function handleProfileUpdate(event) {
    event.preventDefault()
    setError('')
    const formData = new FormData(event.currentTarget)
    const update = {
      full_name: String(formData.get('full_name') || '').trim(),
      city_id: String(formData.get('city_id') || ''),
    }
    try {
      const { payload, session: activeSession } = await customerRequest(
        '/customer/profile',
        { method: 'PATCH', body: JSON.stringify(update) },
      )
      setSession(activeSession)
      setProfile(payload)
      setNotice(t('Your profile has been updated.'))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function handleRevokeAllSessions() {
    if (!window.confirm(t('Confirm signing out all active sessions'))) return
    setError('')
    try {
      await customerRequest('/customer/sessions/revoke-all', { method: 'POST' })
      setCustomerSessions([])
      setSession(null)
      setProfile(null)
      setDashboard(null)
      setCustomerReports([])
      navigate('/login')
      setNotice(t('All active sessions have been signed out.'))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function handleReport(event) {
    event.preventDefault()
    setError('')
    try {
      await customerRequest('/customer/reports', {
        method: 'POST',
        body: JSON.stringify({
          ...reportForm,
          product_id: reportForm.product_id || null,
        }),
      })
      setReportForm({ product_id: '', report_type: 'PRODUCT_QUALITY', description: '' })
      setNotice(t('Your report has been submitted to the government team.'))
      await loadCustomerDashboard()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function handlePriceReport(event) {
    event.preventDefault()
    const formElement = event.currentTarget
    if (!session) {
      navigate('/login')
      return
    }
    setError('')
    setNotice('')
    setPriceReportBusy(true)
    const formData = new FormData()
    Object.entries(priceReportForm).forEach(([key, value]) => {
      if (key === 'location_type') return
      if ((key === 'city_id' || key === 'region_id') && !value) return
      formData.append(key, value)
    })
    const receipt = event.currentTarget.elements.receipt.files[0]
    if (receipt) formData.append('receipt', receipt)
    try {
      const { payload, session: activeSession } = await customerRequest(
        '/customer/price-reports',
        { method: 'POST', body: formData },
      )
      setSession(activeSession)
      setNotice(`Your report for ${payload.product_name} was submitted. Current status: ${payload.status.replaceAll('_', ' ')}.`)
      setPriceReportForm((current) => ({
        ...current,
        seller_name: '',
        actual_price: '',
        description: '',
        report_date: TODAY,
      }))
      formElement.reset()
      const { payload: reports, session: refreshedSession } = await customerRequest(
        '/customer/price-reports',
        {},
        activeSession,
      )
      setCustomerPriceReports(reports)
      setSession(refreshedSession)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setPriceReportBusy(false)
    }
  }

  function startPriceReport(product) {
    const mrp = product.official_prices?.find((price) => price.price_type === 'MAXIMUM_RETAIL')
    setPriceReportForm((current) => ({
      ...current,
      product_id: product.id,
      currency: mrp?.currency ?? '',
    }))
    navigate(session ? '/overpricing' : '/login')
  }

  function retryRecalls() {
    setRecallsLoaded(false)
    setRecallsReloadCount((current) => current + 1)
  }

  function renderProducts(items, isLoading = loading) {
    return (
      <ProductGrid
        error={error}
        loading={isLoading}
        onOpen={(id) => navigate(`/products/${id}`)}
        onSave={handleSave}
        products={items}
        savedIds={savedIds}
      />
    )
  }

  function renderCatalogFilters(className = 'catalog-filters') {
    return (
      <div className={className}>
        <label>{t('Category')}<select onChange={(event) => { setLoading(true); setCatalogPage(1); setCategory(event.target.value) }} value={category}><option value="">{t('All categories')}</option>{filters.categories.map((value) => <option key={value} value={value}>{value}</option>)}</select><ChevronDown size={14} /></label>
        <label>{t('Brand')}<select onChange={(event) => { setLoading(true); setCatalogPage(1); setBrand(event.target.value) }} value={brand}><option value="">{t('All brands')}</option>{filters.brands.map((value) => <option key={value} value={value}>{value}</option>)}</select><ChevronDown size={14} /></label>
        <label>{t('Manufacturer')}<select onChange={(event) => { setLoading(true); setCatalogPage(1); setManufacturer(event.target.value) }} value={manufacturer}><option value="">{t('All manufacturers')}</option>{filters.manufacturers.map((value) => <option key={value} value={value}>{value}</option>)}</select><ChevronDown size={14} /></label>
        <label>{t('Region')}<select onChange={(event) => { setLoading(true); setCatalogPage(1); setRegionId(event.target.value); setCityId('') }} value={regionId}><option value="">{t('All regions')}</option>{regions.map((region) => <option key={region.id} value={region.id}>{region.name}</option>)}</select><ChevronDown size={14} /></label>
        <label>{t('City')}<select onChange={(event) => { setLoading(true); setCatalogPage(1); setCityId(event.target.value) }} value={cityId}><option value="">{t('All cities')}</option>{filteredLocations.map((location) => <option key={location.id} value={location.id}>{location.name} · {location.region}</option>)}</select><ChevronDown size={14} /></label>
      </div>
    )
  }

  function clearCatalogFilters() {
    setLoading(true)
    setCatalogPage(1)
    setCategory('')
    setBrand('')
    setManufacturer('')
    setRegionId('')
    setCityId('')
  }

  function renderCategoryPills() {
    if (!filters.categories.length) return null
    return (
      <div aria-label={t('Filter by category')} className="public-category-pills" role="group">
        <button
          aria-pressed={!category}
          className={!category ? 'is-active' : ''}
          onClick={() => { setLoading(true); setCatalogPage(1); setCategory('') }}
          type="button"
        >{t('All categories')}</button>
        {filters.categories.map((value) => (
          <button
            aria-pressed={category === value}
            className={category === value ? 'is-active' : ''}
            key={value}
            onClick={() => { setLoading(true); setCatalogPage(1); setCategory(value) }}
            type="button"
          >{value}</button>
        ))}
      </div>
    )
  }

  function renderCatalogPagination() {
    if (!['products', 'latest'].includes(page) || catalogTotal === 0) return null
    const pageSize = page === 'products' ? 24 : 8
    const pageCount = Math.ceil(catalogTotal / pageSize)
    if (pageCount <= 1) return null
    const firstItem = (catalogPage - 1) * pageSize + 1
    const lastItem = Math.min(catalogPage * pageSize, catalogTotal)
    return (
        <nav aria-label={t('Product results pagination')} className="catalog-pagination scan-history-pagination">
        <span aria-live="polite">
        {t('Showing')} {firstItem}–{lastItem} {t('of')} {catalogTotal.toLocaleString()} {t('products')} · {t('Page')} {catalogPage} {t('of')} {pageCount}
        </span>
        <div>
          <button
            disabled={catalogPage <= 1 || loading}
            onClick={() => { setLoading(true); setCatalogPage((current) => Math.max(1, current - 1)) }}
            type="button"
          ><ChevronLeft size={15} /> {t('Previous')}</button>
          <button
            disabled={catalogPage >= pageCount || loading}
            onClick={() => { setLoading(true); setCatalogPage((current) => Math.min(pageCount, current + 1)) }}
            type="button"
          >{t('Next')} <ChevronRight size={15} /></button>
        </div>
      </nav>
    )
  }

  const regions = [...new Map(
    locations.map((location) => [
      location.region_id,
      { id: location.region_id, name: location.region },
    ]),
  ).values()]
  const filteredLocations = regionId
    ? locations.filter((location) => String(location.region_id) === String(regionId))
    : locations
  const selectedPriceReportProduct = priceReportProducts.find(
    (product) => product.id === priceReportForm.product_id,
  )
  const selectedReportMrp = selectedPriceReportProduct?.official_prices?.find(
    (price) => price.price_type === 'MAXIMUM_RETAIL',
  )
  const currentProductId = routePath.startsWith('/products/')
    ? routePath.split('/').pop()
    : ''
  const heroProduct = products.find((product) => product.image_url)
  const scanHistoryLoading =
    page === 'scanHistory' &&
    Boolean(session) &&
    scanHistoryLoadedKey !== `${session.accessToken}:${scanHistoryPage}`
  const isCustomerAuthPage = [
    'login',
    'register',
    'verifyEmail',
    'forgotPassword',
    'resetPassword',
    'terms',
    'privacy',
  ].includes(page) || (['dashboard', 'profile', 'security'].includes(page) && !session)

  return (
    <PublicPreferencesProvider language={language} theme={theme}>
    <div className="public-app" data-language={language} data-theme={theme} lang={language}>
      <header className={`public-header${mobileMenuOpen ? ' public-menu-open' : ''}`}>
        <a aria-label="HUBIYE PRO" className="public-brand" href="/" onClick={(event) => { event.preventDefault(); navigate('/') }}>
          <BrandLogo className="public-brand-mark" surface={theme === 'dark' ? 'dark' : 'light'} />
        </a>
        <div aria-label="Public website preferences" className="public-preferences">
          <button
            aria-label={t(theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme')}
            aria-pressed={theme === 'dark'}
            className="public-preference-button public-theme-toggle"
            onClick={() => setTheme((current) => current === 'dark' ? 'light' : 'dark')}
            title={t(theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme')}
            type="button"
          >
            <span aria-hidden="true" className={`public-theme-switch ${theme === 'dark' ? 'is-dark' : ''}`}>
              <Sun className="public-theme-sun" size={13} />
              <Moon className="public-theme-moon" size={13} />
              <span className="public-theme-thumb" />
            </span>
            <span className="preference-label">{t(theme === 'dark' ? 'Light mode' : 'Dark mode')}</span>
          </button>
          <label className="public-preference-button language-toggle">
            <Globe2 aria-hidden="true" size={15} />
            <select
              aria-label={t('Select language')}
              onChange={(event) => setLanguage(event.target.value)}
              value={language}
            >
              <option value="en">English</option>
              <option value="so">Soomaali</option>
            </select>
            <ChevronDown aria-hidden="true" size={13} />
          </label>
          <button
            aria-controls="public-notification-panel"
            aria-expanded={notificationOpen}
            aria-label={`${t('Product safety notifications')}${recallsLoaded && recalls.length ? `, ${recalls.length} ${t('active recall notices')}` : ''}`}
            className={`public-notification-toggle ${notificationOpen ? 'is-open' : ''}`}
            onClick={(event) => {
              notificationTriggerRef.current = event.currentTarget
              setNotificationOpen((open) => !open)
            }}
            title={recallsLoaded && recalls.length ? `${recalls.length} ${t('active recall notices')}` : t('Product safety notifications')}
            type="button"
          >
            <Bell size={17} />
            {recallsLoaded && recalls.length > 0 && <span className="public-notification-count">{recalls.length > 9 ? '9+' : recalls.length}</span>}
          </button>
        </div>
        <button
          aria-controls="public-top-nav"
          aria-expanded={mobileMenuOpen}
          aria-label={t(mobileMenuOpen ? 'Close menu' : 'Open menu')}
          className="public-mobile-toggle"
          onClick={() => setMobileMenuOpen((open) => !open)}
          ref={mobileMenuTriggerRef}
          type="button"
        >
          <span className={`public-menu-icon${mobileMenuOpen ? ' is-hidden' : ' is-visible'}`}>
            <Menu aria-hidden="true" size={21} />
          </span>
          <span className={`public-menu-icon public-menu-icon-close${mobileMenuOpen ? ' is-visible' : ' is-hidden'}`}>
            <X aria-hidden="true" size={21} />
          </span>
        </button>
        {mobileMenuOpen && (
          <div
            aria-hidden="true"
            className="public-menu-backdrop is-visible"
            onClick={() => setMobileMenuOpen(false)}
          />
        )}
        <nav
          aria-label={t('Main navigation')}
          className={`public-top-nav${mobileMenuOpen ? ' public-nav-open' : ''}`}
          id="public-top-nav"
        >
          <a aria-current={page === 'home' ? 'page' : undefined} href="/" onClick={(event) => { event.preventDefault(); navigate('/') }}>{t('Home')}</a>
          <a aria-current={['products', 'product'].includes(page) ? 'page' : undefined} href="/products" onClick={(event) => { event.preventDefault(); navigate('/products') }}>{t('Products')}</a>
          <a aria-current={page === 'verify' ? 'page' : undefined} className="public-top-nav-scan" href="/verify" onClick={(event) => { event.preventDefault(); navigate('/verify') }}><QrCode aria-hidden="true" size={16} /> {t('Scan QR code')}</a>
          <a aria-current={page === 'latest' ? 'page' : undefined} href="/latest" onClick={(event) => { event.preventDefault(); navigate('/latest') }}>{t('Latest products')}</a>
          <a aria-current={page === 'about' ? 'page' : undefined} href="/about" onClick={(event) => { event.preventDefault(); navigate('/about') }}>{t('About us')}</a>
          <a aria-current={page === 'contact' ? 'page' : undefined} href="/contact" onClick={(event) => { event.preventDefault(); navigate('/contact') }}>{t('Contact')}</a>
          {!session ? (
            <a
              aria-label={t('Login')}
              className="public-top-login"
              href="/login"
              onClick={(event) => { event.preventDefault(); navigate('/login') }}
            ><LogIn size={16} /> {t('Login')}</a>
          ) : (
            <div className="public-top-account-actions">
              <button className="public-top-login" onClick={openCustomerDashboard} type="button"><CircleUserRound size={16} /> {t('My account')}</button>
              <button className="public-top-signout" onClick={handleLogout} type="button"><LogOut size={15} /> {t('Sign out')}</button>
            </div>
          )}
        </nav>
      </header>

      {notificationOpen && (
        <div
          className="public-notification-layer"
          onClick={(event) => {
            if (event.target === event.currentTarget) setNotificationOpen(false)
          }}
        >
          <section
            aria-labelledby="public-notification-title"
            aria-modal="true"
            className="public-notification-panel"
            id="public-notification-panel"
            ref={notificationPanelRef}
            role="dialog"
          >
            <div className="public-notification-heading">
              <div>
                <span className="public-eyebrow">{t('SAFETY UPDATES')}</span>
                <h2 id="public-notification-title">{t('Product safety notifications')}</h2>
                <p>{t('Public recall notices announced by government authorities.')}</p>
              </div>
              <button
                aria-label={t('Close notifications')}
                className="public-notification-close"
                onClick={() => setNotificationOpen(false)}
                type="button"
              ><X size={18} /></button>
            </div>
            {!recallsLoaded ? (
              <div aria-live="polite" className="public-notification-state">
                <LoaderCircle className="spin" size={19} /> {t('Loading safety notifications…')}
              </div>
            ) : recallsError ? (
              <div className="public-notification-state error-message" role="alert">
                <AlertCircle size={18} />
                <span>{t(recallsError)}</span>
                <button
                  className="public-button public-button-outline public-button-small"
                  onClick={() => {
                    retryRecalls()
                  }}
                  type="button"
                >{t('Retry')}</button>
              </div>
            ) : recalls.length ? (
              <div aria-live="polite" className="public-notification-list">
                {recalls.slice(0, 3).map((recall) => (
                  <article className="public-notification-item" key={`${recall.product_name}:${recall.recorded_at}`}>
                    <span className="public-notification-item-icon"><AlertCircle size={17} /></span>
                    <div>
                      <strong>{recall.product_name}</strong>
                      {recall.brand && <small>{recall.brand}</small>}
                      <p>{recall.reason}</p>
                      <time dateTime={recall.recorded_at}>{new Date(recall.recorded_at).toLocaleDateString(language === 'so' ? 'so-SO' : 'en-US')}</time>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <div className="public-notification-state">
                <BadgeCheck size={20} />
                <span>{t('There are no active public product recalls in the current government records.')}</span>
              </div>
            )}
            <button
              className="public-button public-notification-view-all"
              onClick={() => navigate('/notifications')}
              type="button"
            >{t('View all')} <ArrowRight size={15} /></button>
          </section>
        </div>
      )}

      {filterSheetOpen && page === 'products' && (
        <div className="catalog-filter-overlay">
          <button
            aria-label={t('Close filters')}
            className="catalog-filter-backdrop"
            onClick={() => setFilterSheetOpen(false)}
            tabIndex={-1}
            type="button"
          />
          <section
            aria-labelledby="catalog-mobile-filters-title"
            aria-modal="true"
            className="catalog-filter-sheet"
            id="catalog-mobile-filters"
            ref={filterSheetRef}
            role="dialog"
          >
            <div className="catalog-filter-sheet-heading">
              <span className="catalog-filter-grabber" aria-hidden="true" />
              <div><span className="public-eyebrow">{t('PUBLIC CATALOG')}</span><h2 id="catalog-mobile-filters-title">{t('Filter products')}</h2></div>
              <button aria-label={t('Close filters')} className="catalog-filter-close" onClick={() => setFilterSheetOpen(false)} type="button"><X size={19} /></button>
            </div>
            {renderCatalogFilters('catalog-filters catalog-filters-sheet')}
            <div className="catalog-filter-sheet-actions">
              <button className="catalog-filter-reset" onClick={clearCatalogFilters} type="button">{t('Clear all')}</button>
              <button className="public-button" onClick={() => setFilterSheetOpen(false)} type="button">{t('Show results')}</button>
            </div>
          </section>
        </div>
      )}

      <main className="public-main">
        {notice && (
          <div className="public-notice" role="status">
            <Check size={16} /> {notice}
            <button aria-label={t('Dismiss message')} onClick={() => setNotice('')} type="button"><X size={15} /></button>
          </div>
        )}
        {error && !['products', 'latest', 'home'].includes(page) && (
          <div className="public-alert" role="alert"><AlertCircle size={17} /> {t(error)}</div>
        )}

        {page === 'home' && (
          <>
            <section className="public-hero">
              <div className="hero-glow hero-glow-one" />
              <div className="hero-glow hero-glow-two" />
              <div className="public-hero-copy">
                <span className="public-eyebrow public-welcome-message"><Sparkles size={15} /> {t('Welcome to HUBIYE PRO! Let’s make product safety easier.')}</span>
                <h1>{t('Verify Products')}<br /><span>{t('with Confidence')}</span></h1>
                <p>{t('Scan, search and verify your products instantly.')}</p>
                <div className="hero-actions">
                  <button className="public-button" onClick={() => navigate('/verify')} type="button">
                    <QrCode size={18} /> {t('Scan QR code')} <ArrowRight size={17} />
                  </button>
                  <button className="public-button public-button-white" onClick={() => navigate('/products')} type="button">
                    <Search size={17} /> {t('Search products')}
                  </button>
                </div>
                <div className="hero-trust"><ShieldCheck size={16} /> {t('Official information, sourced from government records')}</div>
                <div aria-label="Live catalog statistics" className="hero-live-stats">
                  <div><strong>{approvedProductCount === null ? '—' : approvedProductCount.toLocaleString()}</strong><span>{t('approved products')}</span></div>
                  <div><strong>{categoryCount === null ? '—' : categoryCount.toLocaleString()}</strong><span>{t('active categories')}</span></div>
                  <div><strong>{recallsLoaded ? recalls.length.toLocaleString() : '—'}</strong><span>{t('active public recalls')}</span></div>
                </div>
              </div>
              <div className="hero-visual" aria-hidden="true">
                {heroProduct ? (
                  <div className="hero-product-card">
                    <span className="hero-product-badge"><ShieldCheck size={15} /> {t('Approved')}</span>
                    <img alt="" src={`${API_BASE_URL.replace('/api/v1', '')}${heroProduct.image_url}`} />
                    <strong>{heroProduct.name}</strong>
                    <small>{heroProduct.brand || heroProduct.manufacturer}</small>
                    {heroProduct.official_mrp != null && (
                      <span className="hero-product-price">{heroProduct.currency} {Number(heroProduct.official_mrp).toFixed(2)}</span>
                    )}
                  </div>
                ) : (
                  <div className="hero-check-card">
                    <span><PackageCheck size={34} /></span>
                    <strong>{t('Verification preview')}</strong>
                    <small>{t('Official HUBIYE record')}</small>
                    <div className="hero-check-line"><i /><i /><i /></div>
                    <div className="hero-check-status"><BadgeCheck size={15} /> {t('Check live product status')}</div>
                  </div>
                )}
                <div className="hero-float hero-float-top"><ShieldCheck size={18} /> {t('Trusted by government')}</div>
                <div className="hero-float hero-float-bottom"><Check size={17} /> {t('Authentic information')}</div>
              </div>
            </section>
            <section className="public-home-search" aria-label={t('Product search')}>
              <form
                className="public-home-search-form"
                onSubmit={(event) => {
                  event.preventDefault()
                  setCatalogPage(1)
                  setSubmittedQuery(queryInput.trim())
                  navigate('/products')
                }}
              >
                <div className="public-home-search-input">
                  <Search size={19} />
                  <input
                    aria-label={t('Search products')}
                    onChange={(event) => setQueryInput(event.target.value)}
                    placeholder={t('Search name, brand, code or manufacturer')}
                    value={queryInput}
                  />
                  {queryInput && (
                    <button
                      aria-label={t('Clear search')}
                      className="public-search-clear"
                      onClick={() => {
                        setQueryInput('')
                        setSubmittedQuery('')
                        setCatalogPage(1)
                        setLoading(true)
                      }}
                      type="button"
                    ><X size={16} /></button>
                  )}
                </div>
                <button className="public-home-search-button" aria-label={t('Search')} type="submit">
                  <Search size={20} />
                </button>
              </form>
              <section className="public-home-categories" aria-label={t('Product categories')}>
                <div className="public-home-category-heading">
                  <div>
                    <span className="public-eyebrow">{t('DISCOVER')}</span>
                    <h2>{t('Product Categories')}</h2>
                  </div>
                  <button className="public-category-view-all" onClick={() => navigate('/products')} type="button">
                    {t('View all')} <ArrowRight size={15} />
                  </button>
                </div>
                <div className="public-home-category-grid">
                <button
                  className={`public-category-card category-all ${category === '' ? 'is-active' : ''}`}
                  onClick={() => {
                    setCategory('')
                    setCatalogPage(1)
                    navigate('/products')
                  }}
                  type="button"
                >
                  <span className="public-category-icon"><PackageCheck size={19} /></span>
                  <span className="public-category-copy"><strong>{t('All products')}</strong><small>{t('Browse the full catalog')}</small></span>
                  <ChevronRight size={15} />
                </button>
                {filters.categories.slice(0, 3).map((categoryName) => {
                  const CategoryIcon = getPublicCategoryIcon(categoryName)
                  return (
                  <button
                    className={`public-category-card ${category === categoryName ? 'is-active' : ''}`}
                    key={categoryName}
                    onClick={() => {
                      setCategory(categoryName)
                      setSubmittedQuery('')
                      setCatalogPage(1)
                      navigate('/products')
                    }}
                    type="button"
                  >
                    <span className="public-category-icon"><CategoryIcon size={19} /></span>
                    <span className="public-category-copy"><strong>{categoryName}</strong><small>{t('Browse products')}</small></span>
                    <ChevronRight size={15} />
                  </button>
                  )
                })}
                {filters.categories.length > 3 && (
                  <button
                    className="public-category-card"
                    aria-label={t('More categories')}
                    onClick={() => navigate('/products')}
                    type="button"
                  >
                    <span className="public-category-icon"><LayoutGrid size={19} /></span>
                    <span className="public-category-copy"><strong>{t('More')}</strong><small>{t('View all categories')}</small></span>
                    <ChevronRight size={15} />
                  </button>
                )}
                </div>
              </section>
            </section>
            <section className="public-section latest-preview">
              <div className="public-section-heading">
                <div><span className="public-eyebrow">{t('DISCOVER')}</span><h2>{t('Latest approved products')}</h2><p>{t('Browse products currently published by government administrators.')}</p></div>
                <button className="public-text-link" onClick={() => navigate('/latest')} type="button">{t('View all')} <ArrowRight size={16} /></button>
              </div>
              {renderProducts(products, loading)}
            </section>

            <section className="public-section verify-explainer">
              <div className="explainer-icon"><QrCode size={24} /></div>
              <div><span className="public-eyebrow">{t('HOW HUBIYE WORKS')}</span><h2>{t('Information you can trust')}</h2><p>{t('Explore official product records and check package QR codes against current government records.')}</p></div>
              <button className="public-button public-button-outline" onClick={() => navigate('/about')} type="button">{t('Learn about HUBIYE')} <ArrowRight size={16} /></button>
            </section>

            <section className="public-section recall-notices">
              <div className="public-section-heading">
                <div><span className="public-eyebrow">{t('SAFETY UPDATES')}</span><h2>{t('Government recall notices')}</h2><p>{t('Only active recalls officially announced for recalled products are shown.')}</p></div>
              </div>
              {!recallsLoaded ? (
                <div className="public-loading"><BrandLoadingIcon /> {t('Loading recall notices…')}</div>
              ) : recallsError ? (
                <div className="public-message error-message" role="alert">
                  <span>{t(recallsError)}</span>
                  <button className="public-button public-button-outline public-button-small" onClick={retryRecalls} type="button">{t('Retry')}</button>
                </div>
              ) : recalls.length ? (
                <div className="public-recall-grid">
                  {recalls.map((recall) => (
                    <article className="public-recall-card" key={`${recall.product_name}:${recall.recorded_at}`}>
                      <span><AlertCircle size={19} /></span>
                      <div>
                        <span className="public-eyebrow">{t('ACTIVE RECALL')}</span>
                        <h3>{recall.product_name}</h3>
                        {recall.brand && <p className="recall-brand">{recall.brand}</p>}
                        <p>{recall.reason}</p>
                        <small>{t('Recorded')} {new Date(recall.recorded_at).toLocaleDateString()}</small>
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="public-empty">
                  <span><BadgeCheck size={24} /></span>
                  <strong>{t('No active recall notices')}</strong>
                  <p>{t('There are no active public product recalls in the current government records.')}</p>
                </div>
              )}
            </section>
          </>
        )}

        {page === 'notifications' && (
          <section className="public-section notifications-page">
            <div className="public-page-heading">
              <span className="public-eyebrow">{t('SAFETY UPDATES')}</span>
              <h1>{t('Product safety notifications')}</h1>
              <p>{t('Public recall notices announced by government authorities.')}</p>
            </div>
            {!recallsLoaded ? (
              <div className="public-loading"><BrandLoadingIcon /> {t('Loading safety notifications…')}</div>
            ) : recallsError ? (
              <p className="public-message error-message">{recallsError}</p>
            ) : recalls.length ? (
              <div className="public-recall-grid">
                {recalls.map((recall) => (
                  <article className="public-recall-card" key={`${recall.product_name}:${recall.recorded_at}`}>
                    <span><AlertCircle size={19} /></span>
                    <div>
                      <span className="public-eyebrow">{t('ACTIVE RECALL')}</span>
                      <h3>{recall.product_name}</h3>
                      {recall.brand && <p className="recall-brand">{recall.brand}</p>}
                      <p>{recall.reason}</p>
                      <small>{t('Recorded')} {new Date(recall.recorded_at).toLocaleDateString()}</small>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <div className="public-empty">
                <span><Bell size={24} /></span>
                <strong>{t('No current public safety notifications')}</strong>
                <p>{t('There are no active recall notices in the government public records.')}</p>
              </div>
            )}
          </section>
        )}

        {page === 'products' && (
          <section className="public-section catalog-page">
            <div className="public-page-heading">
              <span className="public-eyebrow">{t('PUBLIC CATALOG')}</span>
              <h1>{t('Search approved products')}</h1>
              <p>{t('Only active products approved for public publication appear here.')}</p>
            </div>
            <form
              className="catalog-search"
              onSubmit={(event) => { event.preventDefault(); setLoading(true); setCatalogPage(1); setSubmittedQuery(queryInput.trim()) }}
            >
              <label className="catalog-search-input">
                <Search aria-hidden="true" size={19} />
                <input aria-label={t('Search products')} onChange={(event) => setQueryInput(event.target.value)} placeholder={t('Search name, product code, brand, or manufacturer')} value={queryInput} />
                {queryInput && (
                  <button
                    aria-label={t('Clear search')}
                    className="public-search-clear"
                    onClick={() => {
                      setQueryInput('')
                      setSubmittedQuery('')
                      setCatalogPage(1)
                      setLoading(true)
                    }}
                    type="button"
                  ><X size={16} /></button>
                )}
              </label>
              <button className="public-button" type="submit">{t('Search')}</button>
            </form>
            {renderCategoryPills()}
            <div className="catalog-filter-toolbar">
              <span>{t('Refine your results')}</span>
              <button
                aria-controls="catalog-mobile-filters"
                aria-expanded={filterSheetOpen}
                className="catalog-mobile-filter-button"
                onClick={() => setFilterSheetOpen(true)}
                ref={filterButtonRef}
                type="button"
              ><SlidersHorizontal size={17} /> {t('Filters')}</button>
            </div>
            {renderCatalogFilters()}
            <div className="catalog-results-heading"><h2>{t('Published products')}</h2><span>{t('PUBLIC GOVERNMENT RECORDS')}</span></div>
            {renderProducts(products)}
            {renderCatalogPagination()}
          </section>
        )}

        {page === 'latest' && (
          <section className="public-section catalog-page">
            <div className="public-page-heading">
              <span className="public-eyebrow">{t('NEWLY PUBLISHED')}</span>
              <h1>{t('Latest products by city')}</h1>
              <p>{t('Choose a city to see products specifically associated with that location.')}</p>
            </div>
            <div className="latest-location-filters">
              <label className="latest-city-filter"><MapPin size={18} /><select onChange={(event) => { setLoading(true); setCatalogPage(1); setRegionId(event.target.value); setCityId('') }} value={regionId}><option value="">{t('All regions')}</option>{regions.map((region) => <option key={region.id} value={region.id}>{region.name}</option>)}</select><ChevronDown size={15} /></label>
              <label className="latest-city-filter"><MapPin size={18} /><select onChange={(event) => { setLoading(true); setCatalogPage(1); setCityId(event.target.value) }} value={cityId}><option value="">{t('All cities')}</option>{filteredLocations.map((location) => <option key={location.id} value={location.id}>{location.name} · {location.region}</option>)}</select><ChevronDown size={15} /></label>
            </div>
            {renderProducts(products)}
            {renderCatalogPagination()}
          </section>
        )}

        {page === 'product' && (
          <section className="public-section public-detail-page">
            {!productDetail || productDetail.id !== currentProductId ? (
              error ? <div className="public-empty"><strong>{t('Product unavailable')}</strong><p>{t(error)}</p></div> : <div className="public-loading"><BrandLoadingIcon /> {t('Loading product record…')}</div>
            ) : (
              <>
                <button className="public-text-link detail-back" onClick={() => navigate('/products')} type="button">← {t('Back to products')}</button>
                <div className="product-detail-layout">
                  <div className="product-detail-image">
                    {productDetail.image_url ? <img alt={productDetail.name} src={`${API_BASE_URL.replace('/api/v1', '')}${productDetail.image_url}`} /> : <PackageCheck size={58} />}
                  </div>
                  <div className="product-detail-copy">
                    {productDetail.public_status === 'APPROVED' ? (
                      <span className="product-verified detail-badge"><BadgeCheck size={15} /> {t('Government approved')}</span>
                    ) : (
                      <div className="public-product-status-warning" role="alert">
                        <AlertCircle size={15} />
                        {t(productDetail.public_status === 'RECALLED' ? 'This product has been recalled. Do not use or sell it.' : productDetail.public_status === 'SUSPENDED' ? 'This product is suspended and is not currently approved.' : 'Current product status is unavailable; approval cannot be confirmed.')}
                      </div>
                    )}
                    <h1>{productDetail.name}</h1>
                    <p className="detail-brand">{productDetail.brand || t('Product')} · {productDetail.category}</p>
                    {productDetail.description && <p className="detail-description">{productDetail.description}</p>}
                    <dl className="product-facts">
                      <div><dt>{t('Product code')}</dt><dd>{productDetail.product_code}</dd></div>
                      <div><dt>{t('Manufacturer')}</dt><dd>{productDetail.manufacturer}</dd></div>
                      <div><dt>{t('Importer')}</dt><dd>{productDetail.importer === undefined ? t('Importer information is unavailable.') : productDetail.importer || t('Not specified')}</dd></div>
                      <div><dt>{t('Country of origin')}</dt><dd>{productDetail.country_of_origin || t('Not specified')}</dd></div>
                      <div><dt>{t('QR verification')}</dt><dd>{t(productDetail.qr_verification_available === true ? 'An active QR credential is available; scan the code to verify the product record.' : productDetail.qr_verification_available === false ? 'No active QR credential is available for this product.' : 'QR verification status is unavailable.')}</dd></div>
                      {productDetail.official_prices?.length ? productDetail.official_prices.map((price) => (
                        <div key={price.price_type}>
                          <dt>{t(price.price_type === 'MAXIMUM_RETAIL' ? 'Official maximum retail price' : price.price_type === 'WHOLESALE' ? 'Official wholesale price' : 'Approved selling price')}</dt>
                          <dd>{price.currency} {Number(price.amount).toFixed(2)}</dd>
                        </div>
                      )) : <div><dt>{t('Official maximum retail price')}</dt><dd>{t('No official price published')}</dd></div>}
                    </dl>
                    <button className="public-button" onClick={() => handleSave(productDetail)} type="button"><Heart size={17} /> {t(savedIds.includes(productDetail.id) ? 'Saved product' : 'Save product')}</button>
                    <button className="public-button public-button-outline" onClick={() => startPriceReport(productDetail)} type="button"><FileText size={17} /> {t('Report a price concern')}</button>
                  </div>
                </div>
                {productDetail.public_status === 'RECALLED' && (
                  <section className="public-recall-card product-recall-detail" role="alert">
                    <span><AlertCircle size={19} /></span>
                    <div>
                      <h3>{t('Official recall notice')}</h3>
                      {productDetail.recall_notices?.length ? productDetail.recall_notices.map((notice) => (
                        <div key={`${notice.recorded_at}-${notice.reason}`}>
                          <p>{notice.reason}</p>
                          <small>{t('Recorded')}: {new Date(notice.recorded_at).toLocaleDateString()}</small>
                        </div>
                      )) : <p>{t('This product is recalled, but no public notice details are available.')}</p>}
                    </div>
                  </section>
                )}
                <div className="batch-public-card">
                  <h2>{t('Published batch information')}</h2>
                  {productDetail.batches.length ? (
                    <div className="public-batch-list">{productDetail.batches.map((batch) => <div key={batch.batch_code}><span>{batch.batch_code}{batch.manufacture_date && <small>{t('Manufactured')}: {batch.manufacture_date}</small>}</span><small>{t('Expiry')}: {batch.expiry_date || t('Not provided')}</small></div>)}</div>
                  ) : <p>{t('No public batch details are available.')}</p>}
                  <small>{t('Inspection records and internal government documents are not displayed.')}</small>
                </div>
              </>
            )}
          </section>
        )}

        {page === 'overpricing' && (
          <section className="public-section price-report-page">
            <div className="public-page-heading">
              <span className="public-eyebrow">{t('CUSTOMER PRICE REPORTING')}</span>
              <h1>{t('Report a possible overcharge')}</h1>
              <p>{t('Compare the price requested by a seller with HUBIYE’s published official maximum retail price.')}</p>
            </div>
            {!session ? (
              <div className="public-empty">
                <span><FileText size={24} /></span>
                <strong>{t('Sign in to submit or view your reports')}</strong>
                <p>{t('Only your verified customer account can access your submitted price reports.')}</p>
                <button className="public-button" onClick={() => navigate('/login')} type="button"><LogIn size={16} /> {t('Sign in')}</button>
              </div>
            ) : loading ? (
              <div className="public-loading"><BrandLoadingIcon /> {t('Loading public prices and your reports…')}</div>
            ) : (
              <div className="price-report-layout">
                <form className="customer-panel report-form price-report-form" onSubmit={handlePriceReport}>
                  <h2><FileText size={18} /> {t('Price concern details')}</h2>
                  <label>{t('Product')}<select onChange={(event) => {
                    const selected = priceReportProducts.find((product) => product.id === event.target.value)
                    const mrp = selected?.official_prices?.find((price) => price.price_type === 'MAXIMUM_RETAIL')
                    setPriceReportForm({ ...priceReportForm, product_id: event.target.value, currency: mrp?.currency ?? '' })
                  }} required value={priceReportForm.product_id}><option value="">{t('Choose an approved product')}</option>{priceReportProducts.map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label>
                  <div className="price-report-official"><span>{t('Official maximum retail price')}</span><strong>{selectedReportMrp ? `${selectedReportMrp.currency} ${Number(selectedReportMrp.amount).toFixed(2)}` : selectedPriceReportProduct ? t('No MRP is currently published') : t('Select a product')}</strong></div>
                  <label>{t('Shop or seller name')}<input maxLength="180" minLength="2" onChange={(event) => setPriceReportForm({ ...priceReportForm, seller_name: event.target.value })} required value={priceReportForm.seller_name} /></label>
                  <label>{t('Location level')}<select onChange={(event) => setPriceReportForm({
                    ...priceReportForm,
                    location_type: event.target.value,
                    city_id: '',
                    region_id: '',
                  })} value={priceReportForm.location_type}><option value="CITY">{t('City')}</option><option value="REGION">{t('Region')}</option></select></label>
                  <label>{t(priceReportForm.location_type === 'CITY' ? 'City' : 'Region')}<select onChange={(event) => setPriceReportForm({
                    ...priceReportForm,
                    city_id: priceReportForm.location_type === 'CITY' ? event.target.value : '',
                    region_id: priceReportForm.location_type === 'REGION' ? event.target.value : '',
                  })} required value={priceReportForm.location_type === 'CITY' ? priceReportForm.city_id : priceReportForm.region_id}>
                    <option value="">{t(priceReportForm.location_type === 'CITY' ? 'Choose the shop city' : 'Choose the shop region')}</option>
                    {priceReportForm.location_type === 'CITY'
                      ? locations.map((location) => <option key={location.id} value={location.id}>{location.name} · {location.region}</option>)
                      : regions.map((region) => <option key={region.id} value={region.id}>{region.name}</option>)}
                  </select></label>
                  <div className="price-report-inline-fields">
                    <label>{t('Price paid or requested')}<input min="0.01" onChange={(event) => setPriceReportForm({ ...priceReportForm, actual_price: event.target.value })} required step="0.01" type="number" value={priceReportForm.actual_price} /></label>
                    <label>{t('Currency')}<input maxLength="3" onChange={(event) => setPriceReportForm({ ...priceReportForm, currency: event.target.value.toUpperCase() })} pattern="[A-Z]{3}" required value={priceReportForm.currency} /></label>
                  </div>
                  <label>{t('Report date')}<input max={TODAY} onChange={(event) => setPriceReportForm({ ...priceReportForm, report_date: event.target.value })} required type="date" value={priceReportForm.report_date} /></label>
                  <label>{t('Description')}<textarea maxLength="5000" minLength="10" onChange={(event) => setPriceReportForm({ ...priceReportForm, description: event.target.value })} required value={priceReportForm.description} /></label>
                  <label>{t('Receipt image')} <span>{t('(optional · JPEG, PNG, or WebP · up to 5 MB)')}</span><input accept="image/jpeg,image/png,image/webp" name="receipt" type="file" /></label>
                  {error && <p className="form-error" role="alert">{t(error)}</p>}
                  {!selectedReportMrp && <p className="price-report-hint">{t('A current official maximum retail price is required before a price-comparison report can be submitted.')}</p>}
                  <button className="public-button public-form-submit" disabled={priceReportBusy || !selectedReportMrp || locations.length === 0} type="submit">{priceReportBusy ? t('Submitting…') : t('Submit price report')} <ArrowRight size={16} /></button>
                  <p className="price-report-disclaimer">{t('Customer-reported prices are evidence for review, not official government prices. HUBIYE cannot automatically prevent a shop from charging a different price.')}</p>
                </form>
                <article className="customer-panel price-report-history">
                  <div className="customer-panel-heading"><h2><ShieldCheck size={18} /> {t('Your submitted reports')}</h2></div>
                  {customerPriceReports.length ? customerPriceReports.map((report) => (
                    <div className="price-report-history-item" key={report.id}>
                      <div><strong>{report.product_name}</strong><span>{report.seller_name} · {report.city || report.region || t('Location unavailable')}</span></div>
                      <span className={`price-report-status status-${report.status.toLowerCase()}`}>{t(report.status.replaceAll('_', ' '))}</span>
                      <small>{t('Official')}: {report.official_price_snapshot == null ? t('Not available') : `${report.official_price_currency} ${Number(report.official_price_snapshot).toFixed(2)}`} · {t('Reported')}: {report.currency} {Number(report.actual_price).toFixed(2)}</small>
                      <small>{t('Submitted')} {new Date(report.created_at).toLocaleDateString()}</small>
                      {report.investigation_outcome && <p>{report.investigation_outcome}</p>}
                    </div>
                  )) : <p className="panel-empty">{t('You have not submitted any price reports.')}</p>}
                </article>
              </div>
            )}
          </section>
        )}

        {isCustomerAuthPage && (
          <CustomerAuthPages
            key={page}
            onLogin={handleLogin}
            onEmailVerificationRequired={handleEmailVerificationRequired}
            onEmailVerificationResend={resendEmailVerification}
            onEmailVerificationVerify={verifyCustomerEmail}
            onVerificationEmailChange={setVerificationEmail}
            onNavigate={navigate}
            onRegister={handleRegister}
            onRequestPasswordReset={requestPasswordReset}
            onResetPassword={resetPassword}
            page={page}
            verificationEmail={verificationEmail}
            verificationResendAfterSeconds={verificationResendAfterSeconds}
          />
        )}

        {page === 'dashboard' && dashboard && (
          <section className="customer-dashboard">
            <div className="customer-welcome">
              <span className="public-eyebrow">{t('CUSTOMER DASHBOARD')}</span>
              <h1>{t('Welcome,')} {dashboard.profile.full_name}</h1>
              <p>{t('Your saved products and account activity in one place.')}</p>
              <button className="public-button" onClick={() => navigate('/verify')} type="button"><QrCode size={17} /> {t('Scan QR code')}</button>
            </div>
            <div className="customer-dashboard-grid">
              <article className="customer-panel">
                <div className="customer-panel-heading"><h2><Heart size={18} /> {t('Saved products')}</h2><button className="public-text-link" onClick={() => navigate('/products')} type="button">{t('Browse')} <ArrowRight size={15} /></button></div>
                {dashboard.saved_products.length ? (
                  <div className="saved-product-list">{dashboard.saved_products.map(({ product }) => <button key={product.id} onClick={() => navigate(`/products/${product.id}`)} type="button"><span><PackageCheck size={18} /></span><span><strong>{product.name}</strong><small>{product.brand || product.category}</small></span><ArrowRight size={15} /></button>)}</div>
                ) : <p className="panel-empty">{t('You have not saved any products yet.')}</p>}
              </article>
              <article className="customer-panel">
                <div className="customer-panel-heading"><h2><QrCode size={18} /> {t('Recent scans')}</h2><button className="public-text-link" onClick={() => navigate('/scan-history')} type="button">{t('View all')} <ArrowRight size={15} /></button></div>
                {dashboard.recent_scans.length ? <ul className="scan-history">{dashboard.recent_scans.map((scan) => <li key={scan.id}><strong>{scan.product}</strong><span>{t(scan.result)} · {new Date(scan.scanned_at).toLocaleDateString()}</span></li>)}</ul> : <p className="panel-empty">{t('No product scans are recorded for your account.')}</p>}
              </article>
              <article className="customer-panel">
                <div className="customer-panel-heading"><h2><CircleUserRound size={18} /> {t('Account details')}</h2><button className="public-text-link" onClick={() => navigate('/profile')} type="button">{t('Manage')} <ArrowRight size={15} /></button></div>
                <div className="customer-account-detail"><span>{dashboard.profile.phone_number}</span><span>{dashboard.profile.email || t('No email added')}</span><span>{dashboard.profile.city}, {dashboard.profile.region}</span></div>
              </article>
              <article className="customer-panel">
                <div className="customer-panel-heading"><h2><FileText size={18} /> {t('Report a concern')}</h2></div>
                <form className="report-form" onSubmit={handleReport}>
                  <label>{t('Product (optional)')}<select onChange={(event) => setReportForm({ ...reportForm, product_id: event.target.value })} value={reportForm.product_id}><option value="">{t('General report')}</option>{dashboard.saved_products.map(({ product }) => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label>
                  <label>{t('Concern type')}<select onChange={(event) => setReportForm({ ...reportForm, report_type: event.target.value })} value={reportForm.report_type}><option value="PRODUCT_QUALITY">{t('Product quality')}</option><option value="COUNTERFEIT_SUSPECTED">{t('Suspected counterfeit')}</option><option value="PRICE_CONCERN">{t('Price concern')}</option><option value="OTHER">{t('Other')}</option></select></label>
                  <label>{t('Details')}<textarea minLength="10" onChange={(event) => setReportForm({ ...reportForm, description: event.target.value })} required value={reportForm.description} /></label>
                  <button className="public-button public-button-small" type="submit">{t('Submit report')} <ArrowRight size={15} /></button>
                </form>
              </article>
              <article className="customer-panel customer-reports-panel">
                <div className="customer-panel-heading"><h2><ShieldCheck size={18} /> {t('Your concern reports')}</h2></div>
                {customerReports.length ? (
                  <div className="customer-report-history">
                    {customerReports.map((report) => (
                      <article className="customer-report-history-item" key={report.id}>
                        <div>
                          <strong>{report.product_name || t('General concern')}</strong>
                          <span className={`price-report-status status-${report.status.toLowerCase()}`}>{t(report.status.replaceAll('_', ' '))}</span>
                        </div>
                        <small>{t(report.report_type.replaceAll('_', ' '))} · {t('Submitted')} {new Date(report.created_at).toLocaleDateString()}</small>
                        <p>{report.description}</p>
                      </article>
                    ))}
                  </div>
                ) : <p className="panel-empty">{t('You have not submitted any concern reports.')}</p>}
              </article>
            </div>
            <div className="customer-notifications"><span><BadgeCheck size={18} /></span><div><strong>{t('Notifications')}</strong><p>{dashboard.notifications.length ? dashboard.notifications.map(t).join(', ') : t('Personal notifications are unavailable because this database has no notification records.')}</p></div></div>
          </section>
        )}

        {page === 'profile' && profile && (
          <section className="public-section profile-page">
            <div className="public-page-heading"><span className="public-eyebrow">{t('ACCOUNT SETTINGS')}</span><h1>{t('Your profile')}</h1><p>{t('Manage your customer account and sign-in security.')}</p></div>
            <div className="profile-cards">
              <article className="customer-panel"><h2><CircleUserRound size={18} /> {t('Verified customer profile')}</h2><dl className="profile-facts"><div><dt>{t('Name')}</dt><dd>{profile.full_name}</dd></div><div><dt>{t('Username')}</dt><dd>{profile.username}</dd></div><div><dt>{t('Phone')}</dt><dd>{profile.phone_number}</dd></div><div><dt>{t('Email')}</dt><dd>{profile.email || t('Not provided')}</dd></div><div><dt>{t('City')}</dt><dd>{profile.city}, {profile.region}</dd></div></dl><p className="profile-capability-note">{t('Email and phone changes require verification flows that are not available in the current account system.')}</p></article>
              <form className="customer-panel report-form" onSubmit={handleProfileUpdate}>
                <h2><CircleUserRound size={18} /> {t('Edit profile')}</h2>
                <label>{t('Full name')}<input autoComplete="name" defaultValue={profile.full_name} maxLength="120" minLength="2" name="full_name" required /></label>
                <label>{t('City')}<select defaultValue={profile.city_id} name="city_id" required>{!locations.some((location) => location.id === profile.city_id) && <option value={profile.city_id}>{profile.city} · {profile.region}</option>}{locations.map((location) => <option key={location.id} value={location.id}>{location.name} · {location.region}</option>)}</select></label>
                <button className="public-button public-button-small" type="submit">{t('Save profile')}</button>
                <button className="public-text-link profile-security-link" onClick={() => navigate('/customer/security')} type="button"><LockKeyhole size={16} /> {t('Password and security settings')} <ArrowRight size={15} /></button>
              </form>
            </div>
          </section>
        )}

        {page === 'security' && session && (
          <section className="public-section profile-page">
            <div className="public-page-heading"><span className="public-eyebrow">{t('ACCOUNT SETTINGS')}</span><h1>{t('Password & security')}</h1><p>{t('Change your password and review active sign-in sessions.')}</p></div>
            <div className="profile-cards">
              <form className="customer-panel report-form" onSubmit={handlePasswordChange}>
                <h2><LockKeyhole size={18} /> {t('Change password')}</h2>
                <label>{t('Current password')}<input autoComplete="current-password" onChange={(event) => setPasswordForm({ ...passwordForm, current_password: event.target.value })} required type="password" value={passwordForm.current_password} /></label>
                <label>{t('New password')}<input autoComplete="new-password" minLength="10" onChange={(event) => setPasswordForm({ ...passwordForm, new_password: event.target.value })} required type="password" value={passwordForm.new_password} /></label>
                <button className="public-button public-button-small" type="submit">{t('Update password')}</button>
              </form>
              <article className="customer-panel active-sessions-panel">
                <div className="customer-panel-heading"><h2><ShieldCheck size={18} /> {t('Active sessions')}</h2></div>
                {sessionsLoading ? <p className="panel-empty">{t('Loading sessions…')}</p> : customerSessions.length ? (
                  <ul className="active-session-list">{customerSessions.map((item) => (
                    <li key={item.id}>
                      <strong>{t(item.is_current ? 'This device' : 'Other device')}</strong>
                      <span>{t('Signed in')} {new Date(item.created_at).toLocaleString()}</span>
                      <small>{t('Session expires')} {new Date(item.expires_at).toLocaleString()}</small>
                    </li>
                  ))}</ul>
                ) : <p className="panel-empty">{t('No active sessions are available.')}</p>}
                <button className="public-button public-button-danger public-button-small" disabled={sessionsLoading || customerSessions.length === 0} onClick={handleRevokeAllSessions} type="button">{t('Sign out all sessions')}</button>
              </article>
              <article className="customer-panel security-limitations">
                <h2>{t('Account recovery')}</h2>
                <p>{t('Password reset links, email/SMS recovery codes, sign-out-one-session, and self-service account deletion are not supported by the existing backend. No recovery request or deletion will be simulated.')}</p>
                <button className="public-text-link" onClick={() => navigate('/contact')} type="button">{t('Contact HUBIYE support')} <ArrowRight size={15} /></button>
              </article>
            </div>
          </section>
        )}

        {page === 'scanHistory' && session && (
          <section className="public-section scan-history-page">
            <div className="public-page-heading">
              <span className="public-eyebrow"><QrCode size={15} /> {t('CUSTOMER ACTIVITY')}</span>
              <h1>{t('Your scan history')}</h1>
              <p>{t('Private to your signed-in account. Each result reflects government records at the time of the scan.')}</p>
            </div>
            {scanHistoryLoading ? (
              <div className="public-loading"><BrandLoadingIcon /> {t('Loading your scans…')}</div>
            ) : scanHistory.items.length ? (
              <div className="scan-history-records">
                {scanHistory.items.map((scan) => (
                  <article className="scan-history-record" key={scan.scan_id}>
                    <span className={`scan-history-status status-${scan.result.toLowerCase()}`}>
                      {scan.result === 'VERIFIED' ? <BadgeCheck size={18} /> : <AlertCircle size={18} />}
                    </span>
                    <div className="scan-history-record-main">
                      <strong>{scan.product?.name || t('QR code not matched to a product')}</strong>
                      <p>{t(scan.message)}</p>
                      <small>
                        {t(scan.result.replaceAll('_', ' '))} · {new Date(scan.verification_date).toLocaleString()}
                        {scan.batch?.batch_code ? ` · ${t('Batch')} ${scan.batch.batch_code}` : ''}
                        {scan.serial_number ? ` · ${t('Serial')} ${scan.serial_number}` : ''}
                      </small>
                    </div>
                    {scan.repeated_scan && <span className="scan-history-repeat">{t('Repeat scan signal')}</span>}
                  </article>
                ))}
                <div className="scan-history-pagination">
                  <span>{scanHistory.total.toLocaleString()} {t('recorded scans · Page')} {scanHistory.page} {t('of')} {Math.max(1, Math.ceil(scanHistory.total / scanHistory.page_size))}</span>
                  <div>
                    <button
                      disabled={scanHistoryPage <= 1 || scanHistoryLoading}
                      onClick={() => setScanHistoryPage((current) => Math.max(1, current - 1))}
                      type="button"
                    ><ChevronLeft size={15} /> {t('Previous')}</button>
                    <button
                      disabled={scanHistoryPage >= Math.ceil(scanHistory.total / scanHistory.page_size) || scanHistoryLoading}
                      onClick={() => setScanHistoryPage((current) => current + 1)}
                      type="button"
                    >{t('Next')} <ChevronRight size={15} /></button>
                  </div>
                </div>
              </div>
            ) : (
              <div className="public-empty">
                <span><QrCode size={24} /></span>
                <strong>{t('No scan history yet')}</strong>
                <p>{t('Scan a package QR code while signed in to see its government-record result here.')}</p>
                <button className="public-button public-button-small" onClick={() => navigate('/verify')} type="button"><QrCode size={16} /> {t('Scan a product')}</button>
              </div>
            )}
          </section>
        )}

        {page === 'scanHistory' && !session && (
          <section className="public-section stage-placeholder">
            <span className="placeholder-icon"><QrCode size={32} /></span>
            <span className="public-eyebrow">{t('CUSTOMER SCAN HISTORY')}</span>
            <h1>{t('Sign in to view your scans')}</h1>
            <p>{t('Your scan history is available only to the customer account that recorded each scan.')}</p>
            <button className="public-button" onClick={() => navigate('/login')} type="button"><LogIn size={17} /> {t('Sign in')}</button>
          </section>
        )}

        {page === 'verify' && (
          <Suspense fallback={<div className="public-loading"><BrandLoadingIcon /> {t('Loading QR scanner…')}</div>}>
            <ProductScanner
              customerRequest={customerRequest}
              initialToken={routePath.startsWith('/verify/') ? `${window.location.origin}${routePath}` : ''}
              key={routePath}
              onSignIn={() => navigate('/login')}
              session={session}
            />
          </Suspense>
        )}

        {page === 'about' && (
          <section className="public-section information-page">
            <span className="public-eyebrow">{t('ABOUT HUBIYE PRO')}</span><h1>{t('Product information with public trust at its core.')}</h1>
            <p>{t('HUBIYE PRO is a government-controlled product verification and quality assurance system. The public catalog shows only active products approved for publication by government administrators.')}</p>
            <div className="information-cards"><article><ShieldCheck size={22} /><h2>{t('Government oversight')}</h2><p>{t('Product publication is managed through authorized government accounts.')}</p></article><article><BadgeCheck size={22} /><h2>{t('Clear product records')}</h2><p>{t('Published records include product details and official prices when available.')}</p></article><article><LockKeyhole size={22} /><h2>{t('Protected information')}</h2><p>{t('Private account data, internal inspection records, and unpublished products are not public.')}</p></article></div>
          </section>
        )}

        {page === 'contact' && (
          <section className="public-section information-page contact-page">
            <span className="public-eyebrow">{t('CONTACT')}</span><h1>{t('Connect with the HUBIYE team')}</h1><p>{t('Use your verified customer account to submit product quality concerns or suspected counterfeit reports to government administrators.')}</p><button className="public-button" onClick={() => navigate(session ? '/dashboard' : '/login')} type="button"><FileText size={17} /> {t('Report a concern')}</button><p className="contact-disclaimer"><Mail size={16} /> {t('Direct contact details will be published by the responsible government office.')}</p></section>
        )}
      </main>

      <nav aria-label={t('Quick navigation')} className="public-bottom-nav">
        <button aria-current={page === 'home' ? 'page' : undefined} className={page === 'home' ? 'is-active' : ''} onClick={() => navigate('/')} type="button"><Home size={18} /><span>{t('Home')}</span></button>
        <button aria-current={['products', 'latest', 'product'].includes(page) ? 'page' : undefined} className={['products', 'latest', 'product'].includes(page) ? 'is-active' : ''} onClick={() => navigate('/products')} type="button"><Search size={18} /><span>{t('Products')}</span></button>
        <button aria-current={page === 'verify' ? 'page' : undefined} className={`public-bottom-scan ${page === 'verify' ? 'is-active' : ''}`} onClick={() => navigate('/verify')} type="button"><span className="public-bottom-scan-icon"><QrCode size={20} /></span><span>{t('Scan QR')}</span></button>
        <button
          aria-current={page === 'notifications' ? 'page' : undefined}
          aria-controls="public-notification-panel"
          aria-expanded={notificationOpen}
          aria-label={`${t('Notifications')}${recallsLoaded && recalls.length ? `, ${recalls.length} ${t('active recall notices')}` : ''}`}
          className={page === 'notifications' || notificationOpen ? 'is-active' : ''}
          onClick={(event) => {
            notificationTriggerRef.current = event.currentTarget
            setNotificationOpen((open) => !open)
          }}
          title={recallsLoaded && recalls.length ? `${recalls.length} active public recall notices` : t('Notifications')}
          type="button"
        >
          <span className="public-bottom-notification-icon">
            <Bell aria-hidden="true" size={18} />
            {recallsLoaded && recalls.length > 0 && <span aria-hidden="true" className="public-bottom-notification-count">{recalls.length > 9 ? '9+' : recalls.length}</span>}
          </span>
          <span>{t('Notifications')}</span>
        </button>
        <button aria-current={['profile', 'dashboard', 'security'].includes(page) ? 'page' : undefined} className={['profile', 'dashboard', 'security'].includes(page) ? 'is-active' : ''} onClick={() => navigate(session ? '/customer/profile' : '/login')} type="button"><CircleUserRound size={18} /><span>{t('Profile')}</span></button>
      </nav>

      <footer className="public-footer">
        <div className="footer-main">
          <a className="public-brand" href="/" onClick={(event) => { event.preventDefault(); navigate('/') }}><BrandLogo className="public-brand-mark" surface={theme === 'dark' ? 'dark' : 'light'} /></a>
          <p>{t('Verify products. Ensure quality------------Test Connction .')}</p>
          <div className="footer-links">{[['Products', '/products'], ['Latest products', '/latest'], ['About us', '/about'], ['Contact', '/contact']].map(([label, path]) => <a href={path} key={path} onClick={(event) => { event.preventDefault(); navigate(path) }}>{t(label)}</a>)}</div>
        </div>
        <div className="footer-bottom"><span>{t('© HUBIYE PRO · Product verification & quality assurance')}</span></div>
      </footer>
    </div>
    </PublicPreferencesProvider>
  )
}

export default PublicApp
