import { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, LoaderCircle, MessageSquareText, RefreshCw, Send, XCircle } from 'lucide-react'
import { useNotifications } from './notification-context.js'

function Stat({ label, value }) {
  return <article className="content-card sms-stat"><span>{label}</span><strong>{value == null ? '—' : Number(value).toLocaleString()}</strong></article>
}

export default function SmsManagement({ apiRequest, session, setSession }) {
  const notifications = useNotifications()
  const [stats, setStats] = useState(null)
  const [provider, setProvider] = useState(null)
  const [logs, setLogs] = useState(null)
  const [phone, setPhone] = useState('')
  const [message, setMessage] = useState('HUBIYE PRO test SMS. Do not reply.')
  const [busy, setBusy] = useState(false)
  const [refreshing, setRefreshing] = useState(true)
  const [loadError, setLoadError] = useState('')

  const load = useCallback(async ({ showRefresh = false } = {}) => {
    if (showRefresh) setRefreshing(true)
    try {
      const results = await Promise.allSettled([
        apiRequest('/admin/sms/stats', {}, session, setSession),
        apiRequest('/admin/sms/provider-status', {}, session, setSession),
        apiRequest('/admin/sms/logs', {}, session, setSession),
      ])
      const failures = []
      const [statsResult, providerResult, logsResult] = results

      if (statsResult.status === 'fulfilled') setStats(statsResult.value.payload)
      else failures.push(`Statistics: ${statsResult.reason.message}`)

      if (providerResult.status === 'fulfilled') setProvider(providerResult.value.payload)
      else failures.push(`Provider status: ${providerResult.reason.message}`)

      if (logsResult.status === 'fulfilled') setLogs(logsResult.value.payload)
      else failures.push(`SMS logs: ${logsResult.reason.message}`)

      setLoadError(failures.join(' '))
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : 'The SMS dashboard could not be loaded.')
    } finally {
      setRefreshing(false)
    }
  }, [apiRequest, session, setSession])

  useEffect(() => { load() }, [load])

  async function sendTest(event) {
    event.preventDefault()
    setBusy(true)
    try {
      const result = await apiRequest('/admin/sms/test', { method: 'POST', body: JSON.stringify({ phone_number: phone, message }) }, session, setSession)
      notifications.success('SMS accepted by provider', `Status is ${result.payload.status}; delivery is still pending provider confirmation.`)
      setPhone('')
      await load({ showRefresh: true })
    } catch (error) {
      notifications.error('SMS was not sent', error.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="sms-page" aria-busy={refreshing}>
    <header className="pm-page-header"><div><div className="pm-breadcrumb"><span>GOVERNMENT PORTAL</span><MessageSquareText size={13} /><span>SMS MANAGEMENT</span></div><h1>SMS management</h1><p>Send and review TextBee messages without exposing provider credentials.</p></div><button className="pm-button pm-button-secondary" onClick={() => load({ showRefresh: true })} type="button"><RefreshCw size={15} /> {refreshing ? 'Refreshing…' : 'Refresh'}</button></header>
    {loadError && <div className="sms-load-error" role="alert"><strong>Some SMS data could not be loaded.</strong><span>{loadError}</span></div>}
    <div className="sms-stat-grid"><Stat label="Total SMS sent" value={stats?.total_sent} /><Stat label="Successful requests" value={stats?.successful_requests} /><Stat label="Failed requests" value={stats?.failed_requests} /><Stat label="Pending messages" value={stats?.pending_messages} /><Stat label="Usage this month" value={stats?.usage_this_month} /></div>
    <div className="sms-grid">
      <article className="content-card sms-panel"><div className="sms-panel-heading"><div><span className="public-eyebrow">PROVIDER STATUS</span><h2>TextBee connection</h2></div>{provider?.connected ? <CheckCircle2 className="sms-good" /> : <XCircle className="sms-bad" />}</div><p>{provider ? provider.error || (provider.connected ? 'Configured Android device is reachable.' : provider.enabled ? 'The configured provider device is not connected.' : 'SMS sending is disabled by server configuration.') : 'Provider status has not loaded yet.'}</p><dl className="sms-details"><div><dt>Provider</dt><dd>{provider?.provider || '—'}</dd></div><div><dt>API configuration</dt><dd>{provider ? (provider.configured ? 'Configured' : 'Missing server credentials') : '—'}</dd></div><div><dt>SMS enabled</dt><dd>{provider ? (provider.enabled ? 'Enabled' : 'Disabled') : '—'}</dd></div><div><dt>Device</dt><dd>{provider?.device?.name || 'Not connected'}</dd></div></dl></article>
      <article className="content-card sms-panel"><div className="sms-panel-heading"><div><span className="public-eyebrow">ADMIN TEST</span><h2>Send test SMS</h2></div><Send size={19} /></div><form onSubmit={sendTest} className="sms-form"><label>Phone number<input value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+252…" required /></label><label>Message<textarea value={message} onChange={(event) => setMessage(event.target.value)} maxLength={1000} required /></label><button className="pm-button pm-button-primary" disabled={busy} type="submit">{busy ? <><LoaderCircle className="spin" size={15} /> Sending…</> : <><Send size={15} /> Send test SMS</>}</button><small>HTTP 200 means TextBee accepted the message. Delivery is shown only after provider status is available.</small></form></article>
    </div>
    <article className="content-card sms-panel"><div className="sms-panel-heading"><div><span className="public-eyebrow">AUDIT TRAIL</span><h2>Recent SMS logs</h2></div></div><div className="sms-table-wrap"><table className="sms-table"><thead><tr><th>Recipient</th><th>Type</th><th>Status</th><th>Provider batch</th><th>Created</th></tr></thead><tbody>{logs === null ? <tr><td colSpan="5">{refreshing ? 'Loading SMS logs…' : 'SMS logs are unavailable.'}</td></tr> : logs.length === 0 ? <tr><td colSpan="5">No SMS requests recorded.</td></tr> : logs.map((log) => <tr key={log.id}><td>{log.recipient}</td><td>{log.message_type}</td><td><span className={`sms-status sms-status-${log.status.toLowerCase()}`}>{log.status}</span></td><td>{log.provider_message_id || '—'}</td><td>{new Date(log.created_at).toLocaleString()}</td></tr>)}</tbody></table></div></article>
  </section>
}
