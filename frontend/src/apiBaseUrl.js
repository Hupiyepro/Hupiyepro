
const configuredApiUrl = import.meta.env.VITE_API_BASE_URL?.trim()

function isLoopbackHost(hostname) {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, '')
  return host === 'localhost' || host === '::1' || /^127(?:\.\d{1,3}){3}$/.test(host)
}

function resolveApiBaseUrl() {
  if (!configuredApiUrl) {
    if (!import.meta.env.DEV) return `${window.location.origin}/api/v1`
    return `${window.location.protocol}//${window.location.hostname}:8000/api/v1`
  }

  if (configuredApiUrl.startsWith('/')) {
    const configuredPath = configuredApiUrl.replace(/\/+$/, '')
    const apiPath = configuredPath || '/api/v1'
    return `${window.location.origin}${apiPath}`
  }

  const apiUrl = new URL(configuredApiUrl)
  if (apiUrl.pathname === '/') apiUrl.pathname = '/api/v1'

  if (!import.meta.env.DEV && isLoopbackHost(apiUrl.hostname)) {
    return `${window.location.origin}/api/v1`
  }

  if (
    import.meta.env.DEV &&
    isLoopbackHost(apiUrl.hostname) &&
    !isLoopbackHost(window.location.hostname)
  ) {
    apiUrl.hostname = window.location.hostname
  }

  if (import.meta.env.DEV && window.location.protocol === 'https:') {
    apiUrl.protocol = 'https:'
  }

  return apiUrl.toString().replace(/\/+$/, '')
}

export const API_BASE_URL = resolveApiBaseUrl()
