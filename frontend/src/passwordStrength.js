const commonPasswords = new Set([
  '12345678',
  '123456789',
  'abc123',
  'admin',
  'admin123',
  'dragon',
  'football',
  'letmein',
  'monkey',
  'password',
  'password1',
  'password123',
  'princess',
  'qwerty',
  'qwerty123',
  'secret',
  'somalia',
  'sunshine',
  'welcome',
  'welcome1',
])

function isCommonPassword(password) {
  if (!password.trim()) return true
  const normalized = password
    .toLowerCase()
    .replaceAll('@', 'a')
    .replaceAll('$', 's')
    .replaceAll('0', 'o')
    .replaceAll('5', 's')
    .replace(/[^a-z0-9]/g, '')

  return commonPasswords.has(normalized)
    || (normalized.length >= 8 && new Set(normalized).size === 1)
    || ['abcdefgh', 'qwertyuiop', '987654321', '87654321'].includes(normalized)
}

export function evaluatePasswordStrength(password) {
  const requirements = [
    { key: 'At least 8 characters', met: password.length >= 8 },
    { key: '12 characters recommended for Strong', met: password.length >= 12, recommended: true },
    { key: 'An uppercase letter', met: /[A-Z]/.test(password) },
    { key: 'A lowercase letter', met: /[a-z]/.test(password) },
    { key: 'A number', met: /\d/.test(password) },
    { key: 'A special character', met: /[^A-Za-z0-9]/.test(password) },
    { key: 'Not common or easily guessed', met: !isCommonPassword(password) },
  ]
  const categoryCount = requirements.slice(2, 6).filter((item) => item.met).length
  const common = !requirements[6].met
  let score = 0
  let label = 'Enter a password'
  let message = ''

  if (password) {
    if (password.length < 8 || common) {
      score = 1
      label = 'Weak'
      message = common
        ? 'This password is common or easily guessed. Choose another.'
        : 'Use at least 8 characters.'
    } else if (categoryCount <= 1) {
      score = 2
      label = 'Medium'
      message = 'Add character variety and length for a stronger password.'
    } else if (password.length < 12 || categoryCount < 4) {
      score = 3
      label = 'Good'
      message = 'Add the missing requirements to reach Strong.'
    } else {
      score = 4
      label = 'Strong'
      message = ''
    }
  }

  return { score, label, message, requirements }
}
