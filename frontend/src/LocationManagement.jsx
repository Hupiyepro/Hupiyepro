import { useEffect, useState } from 'react'
import { AlertCircle, CheckCircle2, MapPin, Pencil, Plus, Save, X } from 'lucide-react'
import { useNotifications } from './notification-context.js'

export default function LocationManagement({ apiRequest, session, setSession, topbarSearch }) {
  const notifications = useNotifications()
  const [regions, setRegions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const [newRegion, setNewRegion] = useState('')
  const [newCity, setNewCity] = useState('')
  const [newCityRegionId, setNewCityRegionId] = useState('')
  const [editingRegion, setEditingRegion] = useState(null)
  const [editingCity, setEditingCity] = useState(null)
  const [mutating, setMutating] = useState(false)

  useEffect(() => {
    let active = true
    apiRequest('/admin/locations', {}, session, setSession)
      .then(({ payload }) => {
        if (active) {
          setRegions(payload.regions)
          setError('')
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [apiRequest, reloadKey, session, setSession])

  async function saveLocation(path, method, values, successMessage) {
    if (mutating) return false
    setMutating(true)
    setError('')
    setNotice('')
    try {
      await apiRequest(
        path,
        { method, body: JSON.stringify(values) },
        session,
        setSession,
      )
      setNotice(successMessage)
      setEditingRegion(null)
      setEditingCity(null)
      setLoading(true)
      setReloadKey((value) => value + 1)
      notifications.success(successMessage, 'Your location changes have been saved.')
      return true
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to save location', requestError.message || 'Please check the fields and try again.')
      return false
    } finally {
      setMutating(false)
    }
  }

  async function addRegion(event) {
    event.preventDefault()
    if (await saveLocation('/admin/locations/regions', 'POST', { name: newRegion.trim() }, 'Region added.')) {
      setNewRegion('')
    }
  }

  async function addCity(event) {
    event.preventDefault()
    if (await saveLocation('/admin/locations/cities', 'POST', {
      name: newCity.trim(),
      region_id: newCityRegionId,
    }, 'City added.')) {
      setNewCity('')
    }
  }

  async function updateRegion(event) {
    event.preventDefault()
    await saveLocation(
      `/admin/locations/regions/${editingRegion.id}`,
      'PUT',
      { name: editingRegion.name.trim() },
      'Region updated.',
    )
  }

  async function updateCity(event) {
    event.preventDefault()
    await saveLocation(
      `/admin/locations/cities/${editingCity.id}`,
      'PUT',
      { name: editingCity.name.trim(), region_id: editingCity.region_id },
      'City updated.',
    )
  }

  const search = (topbarSearch || '').trim().toLowerCase()
  const visibleRegions = regions
    .map((region) => {
      const cities = region.cities.filter((city) => city.name.toLowerCase().includes(search))
      return {
        ...region,
        cities: search && !region.name.toLowerCase().includes(search) ? cities : region.cities,
      }
    })
    .filter((region) =>
      !search
      || region.name.toLowerCase().includes(search)
      || region.cities.length > 0,
    )

  return (
    <section className="location-management-page user-management-page">
      <header className="um-heading">
        <div>
          <span className="public-eyebrow">GOVERNMENT LOCATIONS</span>
          <h1>Countries, regions &amp; cities</h1>
          <p>Manage existing-schema regions and cities used by customer profiles and public catalog filters.</p>
        </div>
        <span className="location-count"><MapPin size={15} /> {regions.length} regions</span>
      </header>

      <p className="location-schema-note">
        The current database has no country table or location active flag. Countries and
        activation/deactivation are unavailable; existing region and city records are not deleted.
      </p>

      {error && <div className="um-message is-error"><AlertCircle size={15} /> {error}</div>}
      {notice && <div className="um-message is-success"><CheckCircle2 size={15} /> {notice}</div>}

      <div className="location-create-grid">
        <form className="um-create-form location-create-card" onSubmit={addRegion}>
          <h2>Add region</h2>
          <label>
            Region name
            <input maxLength="120" onChange={(event) => setNewRegion(event.target.value)} required value={newRegion} />
          </label>
          <button className="um-success-action" disabled={mutating || !newRegion.trim()} type="submit"><Plus size={14} /> {mutating ? 'Saving…' : 'Add region'}</button>
        </form>
        <form className="um-create-form location-create-card" onSubmit={addCity}>
          <h2>Add city</h2>
          <label>
            City name
            <input maxLength="120" onChange={(event) => setNewCity(event.target.value)} required value={newCity} />
          </label>
          <label>
            Region
            <select onChange={(event) => setNewCityRegionId(event.target.value)} required value={newCityRegionId}>
              <option value="">Select region</option>
              {regions.map((region) => <option key={region.id} value={region.id}>{region.name}</option>)}
            </select>
          </label>
          <button className="um-success-action" disabled={mutating || !newCity.trim() || !newCityRegionId} type="submit"><Plus size={14} /> {mutating ? 'Saving…' : 'Add city'}</button>
        </form>
      </div>

      <div className="um-table-card location-list-card">
        {loading ? (
          <div className="um-loading">Loading government locations…</div>
        ) : visibleRegions.length ? (
          <div className="location-region-list">
            {visibleRegions.map((region) => (
              <article className="location-region-item" key={region.id}>
                <header>
                  {editingRegion?.id === region.id ? (
                    <form className="location-edit-form" onSubmit={updateRegion}>
                      <input maxLength="120" onChange={(event) => setEditingRegion({ ...editingRegion, name: event.target.value })} required value={editingRegion.name} />
                      <button aria-label="Save region" className="um-success-action" type="submit"><Save size={14} /></button>
                      <button aria-label="Cancel region edit" className="um-icon-action" onClick={() => setEditingRegion(null)} type="button"><X size={14} /></button>
                    </form>
                  ) : (
                    <>
                      <div><strong>{region.name}</strong><span>{region.cities.length} cities</span></div>
                      <button className="um-icon-action" onClick={() => setEditingRegion({ id: region.id, name: region.name })} type="button"><Pencil size={14} /> Edit region</button>
                    </>
                  )}
                </header>
                <ul>
                  {region.cities.map((city) => (
                    <li key={city.id}>
                      {editingCity?.id === city.id ? (
                        <form className="location-edit-form" onSubmit={updateCity}>
                          <input maxLength="120" onChange={(event) => setEditingCity({ ...editingCity, name: event.target.value })} required value={editingCity.name} />
                          <select onChange={(event) => setEditingCity({ ...editingCity, region_id: event.target.value })} required value={editingCity.region_id}>
                            {regions.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                          </select>
                          <button aria-label="Save city" className="um-success-action" type="submit"><Save size={14} /></button>
                          <button aria-label="Cancel city edit" className="um-icon-action" onClick={() => setEditingCity(null)} type="button"><X size={14} /></button>
                        </form>
                      ) : (
                        <>
                          <span>{city.name}</span>
                          <button className="um-icon-action" onClick={() => setEditingCity({ id: city.id, name: city.name, region_id: region.id })} type="button"><Pencil size={14} /> Edit</button>
                        </>
                      )}
                    </li>
                  ))}
                  {!region.cities.length && <li className="location-empty">No cities recorded in this region.</li>}
                </ul>
              </article>
            ))}
          </div>
        ) : (
          <div className="um-loading">{search ? 'No matching locations.' : 'No government regions are configured.'}</div>
        )}
      </div>
    </section>
  )
}
