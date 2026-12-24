const specialSymbols = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"

const requirements = [
  ['at least 8 characters', (password) => password.length >= 8],
  ['one uppercase English letter (A-Z)', (password) => /[A-Z]/.test(password)],
  ['one lowercase English letter (a-z)', (password) => /[a-z]/.test(password)],
  ['one digit (0-9)', (password) => /[0-9]/.test(password)],
  ['one special symbol', (password) => [...password].some((character) => specialSymbols.includes(character))],
  ['no more than 128 characters', (password) => password.length <= 128],
]

export const ADMIN_PASSWORD_HELP =
  'Use at least 8 characters, including uppercase and lowercase English letters, a digit, and a special symbol.'

export function getAdminPasswordPolicyErrors(password) {
  return requirements
    .filter(([, isMet]) => !isMet(password))
    .map(([message]) => message)
}

export function getAdminPasswordPolicyMessage(password) {
  const errors = getAdminPasswordPolicyErrors(password)
  return errors.length ? `Password must include ${errors.join('; ')}.` : ''
}
