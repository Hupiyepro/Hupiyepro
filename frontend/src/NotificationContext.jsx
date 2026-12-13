import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'
import { AlertCircle, CheckCircle2, Info, TriangleAlert, X } from 'lucide-react'
import { NotificationContext, useNotifications } from './notification-context.js'
import './NotificationContext.css'

export function NotificationProvider({ children }) {
  const [notifications, setNotifications] = useState([])
  const timers = useRef(new Map())
  useEffect(() => {
    const activeTimers = timers.current
    return () => {
      activeTimers.forEach((timer) => window.clearTimeout(timer))
      activeTimers.clear()
    }
  }, [])

  const dismiss = useCallback((id) => {
    const timer = timers.current.get(id)
    if (timer) window.clearTimeout(timer)
    timers.current.delete(id)
    setNotifications((current) => current.filter((item) => item.id !== id))
  }, [])

  const notify = useCallback(({
    tone = 'info',
    title,
    message,
    duration,
    dedupeKey,
  }) => {
    const id = dedupeKey || `${tone}:${title}:${message || ''}`
    const notification = {
      id,
      tone,
      title,
      message,
      duration: duration ?? (tone === 'error' ? 7000 : 4500),
    }

    setNotifications((current) => {
      const existing = current.filter((item) => item.id === id)
      const next = existing.length
        ? current.map((item) => (item.id === id ? notification : item))
        : [...current, notification].slice(-4)
      return next
    })

    const existingTimer = timers.current.get(id)
    if (existingTimer) window.clearTimeout(existingTimer)
    timers.current.set(id, window.setTimeout(() => dismiss(id), notification.duration))
  }, [dismiss])

  const value = useMemo(() => ({
    notify,
    dismiss,
    notifications,
    success: (title, message, options = {}) =>
      notify({ tone: 'success', title, message, ...options }),
    error: (title, message, options = {}) =>
      notify({ tone: 'error', title, message, ...options }),
    warning: (title, message, options = {}) =>
      notify({ tone: 'warning', title, message, ...options }),
    info: (title, message, options = {}) =>
      notify({ tone: 'info', title, message, ...options }),
  }), [dismiss, notifications, notify])

  return (
    <NotificationContext.Provider value={value}>
      {children}
    </NotificationContext.Provider>
  )
}

const icons = {
  success: CheckCircle2,
  error: AlertCircle,
  warning: TriangleAlert,
  info: Info,
}

export function NotificationViewport() {
  const { notifications, dismiss } = useNotifications()
  if (notifications.length === 0) return null
  return (
    <div
      aria-label="Notifications"
      aria-live="polite"
      className="hubiye-toast-region"
      role="region"
    >
      {notifications.map((notification) => {
        const Icon = icons[notification.tone] || Info
        return (
          <article
            aria-atomic="true"
            className={`hubiye-toast hubiye-toast-${notification.tone}`}
            key={notification.id}
            role={notification.tone === 'error' ? 'alert' : 'status'}
          >
            <span className="hubiye-toast-icon" aria-hidden="true">
              <Icon size={19} />
            </span>
            <div className="hubiye-toast-copy">
              <strong>{notification.title}</strong>
              {notification.message && <span>{notification.message}</span>}
            </div>
            <button
              aria-label="Dismiss notification"
              className="hubiye-toast-close"
              onClick={() => dismiss(notification.id)}
              type="button"
            >
              <X size={15} />
            </button>
          </article>
        )
      })}
    </div>
  )
}


