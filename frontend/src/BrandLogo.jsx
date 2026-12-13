const logoPath = '/branding/hubiye-pro-logo-dark-transparent.png'

export default function BrandLogo({
  alt = 'HUBIYE PRO',
  className,
  decorative = false,
  surface: _surface = 'light',
}) {
  return (
    <img
      alt={decorative ? '' : alt}
      aria-hidden={decorative ? 'true' : undefined}
      className={className}
      src={logoPath}
    />
  )
}
