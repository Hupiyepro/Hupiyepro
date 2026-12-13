import { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  Plus,
  ShieldCheck,
  UserCheck,
  UserX,
  Users,
  X,
} from 'lucide-react'
import { useNotifications } from './notification-context.js'

function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

export default function UserManagement({
  apiRequest,
  page,
  session,
  setSession,
  topbarSearch,
  onSearchChange,
}) {
  const notifications = useNotifications()
  const [tab, setTab] = useState(page === 'roles' ? 'roles' : page === 'staff' ? 'staff' : 'customers')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const search = topbarSearch || ''
  const [accountStatus, setAccountStatus] = useState('')
  const [roleFilter, setRoleFilter] = useState('')
  const [customerPage, setCustomerPage] = useState(1)
  const [staffPage, setStaffPage] = useState(1)
  const [customerResult, setCustomerResult] = useState({ items: [], total: 0, page: 1, page_size: 25 })
  const [staffResult, setStaffResult] = useState({ items: [], total: 0, page: 1, page_size: 25 })
  const [roles, setRoles] = useState([])
  const [detail, setDetail] = useState(null)
  const [staffCreateOpen, setStaffCreateOpen] = useState(false)
  const [staffUsername, setStaffUsername] = useState('')
  const [staffPassword, setStaffPassword] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const [mutatingUser, setMutatingUser] = useState(false)

  useEffect(() => {
    let active = true
    const query = new URLSearchParams()
    query.set('page', String(tab === 'customers' ? customerPage : staffPage))
    query.set('page_size', '25')
    if (search.trim()) query.set('search', search.trim())
    if (accountStatus) query.set('account_status', accountStatus)
    if (tab === 'staff' && roleFilter) query.set('role_name', roleFilter)

    const path = tab === 'customers'
      ? `/admin/users/customers?${query}`
      : tab === 'staff'
        ? `/admin/users?${query}`
        : '/admin/roles'

    apiRequest(path, {}, session, setSession)
      .then(({ payload }) => {
        if (!active) return
        setError('')
        if (tab === 'customers') setCustomerResult(payload)
        else if (tab === 'staff') setStaffResult(payload)
        else setRoles(payload)
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [accountStatus, apiRequest, customerPage, reloadKey, roleFilter, search, session, setSession, staffPage, tab])

  async function openCustomerDetail(userId) {
    setError('')
    try {
      const { payload } = await apiRequest(
        `/admin/users/customers/${userId}`,
        {},
        session,
        setSession,
      )
      setDetail({ kind: 'customer', payload })
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function openUserDetail(userId) {
    setError('')
    try {
      const { payload } = await apiRequest(
        `/admin/users/${userId}`,
        {},
        session,
        setSession,
      )
      setDetail({ kind: 'staff', payload })
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function updateUserStatus(userId, isActive) {
    if (mutatingUser) return
    setMutatingUser(true)
    setError('')
    setNotice('')
    try {
      await apiRequest(
        `/admin/users/${userId}/status`,
        { method: 'PATCH', body: JSON.stringify({ is_active: isActive }) },
        session,
        setSession,
      )
      setNotice(isActive ? 'User account reactivated.' : 'User account suspended.')
      notifications.success(
        isActive ? 'User reactivated successfully!' : 'User suspended successfully!',
        'The account status has been saved.',
      )
      setDetail(null)
      setReloadKey((value) => value + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to update user status', requestError.message || 'Please try again.')
    } finally {
      setMutatingUser(false)
    }
  }

  async function updateUserRole(userId, roleName) {
    if (mutatingUser) return
    setMutatingUser(true)
    setError('')
    setNotice('')
    try {
      await apiRequest(
        `/admin/users/${userId}/roles`,
        { method: 'PATCH', body: JSON.stringify({ role_names: [roleName] }) },
        session,
        setSession,
      )
      setNotice(`User role updated to ${roleName}.`)
      notifications.success('User role updated successfully!', `The role is now ${roleName}.`)
      setDetail(null)
      setReloadKey((value) => value + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to update user role', requestError.message || 'Please try again.')
    } finally {
      setMutatingUser(false)
    }
  }

  async function createGovernmentStaff(event) {
    event.preventDefault()
    if (mutatingUser) return
    setMutatingUser(true)
    setError('')
    setNotice('')
    try {
      await apiRequest(
        '/admin/users/government-staff',
        {
          method: 'POST',
          body: JSON.stringify({
            username: staffUsername.trim().toLowerCase(),
            password: staffPassword,
            role_name: 'ADMIN_GOVERNMENT',
          }),
        },
        session,
        setSession,
      )
      setNotice('Government staff account created.')
      notifications.success('Government user created successfully!', 'The staff account is ready for secure sign-in.')
      setStaffCreateOpen(false)
      setStaffUsername('')
      setStaffPassword('')
      setStaffPage(1)
      setReloadKey((value) => value + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to create government user', requestError.message || 'Please check the fields and try again.')
    } finally {
      setMutatingUser(false)
    }
  }

  const customerCount = customerResult.total
  const staffCount = staffResult.total
  const customerPageCount = Math.max(1, Math.ceil(customerCount / customerResult.page_size))
  const staffPageCount = Math.max(1, Math.ceil(staffCount / staffResult.page_size))

  return (
    <section className="user-management-page">
      <header className="um-heading">
        <div>
          <span className="public-eyebrow">ACCOUNT ADMINISTRATION</span>
          <h1>User Management &amp; Roles</h1>
          <p>Manage registered customers, government accounts, role assignments, and account status.</p>
        </div>
        {tab === 'staff' && (
          <button className="public-button" onClick={() => setStaffCreateOpen(true)} type="button">
            <Plus size={16} /> Add government staff
          </button>
        )}
      </header>

      <div className="um-tabs" role="tablist" aria-label="User management sections">
        <button className={tab === 'customers' ? 'active' : ''} onClick={() => setTab('customers')} role="tab" type="button">
          <Users size={16} /> Registered customers
        </button>
        <button className={tab === 'staff' ? 'active' : ''} onClick={() => setTab('staff')} role="tab" type="button">
          <ShieldCheck size={16} /> Government users
        </button>
        <button className={tab === 'roles' ? 'active' : ''} onClick={() => setTab('roles')} role="tab" type="button">
          <UserCheck size={16} /> Roles &amp; permissions
        </button>
      </div>

      {error && <div className="um-message is-error" role="alert"><AlertCircle size={16} /> {error}</div>}
      {notice && <div className="um-message is-success" role="status"><CheckCircle2 size={16} /> {notice}</div>}

      {tab !== 'roles' && (
        <div className="um-toolbar">
          <label>
            <span>Search</span>
            <input
              onChange={(event) => {
                onSearchChange(event.target.value)
                setCustomerPage(1)
                setStaffPage(1)
              }}
              placeholder={tab === 'customers' ? 'Name, phone, email, or username' : 'Username'}
              value={search}
            />
          </label>
          <label>
            <span>Account status</span>
            <select onChange={(event) => setAccountStatus(event.target.value)} value={accountStatus}>
              <option value="">All statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="SUSPENDED">Suspended</option>
            </select>
          </label>
          {tab === 'staff' && (
            <label>
              <span>Role</span>
              <select onChange={(event) => setRoleFilter(event.target.value)} value={roleFilter}>
                <option value="">All roles</option>
                <option value="ADMIN_GOVERNMENT">Government Administrator</option>
                <option value="CUSTOMER">Customer</option>
              </select>
            </label>
          )}
        </div>
      )}

      {loading ? (
        <div className="content-card um-loading">Loading account data…</div>
      ) : tab === 'customers' ? (
        <article className="content-card um-table-card">
          <div className="section-heading">
            <div className="section-title">
              <span className="section-icon"><Users size={17} /></span>
              <div><h2>Registered customers</h2><p>Successfully registered public customer accounts</p></div>
            </div>
            <span className="table-count">{customerCount} RECORDS</span>
          </div>
          {customerResult.items.length === 0 ? (
            <div className="empty-state"><p>No registered customers match the selected filters.</p></div>
          ) : (
            <div className="table-scroll">
              <table>
                <thead><tr><th>FULL NAME</th><th>PHONE NUMBER</th><th>EMAIL</th><th>REGISTRATION</th><th>STATUS</th><th>ACTION</th></tr></thead>
                <tbody>
                  {customerResult.items.map((customer) => (
                    <tr key={customer.id}>
                      <td><strong>{customer.full_name || 'Unnamed customer'}</strong></td>
                      <td>{customer.phone_number || '—'}</td>
                      <td>{customer.email || '—'}</td>
                      <td>{formatDate(customer.registration_date)}</td>
                      <td><span className={`um-status ${customer.account_status.toLowerCase()}`}>{customer.account_status}</span></td>
                      <td><button className="um-icon-action" onClick={() => openCustomerDetail(customer.id)} type="button"><Eye size={15} /> View</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="um-pagination">
            <button disabled={customerPage <= 1} onClick={() => setCustomerPage((value) => Math.max(1, value - 1))} type="button"><ChevronLeft size={15} /> Previous</button>
            <span>Page {customerResult.page} of {customerPageCount}</span>
            <button disabled={customerPage >= customerPageCount} onClick={() => setCustomerPage((value) => value + 1)} type="button">Next <ChevronRight size={15} /></button>
          </div>
        </article>
      ) : tab === 'staff' ? (
        <article className="content-card um-table-card">
          <div className="section-heading">
            <div className="section-title">
              <span className="section-icon"><ShieldCheck size={17} /></span>
              <div><h2>Government users</h2><p>Existing users and authorized role assignments</p></div>
            </div>
            <span className="table-count">{staffCount} RECORDS</span>
          </div>
          {staffResult.items.length === 0 ? (
            <div className="empty-state"><p>No users match the selected filters.</p></div>
          ) : (
            <div className="table-scroll">
              <table>
                <thead><tr><th>USERNAME</th><th>ROLE</th><th>REGISTERED</th><th>STATUS</th><th>ACTION</th></tr></thead>
                <tbody>
                  {staffResult.items.map((user) => (
                    <tr key={user.id}>
                      <td><strong>{user.username}</strong></td>
                      <td>{user.roles.join(', ')}</td>
                      <td>{formatDate(user.registration_date)}</td>
                      <td><span className={`um-status ${user.account_status.toLowerCase()}`}>{user.account_status}</span></td>
                      <td><button className="um-icon-action" onClick={() => openUserDetail(user.id)} type="button"><Eye size={15} /> Manage</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="um-pagination">
            <button disabled={staffPage <= 1} onClick={() => setStaffPage((value) => Math.max(1, value - 1))} type="button"><ChevronLeft size={15} /> Previous</button>
            <span>Page {staffResult.page} of {staffPageCount}</span>
            <button disabled={staffPage >= staffPageCount} onClick={() => setStaffPage((value) => value + 1)} type="button">Next <ChevronRight size={15} /></button>
          </div>
        </article>
      ) : (
        <div className="um-role-grid">
          {roles.map((role) => (
            <article className="content-card um-role-card" key={role.name}>
              <span className={`um-role-icon ${(role.scope || 'government').toLowerCase()}`}><ShieldCheck size={20} /></span>
              <span className="um-role-scope">{role.scope || 'Government'}</span>
              <h2>{role.display_name}</h2>
              <p>{role.description}</p>
              <div className="um-permission-list">
                {role.permissions.map((permission) => (
                  <span key={permission}><CheckCircle2 size={13} /> {permission}</span>
                ))}
              </div>
            </article>
          ))}
        </div>
      )}

      {detail && (
        <div className="um-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setDetail(null) }} role="presentation">
          <section className="um-modal" role="dialog" aria-modal="true" aria-label="Account details">
            <header>
              <div>
                <span className="public-eyebrow">ACCOUNT DETAILS</span>
                <h2>{detail.kind === 'customer' ? detail.payload.full_name || 'Registered customer' : detail.payload.username}</h2>
              </div>
              <button aria-label="Close" onClick={() => setDetail(null)} type="button"><X size={18} /></button>
            </header>
            {detail.kind === 'customer' ? (
              <div className="um-detail-grid">
                <label><span>Username</span><strong>{detail.payload.username}</strong></label>
                <label><span>Phone number</span><strong>{detail.payload.phone_number || '—'}</strong></label>
                <label><span>Email</span><strong>{detail.payload.email || '—'}</strong></label>
                <label><span>Registration date</span><strong>{formatDate(detail.payload.registration_date)}</strong></label>
                <label><span>Account status</span><strong>{detail.payload.account_status}</strong></label>
                <label><span>City</span><strong>{detail.payload.city ? `${detail.payload.city}${detail.payload.region ? ` · ${detail.payload.region}` : ''}` : 'Not set'}</strong></label>
              </div>
            ) : (
              <>
                <div className="um-detail-grid">
                  <label><span>Username</span><strong>{detail.payload.username}</strong></label>
                  <label><span>Status</span><strong>{detail.payload.account_status}</strong></label>
                  <label><span>Roles</span><strong>{detail.payload.roles.join(', ')}</strong></label>
                  <label><span>Registration</span><strong>{formatDate(detail.payload.registration_date)}</strong></label>
                </div>
                <div className="um-actions">
                  {detail.payload.roles.map((roleName) => (
                    <button
                      className="um-secondary-action"
                      disabled={detail.payload.roles.length === 1 && detail.payload.roles[0] === roleName}
                      key={roleName}
                      onClick={() => updateUserRole(detail.payload.id, roleName)}
                      type="button"
                    >
                      Keep {roleName}
                    </button>
                  ))}
                  {detail.payload.roles.includes('ADMIN_GOVERNMENT') ? (
                    <button className="um-secondary-action" onClick={() => updateUserRole(detail.payload.id, 'CUSTOMER')} type="button">Assign CUSTOMER</button>
                  ) : (
                    <button className="um-secondary-action" onClick={() => updateUserRole(detail.payload.id, 'ADMIN_GOVERNMENT')} type="button">Assign GOVERNMENT</button>
                  )}
                  {detail.payload.account_status === 'ACTIVE' ? (
                    <button className="um-danger-action" onClick={() => updateUserStatus(detail.payload.id, false)} type="button"><UserX size={15} /> Suspend</button>
                  ) : (
                    <button className="um-success-action" onClick={() => updateUserStatus(detail.payload.id, true)} type="button"><UserCheck size={15} /> Reactivate</button>
                  )}
                </div>
              </>
            )}
          </section>
        </div>
      )}

      {staffCreateOpen && (
        <div className="um-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setStaffCreateOpen(false) }} role="presentation">
          <section className="um-modal" role="dialog" aria-modal="true" aria-label="Create government staff">
            <header>
              <div><span className="public-eyebrow">GOVERNMENT STAFF</span><h2>Create account</h2></div>
              <button aria-label="Close" onClick={() => setStaffCreateOpen(false)} type="button"><X size={18} /></button>
            </header>
            <form className="um-create-form" onSubmit={createGovernmentStaff}>
              <label><span>Username</span><input autoComplete="username" minLength="3" maxLength="64" onChange={(event) => setStaffUsername(event.target.value.toLowerCase().replace(/[^a-z0-9._-]/g, ''))} required value={staffUsername} /></label>
              <label><span>Initial password</span><input autoComplete="new-password" minLength="12" onChange={(event) => setStaffPassword(event.target.value)} required type="password" value={staffPassword} /></label>
              <div className="um-actions"><button className="um-success-action" disabled={mutatingUser} type="submit"><Plus size={15} /> {mutatingUser ? 'Creating…' : 'Create staff account'}</button></div>
            </form>
          </section>
        </div>
      )}
    </section>
  )
}
