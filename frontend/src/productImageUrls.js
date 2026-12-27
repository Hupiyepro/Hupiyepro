const supportedExtensions = new Set(['.jpg', '.jpeg', '.png', '.webp', '.avif'])

export function safeProductImageUrl(value) {
  if (typeof value !== 'string' || !value || /\s|\\/.test(value)) return null
  try {
    const url = new URL(value)
    const extension = url.pathname.slice(url.pathname.lastIndexOf('.')).toLowerCase()
    if (
      url.protocol !== 'https:'
      || !url.hostname
      || url.username !== ''
      || url.password !== ''
      || url.hash
      || !supportedExtensions.has(extension)
    ) return null
    return value
  } catch {
    return null
  }
}

export function productImageSource(primaryUrl, legacyUrl, baseUrl) {
  const externalUrl = safeProductImageUrl(primaryUrl) || safeProductImageUrl(legacyUrl)
  if (externalUrl) return externalUrl
  if (typeof legacyUrl !== 'string' || !legacyUrl.startsWith('/') || !baseUrl) return null
  try {
    return new URL(legacyUrl, baseUrl).toString()
  } catch {
    return null
  }
}
