const DEFAULT_API_ERROR = 'The server returned an error that could not be displayed.'

function messageFromIssue(issue) {
  if (typeof issue === 'string') return issue.trim()
  if (!issue || typeof issue !== 'object' || Array.isArray(issue)) return ''

  const message =
    (typeof issue.msg === 'string' && issue.msg) ||
    (typeof issue.message === 'string' && issue.message) ||
    (typeof issue.detail === 'string' && issue.detail)
  if (!message) return ''

  const location = Array.isArray(issue.loc)
    ? issue.loc
        .filter((part) => !['body', 'query', 'path', 'header'].includes(part))
        .map(String)
        .join('.')
    : ''

  return location ? `${location}: ${message}` : message
}

export function formatApiError(detail, fallback = DEFAULT_API_ERROR) {
  if (typeof detail === 'string' && detail.trim()) return detail.trim()
  if (Array.isArray(detail)) {
    const messages = detail.map(messageFromIssue).filter(Boolean)
    return messages.length ? messages.join('; ') : fallback
  }
  if (detail && typeof detail === 'object') {
    const message = messageFromIssue(detail)
    if (message) return message
    if (Array.isArray(detail.errors)) {
      const messages = detail.errors.map(messageFromIssue).filter(Boolean)
      if (messages.length) return messages.join('; ')
    }
  }
  return fallback
}
