import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowRight,
  BadgeDollarSign,
  Bell,
  CalendarClock,
  ChartNoAxesCombined,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  ClipboardList,
  ClipboardCheck,
  Factory,
  FileText,
  LayoutDashboard,
  LockKeyhole,
  LogOut,
  MapPin,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Package,
  Printer,
  QrCode,
  Search,
  ShieldCheck,
  Settings,
  Sun,
  Users,
  X,
} from 'lucide-react'
import { API_BASE_URL } from './apiBaseUrl.js'
import { ADMIN_PASSWORD_HELP, getAdminPasswordPolicyMessage } from './adminPasswordPolicy.js'
import BrandLogo from './BrandLogo.jsx'
import ProductManagement from './ProductManagement.jsx'
import ScanReview from './ScanReview.jsx'
import PublicApp from './PublicApp.jsx'
import UserManagement from './UserManagement.jsx'
import LocationManagement from './LocationManagement.jsx'
import AuditLogManagement from './AuditLogManagement.jsx'
import ProductQrPrinting from './ProductQrPrinting.jsx'
import BatchProductWorkflow from './BatchProductWorkflow.jsx'
import { formatApiError } from './apiErrors.js'
import './ProductManagement.css'
import './App.css'
import { useNotifications } from './notification-context.js'

const ScanActivityChart = lazy(() =>
  import('./DashboardCharts.jsx').then((module) => ({ default: module.ScanActivityChart })),
)
const ProductStatusChart = lazy(() =>
  import('./DashboardCharts.jsx').then((module) => ({ default: module.ProductStatusChart })),
)
const PriceMonitoring = lazy(() => import('./PriceMonitoring.jsx'))
const CustomerReports = lazy(() => import('./CustomerReports.jsx'))

const navigation = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, enabled: true },
  { id: 'products', label: 'Products', icon: Package, enabled: true },
  { id: 'addProduct', label: 'Add product', icon: ClipboardList, enabled: true },
  { id: 'categories', label: 'Categories', icon: Factory, enabled: true },
  { id: 'manufacturers', label: 'Manufacturers', icon: Users, enabled: true },
  { id: 'importers', label: 'Importers', icon: Users, enabled: true },
  {id: 'customers', label: 'Registered customers', icon: Users, enabled: true},
  {id: 'staff', label: 'Government users', icon: ShieldCheck, enabled: true},
  {id: 'roles', label: 'Roles & permissions', icon: LockKeyhole, enabled: true},
  { id: 'locations', label: 'Locations', icon: MapPin, enabled: true },
  { id: 'batches', label: 'Product batches', icon: CalendarClock, enabled: true },
  { id: 'batchRegistration', label: 'Batch Registration', icon: ClipboardList, enabled: true },
  { id: 'batchManagement', label: 'Batch Management', icon: Package, enabled: true },
  { id: 'batchApproval', label: 'Batch Approval', icon: CheckCircle2, enabled: true },
  { id: 'batchQrPrinting', label: 'Batch QR Code Printing', icon: Printer, enabled: true },
  { id: 'serials', label: 'Serial numbers', icon: QrCode, enabled: true },
  { id: 'qr', label: 'QR management', icon: ShieldCheck, enabled: true },
  { id: 'qrPrinting', label: 'Product QR printing', icon: Printer, enabled: true },
  { id: 'approval', label: 'Product approval', icon: CheckCircle2, enabled: true },
  { id: 'prices', label: 'Price control', icon: BadgeDollarSign, enabled: true },
  { id: 'priceReports', label: 'Price reports', icon: ClipboardCheck, enabled: true },
  { id: 'analytics', label: 'Scans & registrations', icon: ChartNoAxesCombined, enabled: true },
  { id: 'auditLogs', label: 'Audit Logs', icon: ClipboardList, enabled: true },
  { id: 'alerts', label: 'Alerts', icon: AlertTriangle, enabled: true },
  { id: 'reports', label: 'Customer reports', icon: FileText, enabled: true },
  { id: 'settings', label: 'Settings', icon: Settings, enabled: true },
  { id: 'help', label: 'Help', icon: CircleHelp, enabled: true },
]

const navigationPermissions = {
  dashboard: 'dashboard.view',
  products: 'product_management.view',
  addProduct: 'product_management.create',
  categories: 'product_management.view',
  manufacturers: 'product_management.view',
  importers: 'product_management.view',
  customers: 'customer_management.view',
  staff: 'user_management.view',
  roles: 'role_management.manage',
  locations: 'system_settings.view',
  batches: 'batch_management.view',
  batchRegistration: 'batch_management.create',
  batchManagement: 'batch_management.view',
  batchApproval: 'product_approval.view',
  batchQrPrinting: 'printing.print',
  serials: 'qr_code_management.view',
  qr: 'qr_code_management.view',
  qrPrinting: 'printing.view',
  approval: 'product_approval.view',
  prices: 'product_management.view',
  priceReports: 'reports.view',
  analytics: 'audit_logs.view',
  auditLogs: 'audit_logs.view',
  alerts: 'audit_logs.view',
  reports: 'reports.view',
  settings: 'system_settings.view',
}

function hasNavigationPermission(profile, page) {
  if (page === 'roles' && !profile?.is_super_admin) return false
  if (profile?.is_super_admin) return true
  const permission = navigationPermissions[page]
  return !permission || profile?.permissions?.includes(permission)
}

const navigationPlaceholders = {
  alerts: {
    title: 'Alerts',
    description: 'Open security alert counts appear on the dashboard. Detailed alert review is not available here yet.',
  },
  settings: {
    title: 'Settings',
    description: 'Use the theme control in the top bar to change your saved dashboard appearance preference.',
  },
  help: {
    title: 'Help',
    description: 'Help resources are not available from this government portal yet.',
  },
}

function NavigationPlaceholder({ page }) {
  const { title, description } = navigationPlaceholders[page]
  return (
    <section aria-labelledby="admin-placeholder-title" className="admin-placeholder content-card">
      <span className="public-eyebrow">GOVERNMENT PORTAL</span>
      <h1 id="admin-placeholder-title">{title}</h1>
      <p>{description}</p>
    </section>
  )
}

function handleSidebarKeyDown(event) {
  if (event.target !== event.currentTarget) return

  const nav = event.currentTarget
  const pageDistance = Math.max(42, nav.clientHeight * 0.8)
  let scrollDistance

  switch (event.key) {
    case 'ArrowDown':
      scrollDistance = 42
      break
    case 'ArrowUp':
      scrollDistance = -42
      break
    case 'PageDown':
    case ' ':
      scrollDistance = pageDistance
      break
    case 'PageUp':
      scrollDistance = -pageDistance
      break
    case 'Home':
      scrollDistance = -nav.scrollTop
      break
    case 'End':
      scrollDistance = nav.scrollHeight - nav.clientHeight - nav.scrollTop
      break
    default:
      return
  }

  event.preventDefault()
  nav.scrollTop += scrollDistance
}

async function apiRequest(path, init = {}, currentSession = null, setSession = () => {}) {
  const { responseType, ...fetchInit } = init
  const apiBaseUrl = API_BASE_URL.replace(/\/+$/, '')
  const apiPrefix = apiBaseUrl.replace(/^[a-z][a-z\d+.-]*:\/\/[^/]+/i, '').replace(/\/+$/, '')
  const requestPath = apiPrefix && path.startsWith(`${apiPrefix}/`)
    ? path.slice(apiPrefix.length)
    : path
  const send = (accessToken) =>
    fetch(`${apiBaseUrl}${requestPath}`, {
      ...fetchInit,
      headers: {
        ...(fetchInit.body && !(fetchInit.body instanceof FormData)
          ? { 'Content-Type': 'application/json' }
          : {}),
        ...fetchInit.headers,
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
    })

  let response = await send(currentSession?.accessToken)
  let session = currentSession

  if (response.status === 401 && session?.refreshToken && path !== '/auth/refresh') {
    const refreshResponse = await fetch(`${apiBaseUrl}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: session.refreshToken }),
    })
    const refreshed = await refreshResponse.json()
    if (!refreshResponse.ok) {
      setSession(null)
      throw new Error('Your session expired. Please sign in again.')
    }

    session = {
      accessToken: refreshed.access_token,
      refreshToken: refreshed.refresh_token,
      mustChangePassword: refreshed.must_change_password,
    }
    setSession(session)
    response = await send(session.accessToken)
  }

  const payload =
    response.status === 204
      ? null
      : responseType === 'blob' && response.ok
        ? await response.blob()
        : await response.json()
  if (!response.ok) {
    throw new Error(formatApiError(payload?.detail, 'The request could not be completed.'))
  }
  return { payload, session }
}

function EmptyState({ children }) {
  return (
    <div className="empty-state">
      <span className="empty-state-icon"><Package size={19} strokeWidth={1.7} /></span>
      <p>{children}</p>
    </div>
  )
}

function StatCard({ icon: Icon, label, value, caption, tone }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon ${tone}`}><Icon size={20} strokeWidth={1.8} /></div>
      <div className="stat-copy">
        <p>{label}</p>
        <strong>{value.toLocaleString()}</strong>
        <span>{caption}</span>
      </div>
      <span className="stat-live"><span /> LIVE</span>
    </article>
  )
}

function DashboardProgressMetric({ label, completed, total, detail }) {
  const hasCounts = Number.isFinite(completed) && Number.isFinite(total)
  const available = hasCounts && total > 0
  const percentage = available ? Math.round((completed / total) * 100) : null

  return (
    <div className="workflow-progress-item">
      <div className="workflow-progress-heading">
        <div>
          <strong>{label}</strong>
          <span>{detail}</span>
        </div>
        <b>{available ? `${percentage}%` : '—'}</b>
      </div>
      {available ? (
        <progress
          aria-label={`${label}: ${completed} of ${total}, ${percentage}%`}
          className="workflow-progress-bar"
          max="100"
          value={percentage}
        />
      ) : (
        <div
          aria-label={`${label}: ${hasCounts ? 'no records available' : 'progress data unavailable until dashboard refresh'}`}
          className="workflow-progress-unavailable"
          role="img"
        >
          {hasCounts ? 'No records available' : 'Refresh dashboard to load progress'}
        </div>
      )}
      <small>{available
        ? `${completed.toLocaleString()} of ${total.toLocaleString()}`
        : hasCounts ? 'Progress unavailable until records exist' : 'Progress data is not in the current dashboard response'}</small>
    </div>
  )
}

function GovernmentApp() {
  const notifications = useNotifications()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [passwordChangeForm, setPasswordChangeForm] = useState({
    current_password: '',
    new_password: '',
    confirm_password: '',
  })
  const [profile, setProfile] = useState(null)
  const [dashboard, setDashboard] = useState(null)
  const [session, setSession] = useState(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isChangingPassword, setIsChangingPassword] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [profileMenuOpen, setProfileMenuOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return window.localStorage.getItem('hubiye.admin.sidebar') === 'collapsed'
    } catch {
      return false
    }
  })
  const [theme, setTheme] = useState(() => {
    try {
      const savedTheme = window.localStorage.getItem('hubiye.admin.theme')
      if (savedTheme === 'light' || savedTheme === 'dark') return savedTheme
    } catch {
      // Browser storage may be unavailable; fall back to system preference.
    }
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  })
  const [activePage, setActivePage] = useState('dashboard')
  const [selectedRegistrationBatch, setSelectedRegistrationBatch] = useState('')

  useEffect(() => {
    document.documentElement.dataset.adminTheme = theme
    try {
      window.localStorage.setItem('hubiye.admin.theme', theme)
    } catch {
      // Theme still applies for the current session if storage is unavailable.
    }
    return () => {
      delete document.documentElement.dataset.adminTheme
    }
  }, [theme])

  function toggleTheme() {
    setTheme((current) => (current === 'dark' ? 'light' : 'dark'))
  }

  function toggleSidebar() {
    setSidebarCollapsed((current) => {
      const next = !current
      try {
        window.localStorage.setItem('hubiye.admin.sidebar', next ? 'collapsed' : 'expanded')
      } catch {
        // Sidebar state still applies for the current session if storage is unavailable.
      }
      return next
    })
  }

  const filteredScans = useMemo(() => {
    const scans = dashboard?.recent_scans ?? []
    const query = search.trim().toLowerCase()
    if (!query) return scans
    return scans.filter((scan) =>
      [scan.product, scan.result, scan.city ?? ''].some((value) =>
        value.toLowerCase().includes(query),
      ),
    )
  }, [dashboard, search])

  async function loadAdminWorkspace(activeSession) {
    const adminResponse = await apiRequest('/admin/me', {}, activeSession, setSession)
    activeSession = adminResponse.session
    const currentProfile = adminResponse.payload
    if (currentProfile.must_change_password) {
      setSession({ ...activeSession, mustChangePassword: true })
      return false
    }

    const dashboardAllowed = hasNavigationPermission(currentProfile, 'dashboard')
    let dashboardPayload = null
    if (dashboardAllowed) {
      const dashboardResponse = await apiRequest(
        '/admin/dashboard',
        {},
        activeSession,
        setSession,
      )
      activeSession = dashboardResponse.session
      dashboardPayload = dashboardResponse.payload
    }

    const initialPage = navigation.find(({ id }) =>
      hasNavigationPermission(currentProfile, id),
    )?.id ?? 'dashboard'
    setActivePage(initialPage)
    setSession({ ...activeSession, mustChangePassword: false })
    setProfile(currentProfile)
    setDashboard(dashboardPayload)
    return true
  }

  async function handleLogin(event) {
    event.preventDefault()
    if (isSubmitting) return
    setError('')
    setIsSubmitting(true)

    try {
      const { payload: loginResult } = await apiRequest('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      })
      let activeSession = {
        accessToken: loginResult.access_token,
        refreshToken: loginResult.refresh_token,
        mustChangePassword: loginResult.must_change_password,
      }
      setSession(activeSession)
      setPassword('')
      setError('')
      if (loginResult.must_change_password) return

      await loadAdminWorkspace(activeSession)
      notifications.success('Signed in successfully!', 'Your government administration session is active.')
    } catch (requestError) {
      setSession(null)
      const message = requestError instanceof TypeError
        ? 'Unable to reach the HUBIYE API. Check the API URL and server status.'
        : requestError.message
      setError(message)
      notifications.error('Failed to sign in', message)
    } finally {
      setIsSubmitting(false)
    }
  }

  async function handleFirstLoginPasswordChange(event) {
    event.preventDefault()
    const passwordPolicyError = getAdminPasswordPolicyMessage(passwordChangeForm.new_password)
    if (passwordPolicyError) {
      setError(passwordPolicyError)
      return
    }
    if (passwordChangeForm.new_password !== passwordChangeForm.confirm_password) {
      setError('The passwords do not match.')
      return
    }
    setError('')
    setIsChangingPassword(true)
    try {
      const result = await apiRequest(
        '/auth/change-password',
        {
          method: 'POST',
          body: JSON.stringify(passwordChangeForm),
        },
        session,
        setSession,
      )
      const activeSession = { ...result.session, mustChangePassword: false }
      setPasswordChangeForm({
        current_password: '',
        new_password: '',
        confirm_password: '',
      })
      if (!(await loadAdminWorkspace(activeSession))) {
        throw new Error('Password change is still required. Please try again.')
      }
      notifications.success('Password updated', 'Your temporary password has been replaced.')
    } catch (requestError) {
      setError(requestError instanceof TypeError
        ? 'Unable to reach the HUBIYE API. Check the API URL and server status.'
        : requestError.message)
    } finally {
      setIsChangingPassword(false)
    }
  }

  async function handleLogout() {
    setError('')
    let logoutFailed = false
    try {
      if (session) {
        await apiRequest('/auth/logout', { method: 'POST' }, session, setSession)
      }
    } catch (requestError) {
      logoutFailed = true
      const message = requestError instanceof TypeError
        ? 'Unable to contact the API. This session was cleared from this browser.'
        : requestError.message
      setError(message)
      notifications.error('Unable to end the API session', message)
    } finally {
      setSession(null)
      setProfile(null)
      setDashboard(null)
      setProfileMenuOpen(false)
      if (!logoutFailed) notifications.success('Signed out successfully!', 'Your administration session has ended.')
    }
  }

  async function refreshDashboard(currentSession = session) {
    if (!hasNavigationPermission(profile, 'dashboard')) return
    const response = await apiRequest(
      '/admin/dashboard',
      {},
      currentSession,
      setSession,
    )
    setSession(response.session)
    setDashboard(response.payload)
  }

  if (session?.mustChangePassword) {
    return (
      <main className={`login-page ${theme === 'dark' ? 'admin-login-dark' : ''}`}>
        <div className="login-orb login-orb-one" aria-hidden="true" />
        <div className="login-orb login-orb-two" aria-hidden="true" />
        <header className="login-header">
          <a className="brand" href="/" aria-label="HUBIYE PRO home">
            <BrandLogo className="admin-brand-logo" surface={theme === 'dark' ? 'dark' : 'light'} />
          </a>
          <button className="public-button public-button-outline" onClick={handleLogout} type="button">
            <LogOut size={15} /> Sign out
          </button>
        </header>
        <section className="login-content">
          <div className="login-copy">
            <BrandLogo className="login-feature-logo" surface={theme === 'dark' ? 'dark' : 'light'} />
            <span className="welcome-pill"><ShieldCheck size={16} /> TEMPORARY GOVERNMENT ACCESS</span>
            <h1>Secure your account<br />before continuing.</h1>
            <p>Your temporary password must be replaced before accessing Government Admin features.</p>
          </div>
          <form className="login-card" onSubmit={handleFirstLoginPasswordChange}>
            <span className="login-card-kicker">FIRST SIGN-IN / PASSWORD UPDATE</span>
            <h2>Choose a new password</h2>
            <p className="login-card-description">{ADMIN_PASSWORD_HELP} Passwords are stored securely.</p>
            <label htmlFor="temporary-password">Temporary password</label>
            <input
              autoComplete="current-password"
              id="temporary-password"
              onChange={(event) => setPasswordChangeForm({ ...passwordChangeForm, current_password: event.target.value })}
              required
              type="password"
              value={passwordChangeForm.current_password}
            />
            <label htmlFor="new-admin-password">New password</label>
            <input
              autoComplete="new-password"
              id="new-admin-password"
              minLength="8"
              maxLength="128"
              onChange={(event) => setPasswordChangeForm({ ...passwordChangeForm, new_password: event.target.value })}
              required
              type="password"
              value={passwordChangeForm.new_password}
            />
            <label htmlFor="confirm-admin-password">Confirm new password</label>
            <input
              autoComplete="new-password"
              id="confirm-admin-password"
              minLength="8"
              maxLength="128"
              onChange={(event) => setPasswordChangeForm({ ...passwordChangeForm, confirm_password: event.target.value })}
              required
              type="password"
              value={passwordChangeForm.confirm_password}
            />
            {error && <p className="form-error" role="alert">{error}</p>}
            <button className="login-button" disabled={isChangingPassword} type="submit">
              {isChangingPassword ? 'Updating password…' : 'Update password and continue'}
              <ArrowRight size={17} />
            </button>
          </form>
        </section>
      </main>
    )
  }

  if (!profile) {
    return (
      <main className={`login-page ${theme === 'dark' ? 'admin-login-dark' : ''}`}>
        <div className="login-orb login-orb-one" aria-hidden="true" />
        <div className="login-orb login-orb-two" aria-hidden="true" />
        <header className="login-header">
          <a className="brand" href="/" aria-label="HUBIYE PRO home">
            <BrandLogo className="admin-brand-logo" surface={theme === 'dark' ? 'dark' : 'light'} />
          </a>
          <div className="login-header-actions">
            <button
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              className="login-theme-toggle"
              onClick={toggleTheme}
              type="button"
            >
              {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <span className="portal-badge"><LockKeyhole size={13} /> GOVERNMENT PORTAL</span>
          </div>
        </header>

        <section className="login-content">
          <div className="login-copy">
            <BrandLogo className="login-feature-logo" surface={theme === 'dark' ? 'dark' : 'light'} />
            <span className="welcome-pill"><ShieldCheck size={16} /> OFFICIAL ADMIN ACCESS</span>
            <h1>Protecting trust,<br />one product at a time.</h1>
            <p>
              Government administration for product verification and quality assurance.
              Sign in with your authorized account to continue.
            </p>
            <div className="trust-note">
              <span className="trust-icon"><ShieldCheck size={20} /></span>
              <span><strong>Secure by design</strong><small>Protected, audited government access</small></span>
            </div>
            <div className="login-feature-badges" aria-label="Platform capabilities">
              <span><QrCode size={15} /> Product QR verification</span>
              <span><ShieldCheck size={15} /> Government trusted platform</span>
            </div>
          </div>

          <form className="login-card" onSubmit={handleLogin}>
            <span className="login-card-kicker">HUBIYE PRO / SECURE SIGN IN</span>
            <h2>Welcome back</h2>
            <p className="login-card-description">Use your government administrator credentials.</p>

            <label htmlFor="username">Username</label>
            <input
              autoComplete="username"
              id="username"
              name="username"
              onChange={(event) => setUsername(event.target.value)}
              placeholder="Your government username"
              required
              value={username}
            />

            <div className="field-label-row">
              <label htmlFor="password">Password</label>
              <span>ENCRYPTED</span>
            </div>
            <input
              autoComplete="current-password"
              id="password"
              name="password"
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Your password"
              required
              type="password"
              value={password}
            />

            {error && <p className="form-error" role="alert">{error}</p>}

            <button className="login-button" disabled={isSubmitting} type="submit">
              {isSubmitting ? 'Verifying your account…' : 'Sign in securely'}
              <ArrowRight size={17} />
            </button>
            <p className="login-security"><LockKeyhole size={13} /> Authorized government administrators only</p>
          </form>
        </section>

        <footer className="login-footer">
          <span>HUBIYE PRO <i>·</i> PRODUCT VERIFICATION &amp; QUALITY ASSURANCE</span>
          <span>SECURE GOVERNMENT ACCESS</span>
        </footer>
      </main>
    )
  }

  const dashboardData = dashboard ?? {
    stats: { total_products: 0, scans_last_7_days: 0, open_security_alerts: 0, expired_batches: 0 },
    product_status: { registered: 0, published: 0, pending_review: 0, rejected: 0, suspended: 0, recalled: 0 },
    workflow_progress: {},
    scan_activity: [],
    recent_scans: [],
  }
  const stats = dashboardData.stats
  const visibleNavigation = navigation.filter(({ id }) =>
    hasNavigationPermission(profile, id),
  )
  const statusData = [
    { name: 'Registered', value: dashboardData.product_status.registered },
    { name: 'Published', value: dashboardData.product_status.published },
    { name: 'Pending review', value: dashboardData.product_status.pending_review },
    { name: 'Rejected', value: dashboardData.product_status.rejected },
    { name: 'Suspended', value: dashboardData.product_status.suspended },
    { name: 'Recalled', value: dashboardData.product_status.recalled },
  ].filter((item) => item.value > 0)

  return (
    <div className={`dashboard-layout ${theme === 'dark' ? 'dashboard-dark' : 'dashboard-light'} ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      {mobileMenuOpen && (
        <button
          aria-label="Close navigation"
          className="mobile-backdrop"
          onClick={() => setMobileMenuOpen(false)}
          type="button"
        />
      )}
      <aside className={`sidebar ${mobileMenuOpen ? 'sidebar-open' : ''}`}>
        <div className="sidebar-brand">
          <a className="brand" href="/" aria-label="HUBIYE PRO dashboard">
            <BrandLogo className="admin-brand-logo" surface={theme === 'dark' ? 'dark' : 'light'} />
          </a>
          <span className="sidebar-tagline">VERIFY · TRUST · SECURE</span>
          <button
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="sidebar-collapse-button"
            onClick={toggleSidebar}
            type="button"
          >
            {sidebarCollapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
        </div>

        <span className="sidebar-label">GOVERNMENT PORTAL</span>
        <nav
          aria-label="Government navigation"
          className="sidebar-nav"
          onKeyDown={handleSidebarKeyDown}
          tabIndex={0}
        >
          {visibleNavigation.map(({ id, label, icon: Icon, enabled }) => (
            <button
              aria-current={activePage === id ? 'page' : undefined}
              className={`nav-link ${activePage === id ? 'nav-link-active' : ''}`}
              disabled={!enabled}
              key={id}
              onClick={() => {
                if (enabled) {
                  setActivePage(id)
                  setMobileMenuOpen(false)
                }
              }}
              title={enabled ? label : `${label} will be available in a later approved stage`}
              type="button"
            >
              <Icon size={18} strokeWidth={1.8} />
              <span>{label}</span>
              {!enabled && <span className="nav-soon">LATER</span>}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <span className="online-dot" />
          Protected administrator session
        </div>
      </aside>

      <main className="dashboard-main">
        <header className="topbar">
          <button
            aria-label="Open navigation"
            className="mobile-menu-button"
            onClick={() => setMobileMenuOpen(true)}
            type="button"
          >
            <Menu size={21} />
          </button>
          <label className="dashboard-search">
            <Search size={18} />
            <input
              aria-label={activePage === 'dashboard' ? 'Search recent scans' : 'Search government data'}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={
                activePage === 'dashboard' || activePage === 'analytics'
                  ? 'Search scan activity…'
                  : ['customers', 'staff', 'roles', 'auditLogs'].includes(activePage)
                    ? 'Search users…'
                  : activePage === 'locations'
                    ? 'Search locations…'
                    : 'Search products…'
              }
              value={search}
            />
            <kbd>⌘ K</kbd>
          </label>
          <div className="topbar-actions">
            <button
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              className="icon-button theme-toggle-button"
              onClick={toggleTheme}
              type="button"
            >
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <div className="popover-anchor">
              <button
                aria-expanded={notificationsOpen}
                aria-label={`${stats.open_security_alerts} open security alerts`}
                className="icon-button notification-button"
                onClick={() => {
                  setNotificationsOpen(!notificationsOpen)
                  setProfileMenuOpen(false)
                }}
                type="button"
              >
                <Bell size={18} />
                {stats.open_security_alerts > 0 && <span className="notification-dot" />}
              </button>
              {notificationsOpen && (
                <div className="notification-popover">
                  <header>
                    <div><strong>Notifications</strong><span>Government activity</span></div>
                    {stats.open_security_alerts > 0 && <span className="notification-count">{stats.open_security_alerts}</span>}
                  </header>
                  <div className="notification-list">
                    {hasNavigationPermission(profile, 'alerts') && (
                      <button onClick={() => { setNotificationsOpen(false); setActivePage('alerts') }} type="button">
                        <span className="notification-icon amber"><AlertTriangle size={15} /></span>
                        <span><strong>Security alerts</strong><small>{stats.open_security_alerts === 0 ? 'No open alerts' : `${stats.open_security_alerts.toLocaleString()} require review`}</small></span>
                      </button>
                    )}
                    {hasNavigationPermission(profile, 'priceReports') && (
                      <button onClick={() => { setNotificationsOpen(false); setActivePage('priceReports') }} type="button">
                        <span className="notification-icon green"><ClipboardCheck size={15} /></span>
                        <span><strong>Price reports</strong><small>Open price monitoring reports</small></span>
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
            <span className="topbar-divider" />
            <div className="popover-anchor">
              <button
                aria-expanded={profileMenuOpen}
                className="profile-button"
                onClick={() => {
                  setProfileMenuOpen(!profileMenuOpen)
                  setNotificationsOpen(false)
                }}
                type="button"
              >
                <span className="profile-avatar"><ShieldCheck size={18} /></span>
                <span className="profile-info">
                  <strong>{profile.username}</strong>
                  <small>{profile.is_super_admin ? 'Super Admin' : 'Government Staff'}</small>
                </span>
                <ChevronDown size={15} />
              </button>
              {profileMenuOpen && (
                <div className="profile-popover">
                  <header>
                    <strong>{profile.username}</strong>
                    <span>{profile.roles.join(', ')}</span>
                  </header>
                  <button onClick={toggleTheme} type="button">
                    {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
                    Use {theme === 'dark' ? 'light' : 'dark'} mode
                  </button>
                  <button onClick={handleLogout} type="button"><LogOut size={15} /> Sign out</button>
                </div>
              )}
            </div>
          </div>
        </header>

        <div className="dashboard-content">
          {activePage !== 'dashboard' ? (
            activePage === 'analytics' ? (
              <ScanReview
                apiRequest={apiRequest}
                session={session}
                setSession={setSession}
                topbarSearch={search}
              />
            ) : activePage === 'locations' ? (
              <LocationManagement
                apiRequest={apiRequest}
                session={session}
                setSession={setSession}
                topbarSearch={search}
              />
            ) : activePage === 'auditLogs' ? (
              <AuditLogManagement
                apiRequest={apiRequest}
                onSearchChange={setSearch}
                session={session}
                setSession={setSession}
                topbarSearch={search}
              />
            ) : activePage === 'qrPrinting' ? (
              <ProductQrPrinting
                apiRequest={apiRequest}
                session={session}
                setSession={setSession}
              />
            ) : ['batchRegistration', 'batchManagement', 'batchApproval', 'batchQrPrinting'].includes(activePage) ? (
              <BatchProductWorkflow
                apiRequest={apiRequest}
                initialBatchId={selectedRegistrationBatch}
                onBatchSelection={setSelectedRegistrationBatch}
                onPageChange={setActivePage}
                page={activePage}
                session={session}
                setSession={setSession}
                topbarSearch={search}
              />
            ) : ['customers', 'staff', 'roles'].includes(activePage) ? (
              <UserManagement
                apiRequest={apiRequest}
                key={activePage}
                onSearchChange={setSearch}
                page={activePage}
                profile={profile}
                session={session}
                setSession={setSession}
                topbarSearch={search}
              />
            ) : ['prices', 'priceReports'].includes(activePage) ? (
              <Suspense fallback={<BrandLoading label="Loading price monitoring…" variant={theme === 'dark' ? 'green' : 'light'} />}>
                <PriceMonitoring
                  apiRequest={apiRequest}
                  onPageChange={setActivePage}
                  page={activePage}
                  session={session}
                  setSession={setSession}
                />
              </Suspense>
            ) : activePage === 'reports' ? (
              <Suspense fallback={<BrandLoading label="Loading customer reports…" variant={theme === 'dark' ? 'green' : 'light'} />}>
                <CustomerReports
                  apiRequest={apiRequest}
                  session={session}
                  setSession={setSession}
                />
              </Suspense>
            ) : Object.hasOwn(navigationPlaceholders, activePage) ? (
              <NavigationPlaceholder page={activePage} />
            ) : (
              <ProductManagement
                apiRequest={apiRequest}
                onDashboardRefresh={refreshDashboard}
                onLogout={handleLogout}
                onPageChange={setActivePage}
                page={activePage}
                session={session}
                setSession={setSession}
                topbarSearch={search}
              />
            )
          ) : (
            <>
          <section className="welcome-banner">
            <div className="welcome-decoration welcome-decoration-one" aria-hidden="true" />
            <div className="welcome-decoration welcome-decoration-two" aria-hidden="true" />
            <div className="welcome-banner-copy">
              <span className="welcome-pill"><CheckCircle2 size={15} /> GOVERNMENT CONTROL PORTAL</span>
              <h1>Welcome Back, Admin {profile.username}!</h1>
              <p>Protecting Somali consumers with trusted product records and quality assurance.</p>
            </div>
            <BrandLogo className="welcome-emblem" decorative surface={theme === 'dark' ? 'dark' : 'light'} />
          </section>

          <section aria-label="Live database statistics" className="stats-grid">
            <StatCard
              caption="All registered products"
              icon={Package}
              label="Total products"
              tone="green"
              value={stats.total_products}
            />
            <StatCard
              caption="Past 7 days"
              icon={QrCode}
              label="Verified scans"
              tone="mint"
              value={stats.scans_last_7_days}
            />
            <StatCard
              caption="Require government review"
              icon={AlertTriangle}
              label="Open security alerts"
              tone="amber"
              value={stats.open_security_alerts}
            />
            <StatCard
              caption="Based on batch expiry dates"
              icon={CalendarClock}
              label="Expired batches"
              tone="blue"
              value={stats.expired_batches}
            />
          </section>

          <section aria-labelledby="workflow-progress-title" className="workflow-progress content-card">
            <div className="section-heading">
              <div className="section-title">
                <span className="section-icon"><ClipboardCheck size={17} /></span>
                <div>
                  <h2 id="workflow-progress-title">Workflow progress</h2>
                  <p>Calculated from current product and batch records</p>
                </div>
              </div>
            </div>
            <div className="workflow-progress-grid">
              <DashboardProgressMetric
                completed={dashboardData.workflow_progress?.submitted_products}
                detail="Submitted products ÷ all product records"
                label="Product registration"
                total={dashboardData.workflow_progress?.total_products}
              />
              <DashboardProgressMetric
                completed={dashboardData.workflow_progress?.decided_products}
                detail="Recorded decisions ÷ submitted products"
                label="Approval workflow"
                total={dashboardData.workflow_progress?.total_submitted_products}
              />
              <DashboardProgressMetric
                completed={dashboardData.workflow_progress?.inspected_batches}
                detail="Completed inspections ÷ all batches"
                label="Quality inspection"
                total={dashboardData.workflow_progress?.total_batches}
              />
            </div>
          </section>

          <section className="analytics-grid">
            <article className="content-card scan-analytics">
              <div className="section-heading">
                <div className="section-title">
                  <span className="section-icon"><ChartNoAxesCombined size={17} /></span>
                  <div><h2>Scan analytics</h2><p>Recorded activity · past 7 days</p></div>
                </div>
                <span className="range-badge">LAST 7 DAYS <ChevronDown size={13} /></span>
              </div>
              {dashboardData.scan_activity.length === 0 ? (
                <EmptyState>No scan activity has been recorded in the past 7 days.</EmptyState>
              ) : (
                <Suspense fallback={<BrandLoading label="Loading scan chart…" variant={theme === 'dark' ? 'green' : 'light'} />}>
                  <ScanActivityChart activity={dashboardData.scan_activity} theme={theme} />
                </Suspense>
              )}
            </article>

            <article className="content-card status-card">
              <div className="section-heading">
                <div className="section-title">
                  <span className="section-icon section-icon-blue"><Factory size={17} /></span>
                  <div><h2>Product status</h2><p>Government publication records</p></div>
                </div>
              </div>
              {statusData.length === 0 ? (
                <EmptyState>No products have been registered yet.</EmptyState>
              ) : (
                <Suspense fallback={<BrandLoading label="Loading product chart…" variant={theme === 'dark' ? 'green' : 'light'} />}>
                  <ProductStatusChart
                    statusData={statusData}
                    theme={theme}
                    totalProducts={stats.total_products}
                  />
                </Suspense>
              )}
            </article>
          </section>

          <section className="bottom-grid">
            <article className="content-card recent-scans-card">
              <div className="section-heading">
                <div className="section-title">
                  <span className="section-icon section-icon-mint"><QrCode size={17} /></span>
                  <div><h2>Recent scans</h2><p>Latest recorded product activity</p></div>
                </div>
                <span className="table-count">{dashboardData.recent_scans.length} RECORDS</span>
              </div>
              {filteredScans.length === 0 ? (
                <EmptyState>
                  {dashboardData.recent_scans.length === 0
                    ? 'No product scans have been recorded yet.'
                    : 'No recent scans match your search.'}
                </EmptyState>
              ) : (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr><th>PRODUCT</th><th>RESULT</th><th>TIME</th><th>LOCATION</th></tr>
                    </thead>
                    <tbody>
                      {filteredScans.map((scan) => (
                        <tr key={scan.id}>
                          <td className="scan-product"><span className="product-mini-icon"><Package size={15} /></span>{scan.product}</td>
                          <td><span className={`result-badge result-${scan.result.toLowerCase()}`}>{scan.result}</span></td>
                          <td className="scan-time">{new Date(scan.scanned_at).toLocaleString()}</td>
                          <td className="scan-location">{scan.city ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </article>

            <article className="content-card quick-actions-card">
              <div className="section-heading">
                <div className="section-title">
                  <span className="section-icon section-icon-amber"><ClipboardList size={17} /></span>
                  <div><h2>Quick actions</h2><p>Government price monitoring</p></div>
                </div>
              </div>
              <div className="quick-actions">
                <button disabled title="Available after approval of the product-registration stage" type="button">
                  <span className="quick-action-icon"><Package size={19} /></span>
                  <span><strong>Register product</strong><small>Available in a later stage</small></span>
                  <ArrowRight size={15} />
                </button>
                <button disabled title="Available after approval of QR scanning stage" type="button">
                  <span className="quick-action-icon"><QrCode size={19} /></span>
                  <span><strong>QR management</strong><small>Available in a later stage</small></span>
                  <ArrowRight size={15} />
                </button>
                {hasNavigationPermission(profile, 'prices') && (
                  <button onClick={() => setActivePage('prices')} type="button">
                    <span className="quick-action-icon"><BadgeDollarSign size={19} /></span>
                    <span><strong>Manage official prices</strong><small>Publish and review price history</small></span>
                    <ArrowRight size={15} />
                  </button>
                )}
                {hasNavigationPermission(profile, 'priceReports') && (
                  <button onClick={() => setActivePage('priceReports')} type="button">
                    <span className="quick-action-icon"><FileText size={19} /></span>
                    <span><strong>Overpricing reports</strong><small>Review customer submissions</small></span>
                    <ArrowRight size={15} />
                  </button>
                )}
              </div>
            </article>
          </section>

          <footer className="dashboard-footer">
            <span><ShieldCheck size={19} /> <strong>Secure products. Safer society.</strong></span>
            <span>Live statistics from the HUBIYE database <i /> Admin access is audited</span>
          </footer>
            </>
          )}
        </div>
      </main>
      {error && (
        <div className="session-notice" role="status">
          <ArrowDownRight size={15} /> {error}
          <button aria-label="Dismiss message" onClick={() => setError('')} type="button"><X size={15} /></button>
        </div>
      )}
    </div>
  )
}

function BrandLoading({ label, variant = 'light' }) {
  return (
    <div aria-live="polite" className="chart-loading" role="status">
      <BrandLogo className="brand-loading-icon" decorative surface={variant} />
      <span>{label}</span>
    </div>
  )
}

function App() {
  const isGovernmentRoute =
    window.location.pathname === '/admin' || window.location.pathname.startsWith('/admin/')
  return isGovernmentRoute ? <GovernmentApp /> : <PublicApp />
}

export default App
