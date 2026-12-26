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
  Users,
  X,
} from 'lucide-react'
import { useNotifications } from './notification-context.js'
import { ADMIN_PASSWORD_HELP, getAdminPasswordPolicyMessage } from './adminPasswordPolicy.js'

function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

export default function UserManagement({
  apiRequest,
  profile,
  session,
  setSession,
  topbarSearch,
  onSearchChange,
}) {
  const notifications = useNotifications()
  const isSuperAdmin = Boolean(profile?.is_super_admin)
  const canViewCustomers = isSuperAdmin || profile?.permissions?.includes('customer_management.view')
  const canViewStaff = isSuperAdmin || profile?.permissions?.includes('user_management.view')
  const [tab, setTab] = useState(() =>
    canViewCustomers ? 'customers' : canViewStaff ? 'staff' : 'roles',
  )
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
  const [staffForm, setStaffForm] = useState({
    full_name: '',
    email: '',
    phone_number: '',
    username: '',
    password: '',
    confirm_password: '',
    role_id: '',
    is_active: true,
  })
  const [staffEdit, setStaffEdit] = useState(null)
  const [permissions, setPermissions] = useState([])
  const [roleForm, setRoleForm] = useState(null)
  const [roleDetail, setRoleDetail] = useState(null)
  const [rolePage, setRolePage] = useState(1)
  const [roleStatusFilter, setRoleStatusFilter] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const [mutatingUser, setMutatingUser] = useState(false)
  const [completedRequestKey, setCompletedRequestKey] = useState('')
  const requestKey = JSON.stringify({
    tab,
    customerPage,
    staffPage,
    search,
    accountStatus,
    roleFilter,
    reloadKey,
    isSuperAdmin,
  })
  const loading = completedRequestKey !== requestKey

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

    const requests = [apiRequest(path, {}, session, setSession)]
    if (tab === 'roles' || (tab === 'staff' && isSuperAdmin)) {
      requests.push(apiRequest('/admin/roles', {}, session, setSession))
    }
    if (tab === 'roles') {
      requests.push(apiRequest('/admin/permissions', {}, session, setSession))
    }

    Promise.all(requests)
      .then((responses) => {
        if (!active) return
        setError('')
        const { payload } = responses[0]
        if (tab === 'customers') setCustomerResult(payload)
        else if (tab === 'staff') setStaffResult(payload)
        else setRoles(payload)
        if (tab === 'roles') {
          setRoles(responses[1].payload)
          setPermissions(responses[2].payload)
        } else if (tab === 'staff' && isSuperAdmin) {
          setRoles(responses[1].payload)
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setCompletedRequestKey(requestKey)
      })
    return () => { active = false }
  }, [accountStatus, apiRequest, customerPage, isSuperAdmin, reloadKey, requestKey, roleFilter, search, session, setSession, staffPage, tab])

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
      openStaffEditor(payload)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function createGovernmentStaff(event) {
    event.preventDefault()
    if (mutatingUser) return
    const passwordPolicyError = getAdminPasswordPolicyMessage(staffForm.password)
    if (passwordPolicyError) {
      setError(passwordPolicyError)
      return
    }
    if (staffForm.password !== staffForm.confirm_password) {
      setError('Passwords do not match.')
      return
    }
    setMutatingUser(true)
    setError('')
    setNotice('')
    try {
      await apiRequest(
        '/admin/users/government-staff',
        {
          method: 'POST',
          body: JSON.stringify(staffForm),
        },
        session,
        setSession,
      )
      setNotice('Government staff account created.')
      notifications.success('Government user created successfully!', 'The staff account is ready for secure sign-in.')
      setStaffCreateOpen(false)
      setStaffForm({
        full_name: '',
        email: '',
        phone_number: '',
        username: '',
        password: '',
        confirm_password: '',
        role_id: '',
        is_active: true,
      })
      setStaffPage(1)
      setReloadKey((value) => value + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to create government user', requestError.message || 'Please check the fields and try again.')
    } finally {
      setMutatingUser(false)
    }
  }

  async function saveGovernmentStaff(event) {
    event.preventDefault()
    if (mutatingUser || !staffEdit) return
    if (staffEdit.password) {
      const passwordPolicyError = getAdminPasswordPolicyMessage(staffEdit.password)
      if (passwordPolicyError) {
        setError(passwordPolicyError)
        return
      }
      if (staffEdit.password !== staffEdit.confirm_password) {
        setError('Passwords do not match.')
        return
      }
    }
    setMutatingUser(true)
    setError('')
    setNotice('')
    const payload = { ...staffEdit }
    delete payload.id
    if (!payload.password) {
      delete payload.password
      delete payload.confirm_password
    }
    try {
      await apiRequest(
        `/admin/users/${staffEdit.id}`,
        { method: 'PATCH', body: JSON.stringify(payload) },
        session,
        setSession,
      )
      setNotice('Staff account updated.')
      notifications.success('Staff account updated successfully!', 'Account details and role changes are saved.')
      setStaffEdit(null)
      setDetail(null)
      setReloadKey((value) => value + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to update staff account', requestError.message || 'Please try again.')
    } finally {
      setMutatingUser(false)
    }
  }

  function openRoleEditor(role = null) {
    setRoleForm(role
      ? {
          id: role.id,
          name: role.name,
          description: role.description,
          permission_keys: role.permissions,
          is_active: role.is_active,
        }
      : { id: null, name: '', description: '', permission_keys: [], is_active: true })
  }

  async function saveRole(event) {
    event.preventDefault()
    if (mutatingUser || !roleForm) return
    setMutatingUser(true)
    setError('')
    setNotice('')
    const editing = Boolean(roleForm.id)
    const payload = {
      name: roleForm.name,
      description: roleForm.description,
      permission_keys: roleForm.permission_keys,
      is_active: roleForm.is_active,
    }
    try {
      await apiRequest(
        editing ? `/admin/roles/${roleForm.id}` : '/admin/roles',
        { method: editing ? 'PATCH' : 'POST', body: JSON.stringify(payload) },
        session,
        setSession,
      )
      setNotice(editing ? 'Role updated.' : 'Role created.')
      notifications.success(editing ? 'Role updated successfully!' : 'Role created successfully.')
      setRoleForm(null)
      setReloadKey((value) => value + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error(editing ? 'Failed to update role' : 'Failed to create role', requestError.message)
    } finally {
      setMutatingUser(false)
    }
  }

  async function deleteRole(role) {
    if (mutatingUser || !window.confirm(`Delete "${role.name}"? This is only allowed when no users are assigned.`)) return
    setMutatingUser(true)
    setError('')
    try {
      await apiRequest(`/admin/roles/${role.id}`, { method: 'DELETE' }, session, setSession)
      setNotice('Role deleted.')
      notifications.success('Role deleted successfully.')
      setRoleDetail(null)
      setReloadKey((value) => value + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to delete role', requestError.message)
    } finally {
      setMutatingUser(false)
    }
  }

  async function toggleRoleStatus(role) {
    setMutatingUser(true)
    setError('')
    try {
      await apiRequest(
        `/admin/roles/${role.id}`,
        {
          method: 'PATCH',
          body: JSON.stringify({
            name: role.name,
            description: role.description,
            permission_keys: role.permissions,
            is_active: !role.is_active,
          }),
        },
        session,
        setSession,
      )
      setNotice(`Role ${role.is_active ? 'deactivated' : 'activated'}.`)
      notifications.success(`Role ${role.is_active ? 'deactivated' : 'activated'} successfully.`)
      setReloadKey((value) => value + 1)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to change role status', requestError.message)
    } finally {
      setMutatingUser(false)
    }
  }

  function openStaffEditor(user) {
    setStaffEdit({
      id: user.id,
      username: user.username,
      full_name: user.full_name ?? '',
      email: user.email ?? '',
      phone_number: user.phone_number ?? '',
      role_id: user.role_id ?? '',
      is_active: user.account_status === 'ACTIVE',
      password: '',
      confirm_password: '',
    })
  }

  const customerCount = customerResult.total
  const staffCount = staffResult.total
  const customerPageCount = Math.max(1, Math.ceil(customerCount / customerResult.page_size))
  const staffPageCount = Math.max(1, Math.ceil(staffCount / staffResult.page_size))
  const filteredRoles = roles.filter((role) =>
    `${role.name} ${role.description}`.toLowerCase().includes(search.trim().toLowerCase())
      && (!roleStatusFilter || String(role.is_active) === roleStatusFilter),
  )
  const rolePageSize = 10
  const rolePageCount = Math.max(1, Math.ceil(filteredRoles.length / rolePageSize))
  const visibleRoles = filteredRoles.slice((rolePage - 1) * rolePageSize, rolePage * rolePageSize)
  const permissionGroups = permissions.reduce((groups, permission) => {
    groups[permission.module_label] ??= []
    groups[permission.module_label].push(permission)
    return groups
  }, {})

  return (
    <section className="user-management-page">
      <header className="um-heading">
        <div>
          <span className="public-eyebrow">ACCOUNT ADMINISTRATION</span>
          <h1>Roles &amp; Permissions</h1>
          <p>Manage customers, government users, roles, and permissions from one workspace.</p>
        </div>
        {tab === 'staff' && isSuperAdmin && (
          <button className="public-button" onClick={() => setStaffCreateOpen(true)} type="button">
            <Plus size={16} /> Add government staff
          </button>
        )}
        {tab === 'roles' && isSuperAdmin && (
          <button className="public-button" onClick={() => openRoleEditor()} type="button">
            <Plus size={16} /> Create new role
          </button>
        )}
      </header>

      <div className="um-tabs" role="tablist" aria-label="Roles and permissions sections">
        {canViewCustomers && (
          <button
            aria-selected={tab === 'customers'}
            className={tab === 'customers' ? 'active' : ''}
            onClick={() => setTab('customers')}
            role="tab"
            type="button"
          >
            <Users size={16} /> Customers
          </button>
        )}
        {canViewStaff && (
          <button
            aria-selected={tab === 'staff'}
            className={tab === 'staff' ? 'active' : ''}
            onClick={() => setTab('staff')}
            role="tab"
            type="button"
          >
            <ShieldCheck size={16} /> Government Users
          </button>
        )}
        {isSuperAdmin && (
          <button
            aria-selected={tab === 'roles'}
            className={tab === 'roles' ? 'active' : ''}
            onClick={() => setTab('roles')}
            role="tab"
            type="button"
          >
            <UserCheck size={16} /> Roles &amp; Permissions
          </button>
        )}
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
          {tab === 'staff' && isSuperAdmin && (
            <label>
              <span>Role</span>
              <select onChange={(event) => setRoleFilter(event.target.value)} value={roleFilter}>
                <option value="">All roles</option>
                {roles.filter((role) => role.scope === 'GOVERNMENT').map((role) => (
                  <option key={role.id} value={role.name}>{role.name}</option>
                ))}
              </select>
            </label>
          )}
          {tab === 'roles' && (
            <div className="um-toolbar um-role-toolbar">
              <label>
                <span>Role status</span>
                <select onChange={(event) => { setRoleStatusFilter(event.target.value); setRolePage(1) }} value={roleStatusFilter}>
                  <option value="">All statuses</option>
                  <option value="true">Active</option>
                  <option value="false">Inactive</option>
                </select>
              </label>
            </div>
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
                <thead><tr><th>STAFF MEMBER</th><th>CONTACT</th><th>USERNAME</th><th>ROLE</th><th>REGISTERED</th><th>STATUS</th><th>ACTION</th></tr></thead>
                <tbody>
                  {staffResult.items.map((user) => (
                    <tr key={user.id}>
                      <td><strong>{user.full_name || user.display_name || 'Staff member'}</strong></td>
                      <td>{user.email || '—'}<br />{user.phone_number || '—'}</td>
                      <td>{user.username}</td>
                      <td>{user.roles.join(', ')}</td>
                      <td>{formatDate(user.registration_date)}</td>
                      <td><span className={`um-status ${user.account_status.toLowerCase()}`}>{user.account_status}</span></td>
                      <td>{user.is_super_admin ? <span className="um-role-scope">Protected</span> : isSuperAdmin ? <button className="um-icon-action" onClick={() => openUserDetail(user.id)} type="button"><Eye size={15} /> Manage</button> : '—'}</td>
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
        <article className="content-card um-table-card">
          <div className="section-heading">
            <div className="section-title">
              <span className="section-icon"><ShieldCheck size={17} /></span>
              <div><h2>Roles Management</h2><p>Configure role access without relying on role names.</p></div>
            </div>
            <span className="table-count">{filteredRoles.length} ROLES</span>
          </div>
          {visibleRoles.length === 0 ? (
            <div className="empty-state"><p>No roles match your search.</p></div>
          ) : (
            <div className="table-scroll">
              <table>
                <thead><tr><th>ROLE</th><th>PERMISSIONS</th><th>CREATED BY</th><th>UPDATED</th><th>STATUS</th><th>ACTIONS</th></tr></thead>
                <tbody>
                  {visibleRoles.map((role) => (
                    <tr key={role.id}>
                      <td><strong>{role.name}</strong><br /><small>{role.description || 'No description'}</small></td>
                      <td>{role.permissions.length} permissions</td>
                      <td>{role.created_by || 'System'}</td>
                      <td>{formatDate(role.updated_at)}</td>
                      <td><span className={`um-status ${role.is_active ? 'active' : 'suspended'}`}>{role.is_active ? 'ACTIVE' : 'INACTIVE'}</span></td>
                      <td className="um-role-actions">
                        <button className="um-icon-action" onClick={() => setRoleDetail(role)} type="button"><Eye size={14} /> View</button>
                        {!role.is_super_admin && role.scope === 'GOVERNMENT' && (
                          <>
                            <button className="um-icon-action" onClick={() => openRoleEditor(role)} type="button">Edit</button>
                            <button className="um-secondary-action" onClick={() => toggleRoleStatus(role)} type="button">{role.is_active ? 'Deactivate' : 'Activate'}</button>
                            <button className="um-danger-action" onClick={() => deleteRole(role)} type="button">Delete</button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="um-pagination">
            <button disabled={rolePage <= 1} onClick={() => setRolePage((value) => Math.max(1, value - 1))} type="button"><ChevronLeft size={15} /> Previous</button>
            <span>Page {rolePage} of {rolePageCount}</span>
            <button disabled={rolePage >= rolePageCount} onClick={() => setRolePage((value) => value + 1)} type="button">Next <ChevronRight size={15} /></button>
          </div>
        </article>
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
              <form className="um-create-form um-staff-edit-form" onSubmit={saveGovernmentStaff}>
                <label><span>Full name</span><input autoComplete="name" onChange={(event) => setStaffEdit({ ...staffEdit, full_name: event.target.value })} required value={staffEdit?.full_name ?? ''} /></label>
                <label><span>Email</span><input autoComplete="email" onChange={(event) => setStaffEdit({ ...staffEdit, email: event.target.value })} required type="email" value={staffEdit?.email ?? ''} /></label>
                <label><span>Phone number</span><input autoComplete="tel" onChange={(event) => setStaffEdit({ ...staffEdit, phone_number: event.target.value })} required value={staffEdit?.phone_number ?? ''} /></label>
                <label><span>Username</span><input autoComplete="username" onChange={(event) => setStaffEdit({ ...staffEdit, username: event.target.value.toLowerCase().replace(/[^a-z0-9._-]/g, '') })} required value={staffEdit?.username ?? ''} /></label>
                <label><span>Assign role</span>
                  <select onChange={(event) => setStaffEdit({ ...staffEdit, role_id: event.target.value })} required value={staffEdit?.role_id ?? ''}>
                    <option value="">Select a role</option>
                    {roles.filter((role) => role.scope === 'GOVERNMENT' && role.is_active && !role.is_super_admin).map((role) => (
                      <option key={role.id} value={role.id}>{role.name}</option>
                    ))}
                  </select>
                </label>
                <label><span>New password (optional)</span><input autoComplete="new-password" minLength="8" maxLength="128" onChange={(event) => setStaffEdit({ ...staffEdit, password: event.target.value })} type="password" value={staffEdit?.password ?? ''} /><small>{ADMIN_PASSWORD_HELP}</small></label>
                {staffEdit?.password && <label><span>Confirm new password</span><input autoComplete="new-password" minLength="8" maxLength="128" onChange={(event) => setStaffEdit({ ...staffEdit, confirm_password: event.target.value })} required type="password" value={staffEdit?.confirm_password ?? ''} /></label>}
                <label><span>Account status</span>
                  <select onChange={(event) => setStaffEdit({ ...staffEdit, is_active: event.target.value === 'true' })} value={String(staffEdit?.is_active ?? true)}>
                    <option value="true">Active</option>
                    <option value="false">Inactive</option>
                  </select>
                </label>
                <div className="um-actions">
                  <button className="um-success-action" disabled={mutatingUser} type="submit"><UserCheck size={15} /> Save staff account</button>
                  <button className="um-secondary-action" onClick={() => { setDetail(null); setStaffEdit(null) }} type="button">Cancel</button>
                </div>
              </form>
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
              <label><span>Full name</span><input autoComplete="name" onChange={(event) => setStaffForm({ ...staffForm, full_name: event.target.value })} required value={staffForm.full_name} /></label>
              <label><span>Email</span><input autoComplete="email" onChange={(event) => setStaffForm({ ...staffForm, email: event.target.value })} required type="email" value={staffForm.email} /></label>
              <label><span>Phone number</span><input autoComplete="tel" onChange={(event) => setStaffForm({ ...staffForm, phone_number: event.target.value })} required value={staffForm.phone_number} /></label>
              <label><span>Username</span><input autoComplete="username" minLength="3" maxLength="64" onChange={(event) => setStaffForm({ ...staffForm, username: event.target.value.toLowerCase().replace(/[^a-z0-9._-]/g, '') })} required value={staffForm.username} /></label>
              <label><span>Assign role</span>
                <select onChange={(event) => setStaffForm({ ...staffForm, role_id: event.target.value })} required value={staffForm.role_id}>
                  <option value="">Select a role</option>
                  {roles.filter((role) => role.scope === 'GOVERNMENT' && role.is_active && !role.is_super_admin).map((role) => (
                    <option key={role.id} value={role.id}>{role.name}</option>
                  ))}
                </select>
              </label>
              <label><span>Password</span><input autoComplete="new-password" minLength="8" maxLength="128" onChange={(event) => setStaffForm({ ...staffForm, password: event.target.value })} required type="password" value={staffForm.password} /><small>{ADMIN_PASSWORD_HELP}</small></label>
              <label><span>Confirm password</span><input autoComplete="new-password" minLength="8" maxLength="128" onChange={(event) => setStaffForm({ ...staffForm, confirm_password: event.target.value })} required type="password" value={staffForm.confirm_password} /></label>
              <label><span>Account status</span>
                <select onChange={(event) => setStaffForm({ ...staffForm, is_active: event.target.value === 'true' })} value={String(staffForm.is_active)}>
                  <option value="true">Active</option>
                  <option value="false">Inactive</option>
                </select>
              </label>
              <div className="um-actions"><button className="um-success-action" disabled={mutatingUser} type="submit"><Plus size={15} /> {mutatingUser ? 'Creating…' : 'Create staff account'}</button></div>
            </form>
          </section>
        </div>
      )}

      {roleDetail && (
        <div className="um-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setRoleDetail(null) }} role="presentation">
          <section className="um-modal" role="dialog" aria-modal="true" aria-label="Role details">
            <header>
              <div><span className="public-eyebrow">ROLE DETAILS</span><h2>{roleDetail.name}</h2></div>
              <button aria-label="Close" onClick={() => setRoleDetail(null)} type="button"><X size={18} /></button>
            </header>
            <p>{roleDetail.description || 'No description provided.'}</p>
            <div className="um-detail-grid">
              <label><span>Status</span><strong>{roleDetail.is_active ? 'Active' : 'Inactive'}</strong></label>
              <label><span>Created by</span><strong>{roleDetail.created_by || 'System'}</strong></label>
              <label><span>Created at</span><strong>{formatDate(roleDetail.created_at)}</strong></label>
              <label><span>Updated at</span><strong>{formatDate(roleDetail.updated_at)}</strong></label>
            </div>
            <div className="um-role-detail-permissions">
              <h3>Assigned permissions ({roleDetail.permissions.length})</h3>
              {roleDetail.permissions.map((key) => (
                <span key={key}><CheckCircle2 size={13} /> {permissions.find((permission) => permission.key === key)?.label ?? key}</span>
              ))}
            </div>
            <div className="um-actions">
              {!roleDetail.is_super_admin && (
                <>
                  <button className="um-success-action" onClick={() => { openRoleEditor(roleDetail); setRoleDetail(null) }} type="button">Edit role</button>
                  <button className="um-secondary-action" onClick={() => toggleRoleStatus(roleDetail)} type="button">{roleDetail.is_active ? 'Deactivate' : 'Activate'}</button>
                  <button className="um-danger-action" onClick={() => deleteRole(roleDetail)} type="button">Delete role</button>
                </>
              )}
            </div>
          </section>
        </div>
      )}

      {roleForm && (
        <div className="um-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setRoleForm(null) }} role="presentation">
          <section className="um-modal um-role-editor" role="dialog" aria-modal="true" aria-label={roleForm.id ? 'Edit role' : 'Create role'}>
            <header>
              <div><span className="public-eyebrow">ROLE CONFIGURATION</span><h2>{roleForm.id ? 'Edit role' : 'Create new role'}</h2></div>
              <button aria-label="Close" onClick={() => setRoleForm(null)} type="button"><X size={18} /></button>
            </header>
            <form className="um-create-form" onSubmit={saveRole}>
              <label><span>Role name</span><input maxLength="120" minLength="2" onChange={(event) => setRoleForm({ ...roleForm, name: event.target.value })} required value={roleForm.name} /></label>
              <label><span>Description</span><textarea maxLength="2000" onChange={(event) => setRoleForm({ ...roleForm, description: event.target.value })} rows="3" value={roleForm.description} /></label>
              <label><span>Status</span>
                <select onChange={(event) => setRoleForm({ ...roleForm, is_active: event.target.value === 'true' })} value={String(roleForm.is_active)}>
                  <option value="true">Active</option>
                  <option value="false">Inactive</option>
                </select>
              </label>
              <div className="um-permission-picker">
                <h3>Assign permissions</h3>
                {Object.entries(permissionGroups).map(([moduleLabel, modulePermissions]) => (
                  <fieldset key={moduleLabel}>
                    <legend>{moduleLabel}</legend>
                    <div className="um-permission-options">
                      {modulePermissions.map((permission) => (
                        <label key={permission.key}>
                          <input
                            checked={roleForm.permission_keys.includes(permission.key)}
                            onChange={(event) => setRoleForm({
                              ...roleForm,
                              permission_keys: event.target.checked
                                ? [...roleForm.permission_keys, permission.key]
                                : roleForm.permission_keys.filter((key) => key !== permission.key),
                            })}
                            type="checkbox"
                          />
                          <span>{permission.action}</span>
                        </label>
                      ))}
                    </div>
                  </fieldset>
                ))}
              </div>
              <div className="um-actions">
                <button className="um-success-action" disabled={mutatingUser} type="submit">{mutatingUser ? 'Saving…' : roleForm.id ? 'Save changes' : 'Create role'}</button>
                <button className="um-secondary-action" onClick={() => setRoleForm(null)} type="button">Cancel</button>
              </div>
            </form>
          </section>
        </div>
      )}
    </section>
  )
}
