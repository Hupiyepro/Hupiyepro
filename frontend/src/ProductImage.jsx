import { useState } from 'react'
import { productImageSource } from './productImageUrls.js'

export default function ProductImage({
  primaryUrl,
  legacyUrl,
  baseUrl,
  alt,
  className,
  fallback,
  loading,
}) {
  const source = productImageSource(primaryUrl, legacyUrl, baseUrl)
  const [failedSource, setFailedSource] = useState(null)

  if (!source || failedSource === source) return fallback ?? null
  return (
    <img
      alt={alt}
      className={className}
      loading={loading}
      onError={() => setFailedSource(source)}
      src={source}
    />
  )
}
