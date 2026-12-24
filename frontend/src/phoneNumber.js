const E164_PATTERN = /^\+[1-9][0-9]{7,14}$/
const PHONE_INPUT_PATTERN = /^\+?[0-9\s()-]+$/

export function isPhoneNumberInput(value) {
  if (typeof value !== 'string') return false
  const raw = value.trim()
  if (!PHONE_INPUT_PATTERN.test(raw)) return false
  if (raw.startsWith('+') || raw.startsWith('00')) return true
  const compact = raw.replace(/[\s()-]/g, '')
  return /^[0-9]{9}$/.test(compact)
    || /^252[0-9]{9}$/.test(compact)
    || /^0[0-9]{9}$/.test(compact)
}

export function normalizePublicPhoneNumber(value) {
  if (typeof value !== 'string') {
    throw new Error('Enter 9 local digits, 252 followed by 9 digits, or +252 followed by 9 digits.')
  }

  const raw = value.trim()
  if (!raw || !PHONE_INPUT_PATTERN.test(raw)) {
    throw new Error('Enter 9 local digits, 252 followed by 9 digits, or +252 followed by 9 digits.')
  }

  let compact = raw.replace(/[\s()-]/g, '')
  if (compact.startsWith('00')) compact = `+${compact.slice(2)}`

  if (compact.startsWith('+')) {
    const digits = compact.slice(1)
    if (digits.startsWith('252') && digits.length !== 12) {
      throw new Error('A +252 phone number must contain exactly 9 local digits.')
    }
    if (E164_PATTERN.test(compact)) return compact
    throw new Error('Enter a valid international phone number.')
  }

  if (/^[0-9]{9}$/.test(compact)) return `+252${compact}`
  if (/^252[0-9]{9}$/.test(compact)) return `+${compact}`
  if (/^0[0-9]{9}$/.test(compact)) return `+252${compact.slice(1)}`

  throw new Error('Enter 9 local digits, 252 followed by 9 digits, or +252 followed by 9 digits.')
}
