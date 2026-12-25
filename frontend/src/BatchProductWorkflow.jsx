import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowDownToLine,
  ArrowRight,
  BadgeCheck,
  CalendarDays,
  Check,
  CircleAlert,
  ClipboardList,
  FileSearch,
  Package,
  Plus,
  Printer,
  QrCode,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
  X,
} from 'lucide-react'
import { useNotifications } from './notification-context.js'
import { productQualityLabels, productQualityOptions } from './productQuality.js'
import './BatchProductWorkflow.css'

const endpoint = '/admin/product-registration-batches'
const batchStatuses = [
'DRAFT',
'PENDING_REVIEW',
'APPROVED',
'PARTIALLY_APPROVED',
'REJECTED',
'SUSPENDED',
'RECALLED',
'CLOSED',
]

function localDate() {
  const date = new Date()
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

function newEntry(batch) {
  return {
    key: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    existing_product_id: '',
    name: '',
    brand: '',
    category_id: batch.category_id,
    manufacturer_id: batch.manufacturer_id,
    country_of_origin: '',
    description: '',
    manufacturing_date: '',
    expiry_date: '',
    quality_information: '',
    max_allowed_selling_price: '',
    currency: 'SOS',
    allowed_restrictions: '',
    product_references: '',
    image_file: null,
  }
}

function Field({ label, children, wide = false }) {
  return <label className={`bp-field${wide ? ' bp-field-wide' : ''}`}><span>{label}</span>{children}</label>
}

function Notice({ error, clear }) {
  if (!error) return null
  return <div className="bp-notice" role="alert"><CircleAlert size={16} /><span>{error}</span><button aria-label="Dismiss message" onClick={clear} type="button"><X size={15} /></button></div>
}

function SubmitterPicker({
  apiRequest,
  disabled = false,
  initialName = '',
  onChange,
  session,
  setSession,
  value,
}) {
  const [search, setSearch] = useState('')
  const [users, setUsers] = useState([])
  const [selectedName, setSelectedName] = useState(initialName)
  const [selectedByUser, setSelectedByUser] = useState(false)
  const [loading, setLoading] = useState(false)
  const [searchError, setSearchError] = useState('')

  useEffect(() => {
    let active = true
    const term = search.trim()
    if (term.length < 2) {
      return () => { active = false }
    }
    const timer = window.setTimeout(async () => {
      setLoading(true)
      setSearchError('')
      try {
        const result = await apiRequest(
          `/admin/batch-submitters?page_size=100&search=${encodeURIComponent(term)}`,
          {},
          session,
          setSession,
        )
        if (active) setUsers(result.payload.items)
      } catch (requestError) {
        if (active) {
          setUsers([])
          setSearchError(requestError.message)
        }
      } finally {
        if (active) setLoading(false)
      }
    }, 250)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [apiRequest, search, session, setSession])

  function chooseUser(user) {
    onChange(user.id)
    setSelectedByUser(true)
    setSelectedName(user.display_name || user.username)
    setSearch('')
    setUsers([])
  }

  return (
    <div className="bp-submitter-picker">
      <input
        aria-label="Search registered users for Submitted By"
        disabled={disabled}
        maxLength={180}
        onChange={(event) => {
          setSearch(event.target.value)
          setSelectedByUser(true)
          setSelectedName('')
          setUsers([])
          setSearchError('')
          setLoading(false)
          onChange('')
        }}
        placeholder="Search registered users (optional)"
        value={search || (selectedByUser ? selectedName : initialName)}
      />
      <input name="submitted_by_user_id" type="hidden" value={value || ''} />
      <small>Leave blank to use the signed-in admin. Search by name or username to select another registered user.</small>
      {search.trim().length >= 2 && (
        <div className="bp-submitter-options" role="listbox" aria-label="Registered users">
          {loading && <span>Searching users…</span>}
          {searchError && <span role="alert">{searchError}</span>}
          {!loading && !searchError && users.length === 0 && <span>No registered users match.</span>}
          {!loading && users.map((user) => (
            <button key={user.id} onClick={() => chooseUser(user)} type="button">
              <strong>{user.display_name || user.username}</strong><small>@{user.username}</small>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function ProductEntry({ row, index, entries, candidates, categories, manufacturers, onChange, onRemove }) {
  const imagePreview = useMemo(
    () => row.image_file ? URL.createObjectURL(row.image_file) : '',
    [row.image_file],
  )

  useEffect(() => () => {
    if (imagePreview) URL.revokeObjectURL(imagePreview)
  }, [imagePreview])

  const usedExistingIds = entries
    .filter((entry) => entry.key !== row.key && entry.existing_product_id)
    .map((entry) => entry.existing_product_id)
  const selectedExisting = candidates.find((candidate) => candidate.id === row.existing_product_id)

  function chooseExisting(value) {
    if (!value) {
      onChange(row.key, {
        ...newEntry({
          category_id: row.category_id,
          manufacturer_id: row.manufacturer_id,
        }),
        key: row.key,
      })
      return
    }
    onChange(row.key, {
      ...newEntry({
        category_id: row.category_id,
        manufacturer_id: row.manufacturer_id,
      }),
      key: row.key,
      existing_product_id: value,
    })
  }

  return (
    <article className="bp-product-entry">
      <header className="bp-entry-heading">
        <div className="bp-entry-title">
          <span className="bp-entry-number">{String(index + 1).padStart(2, '0')}</span>
          <div><h3>Product {index + 1}</h3><p>{selectedExisting ? 'Existing product record' : 'New product record'}</p></div>
        </div>
        <button aria-label={`Remove product ${index + 1}`} className="bp-icon-button bp-remove-entry" onClick={() => onRemove(row.key)} type="button"><Trash2 size={16} /></button>
      </header>

      <Field label="Select an existing product (optional)" wide>
        <select onChange={(event) => chooseExisting(event.target.value)} value={row.existing_product_id}>
          <option value="">Create a new product</option>
          {candidates.filter((candidate) => !usedExistingIds.includes(candidate.id)).map((candidate) => (
            <option key={candidate.id} value={candidate.id}>{candidate.name} · {candidate.product_code} · {candidate.serial_number}</option>
          ))}
        </select>
      </Field>

      {selectedExisting ? (
        <div className="bp-existing-product">
          <div><strong>{selectedExisting.name}</strong><span>{selectedExisting.product_code} · {selectedExisting.serial_number}</span></div>
          <span>{selectedExisting.category.name} · {selectedExisting.manufacturer.name}</span>
          <span className={`bp-status bp-status-${selectedExisting.approval_status.toLowerCase()}`}>{selectedExisting.approval_status.replaceAll('_', ' ')}</span>
          {!selectedExisting.qr_active && <small>The existing QR remains inactive until this product is approved.</small>}
        </div>
      ) : (
        <>
          <div className="bp-form-grid">
            <Field label="Product name *"><input maxLength={180} onChange={(event) => onChange(row.key, { name: event.target.value })} required value={row.name} /></Field>
            <Field label="Brand *"><input maxLength={120} onChange={(event) => onChange(row.key, { brand: event.target.value })} required value={row.brand} /></Field>
            <Field label="Category *">
              <select onChange={(event) => onChange(row.key, { category_id: event.target.value })} required value={row.category_id}>
                <option value="">Select category</option>
                {categories.filter((item) => item.is_active || item.id === row.category_id).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </Field>
            <Field label="Manufacturer *">
              <select onChange={(event) => onChange(row.key, { manufacturer_id: event.target.value })} required value={row.manufacturer_id}>
                <option value="">Select manufacturer</option>
                {manufacturers.filter((item) => item.is_active || item.id === row.manufacturer_id).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </Field>
            <Field label="Country of origin *"><input maxLength={120} minLength={2} onChange={(event) => onChange(row.key, { country_of_origin: event.target.value })} required value={row.country_of_origin} /></Field>
            <Field label="Manufacturing date"><input onChange={(event) => onChange(row.key, { manufacturing_date: event.target.value })} type="date" value={row.manufacturing_date} /></Field>
            <Field label="Expiry date"><input min={row.manufacturing_date || undefined} onChange={(event) => onChange(row.key, { expiry_date: event.target.value })} type="date" value={row.expiry_date} /></Field>
            <Field label="Maximum allowed selling price"><input min="0.01" onChange={(event) => onChange(row.key, { max_allowed_selling_price: event.target.value })} step="0.01" type="number" value={row.max_allowed_selling_price} /></Field>
            <Field label="Currency"><input maxLength={3} minLength={3} onChange={(event) => onChange(row.key, { currency: event.target.value.toUpperCase() })} value={row.currency} /></Field>
            <Field label="Quality information"><input maxLength={10000} onChange={(event) => onChange(row.key, { quality_information: event.target.value })} value={row.quality_information} /></Field>
            <Field label="Allowed users / restrictions"><input maxLength={10000} onChange={(event) => onChange(row.key, { allowed_restrictions: event.target.value })} value={row.allowed_restrictions} /></Field>
            <Field label="References"><input maxLength={10000} onChange={(event) => onChange(row.key, { product_references: event.target.value })} value={row.product_references} /></Field>
            <Field label="Product image *" wide>
              <input accept="image/jpeg,image/png,image/webp" onChange={(event) => onChange(row.key, { image_file: event.target.files?.[0] ?? null })} required type="file" />
              <small>Required. JPEG, PNG or WebP; maximum 5 MB.</small>
              {imagePreview && <img alt={`Preview of ${row.name || 'new product'}`} className="bp-image-preview" src={imagePreview} />}
            </Field>
            <Field label="Product description" wide><textarea maxLength={10000} onChange={(event) => onChange(row.key, { description: event.target.value })} rows={3} value={row.description} /></Field>
          </div>
          <div className="bp-generated-note"><QrCode size={15} /><span>Product code, serial number and unique verification QR are generated on save.</span><span className="bp-status bp-status-draft">DRAFT</span></div>
        </>
      )}
    </article>
  )
}

function formatDate(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(`${value}T00:00:00`))
}

function ProductStatus({ status }) {
  return <span className={`bp-status bp-status-${status?.toLowerCase() ?? 'draft'}`}>{status?.replaceAll('_', ' ')}</span>
}

function MasterSampleImage({ apiRequest, path, session, setSession, title }) {
  const [imageUrl, setImageUrl] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    let objectUrl = ''
    async function loadImage() {
      try {
        const result = await apiRequest(path, { responseType: 'blob' }, session, setSession)
        objectUrl = URL.createObjectURL(result.payload)
        if (active) setImageUrl(objectUrl)
      } catch (requestError) {
        if (active) setError(requestError.message)
      }
    }
    loadImage()
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [apiRequest, path, session, setSession])

  return imageUrl
    ? <img alt={title} className="bp-sample-detail-image" src={imageUrl} />
    : error ? <small role="status">{error}</small> : null
}

function BatchMasterRegistration({
  apiRequest,
  session,
  setSession,
  onPageChange,
  initialBatchId,
  categories,
  manufacturers,
  importers,
}) {
  const notifications = useNotifications()
  const [batch, setBatch] = useState({
    batch_number: '',
    name: '',
    submitted_by_user_id: '',
    category_id: '',
    manufacturer_id: '',
    registration_date: localDate(),
    total_quantity: '1',
    notes: '',
  })
  const [sample, setSample] = useState({
    name: '',
    brand: '',
    country_of_origin: '',
    importer_id: '',
    description: '',
    manufacturing_date: '',
    expiry_date: '',
    product_quality: '',
    quality_information: '',
    max_allowed_selling_price: '',
    currency: 'SOS',
    allowed_restrictions: '',
    product_references: '',
  })
  const [imageFile, setImageFile] = useState(null)
  const [savedBatch, setSavedBatch] = useState(null)
  const [savedImageUrl, setSavedImageUrl] = useState('')
  const [maxQuantity, setMaxQuantity] = useState(1000)
  const [sampleSaved, setSampleSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const localImagePreview = useMemo(
    () => imageFile ? URL.createObjectURL(imageFile) : '',
    [imageFile],
  )

  useEffect(() => () => {
    if (localImagePreview) URL.revokeObjectURL(localImagePreview)
  }, [localImagePreview])

  useEffect(() => {
    let active = true
    async function loadGenerationLimit() {
      try {
        const result = await apiRequest(`${endpoint}/generation-limits`, {}, session, setSession)
        if (active) setMaxQuantity(result.payload.max_quantity)
      } catch (requestError) {
        if (active) setError(requestError.message)
      }
    }
    loadGenerationLimit()
    return () => { active = false }
  }, [apiRequest, session, setSession])

  useEffect(() => {
    let active = true
    async function loadDraft() {
      if (!initialBatchId) return
      try {
        const result = await apiRequest(`${endpoint}/${initialBatchId}`, {}, session, setSession)
        const saved = result.payload
        if (!active || !saved.master_sample || saved.generated_products > 0) return
        setSavedBatch(saved)
        setBatch({
          batch_number: saved.batch_number,
          name: saved.name || '',
          submitted_by_user_id: saved.submitted_by_user_id || '',
          category_id: saved.category.id,
          manufacturer_id: saved.manufacturer.id,
          registration_date: saved.registration_date,
          total_quantity: String(saved.total_quantity || ''),
          notes: saved.notes || '',
        })
        setSample({
          name: saved.master_sample.name,
          brand: saved.master_sample.brand,
          country_of_origin: saved.master_sample.country_of_origin,
          importer_id: saved.master_sample.importer_id || '',
          description: saved.master_sample.description || '',
          manufacturing_date: saved.master_sample.manufacturing_date || '',
          expiry_date: saved.master_sample.expiry_date || '',
          product_quality: saved.master_sample.product_quality || '',
          quality_information: saved.master_sample.quality_information || '',
          max_allowed_selling_price: saved.master_sample.max_allowed_selling_price || '',
          currency: saved.master_sample.currency,
          allowed_restrictions: saved.master_sample.allowed_restrictions || '',
          product_references: saved.master_sample.product_references || '',
        })
        setSampleSaved(true)
      } catch (requestError) {
        if (active) setError(requestError.message)
      }
    }
    loadDraft()
    return () => { active = false }
  }, [apiRequest, initialBatchId, session, setSession])

  useEffect(() => {
    let active = true
    let objectUrl = ''
    async function loadSavedImage() {
      const path = savedBatch?.master_sample?.image_url
      if (!path || imageFile) return
      try {
        const result = await apiRequest(path, { responseType: 'blob' }, session, setSession)
        objectUrl = URL.createObjectURL(result.payload)
        if (active) setSavedImageUrl(objectUrl)
      } catch (requestError) {
        if (active) setError(requestError.message)
      }
    }
    loadSavedImage()
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [apiRequest, imageFile, savedBatch?.master_sample?.image_url, session, setSession])

  function updateSample(field, value) {
    setSample((current) => ({ ...current, [field]: value }))
    setSampleSaved(false)
  }

  function updateBatch(field, value) {
    setBatch((current) => ({ ...current, [field]: value }))
    setSampleSaved(false)
  }

  function batchPayload() {
    return {
      batch_number: batch.batch_number.trim(),
      name: batch.name.trim() || null,
      submitted_by_user_id: batch.submitted_by_user_id || null,
      category_id: batch.category_id,
      manufacturer_id: batch.manufacturer_id,
      registration_date: batch.registration_date,
      total_quantity: Number(batch.total_quantity),
      notes: batch.notes.trim() || null,
    }
  }

  function samplePayload() {
    return {
      ...sample,
      name: sample.name.trim(),
      brand: sample.brand.trim(),
      country_of_origin: sample.country_of_origin.trim(),
      importer_id: sample.importer_id || null,
      description: sample.description.trim() || null,
      manufacturing_date: sample.manufacturing_date || null,
      expiry_date: sample.expiry_date || null,
      product_quality: sample.product_quality || null,
      quality_information: sample.quality_information.trim() || null,
      max_allowed_selling_price: sample.max_allowed_selling_price || null,
      currency: sample.currency.trim().toUpperCase() || 'SOS',
      allowed_restrictions: sample.allowed_restrictions.trim() || null,
      product_references: sample.product_references.trim() || null,
    }
  }

  async function saveSample(event) {
    event.preventDefault()
    if (busy) return
    setError('')
    const requestedQuantity = Number(batch.total_quantity)
    if (!Number.isInteger(requestedQuantity) || requestedQuantity < 1 || requestedQuantity > maxQuantity) {
      setError(`Enter a whole-number quantity between 1 and ${maxQuantity.toLocaleString()}.`)
      return
    }
    if (!savedBatch && !(imageFile instanceof File)) {
      setError('Upload a product image for the master sample.')
      return
    }
    if (!sample.importer_id) {
      setError('Select an active importer for the master sample.')
      return
    }
    const body = new FormData()
    body.append('master_sample_json', JSON.stringify(samplePayload()))
    if (imageFile) body.append('sample_image', imageFile)
    if (!savedBatch) body.append('batch_json', JSON.stringify(batchPayload()))
    setBusy(true)
    try {
      if (savedBatch) {
        const batchUpdate = await apiRequest(
          `${endpoint}/${savedBatch.id}`,
          {
            method: 'PATCH',
            body: JSON.stringify({
              total_quantity: requestedQuantity,
              name: batch.name.trim() || null,
              submitted_by_user_id: batch.submitted_by_user_id || savedBatch.submitted_by_user_id,
              category_id: batch.category_id,
              manufacturer_id: batch.manufacturer_id,
              registration_date: batch.registration_date,
              notes: batch.notes.trim() || null,
            }),
          },
          session,
          setSession,
        )
        setSavedBatch(batchUpdate.payload)
      }
      const result = savedBatch
        ? await apiRequest(`${endpoint}/${savedBatch.id}/sample`, { method: 'PATCH', body }, session, setSession)
        : await apiRequest(`${endpoint}/sample`, { method: 'POST', body }, session, setSession)
      setSavedBatch(result.payload)
      setSampleSaved(true)
      setImageFile(null)
      notifications.success(
        savedBatch ? 'Master sample updated' : 'Batch and master sample saved',
        `${result.payload.batch_number} is saved as a draft with ${requestedQuantity} products requested.`,
      )
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Master sample was not saved', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  async function generateProducts() {
    if (!savedBatch || !sampleSaved || busy) return
    const requestedQuantity = Number(batch.total_quantity)
    if (!Number.isInteger(requestedQuantity) || requestedQuantity < 1 || requestedQuantity > maxQuantity) {
      setError(`Enter a whole-number quantity between 1 and ${maxQuantity.toLocaleString()}.`)
      return
    }
    setError('')
    setBusy(true)
    try {
      const result = await apiRequest(
        `${endpoint}/${savedBatch.id}/generate`,
        { method: 'POST', body: JSON.stringify({ quantity: requestedQuantity }) },
        session,
        setSession,
      )
      setSavedBatch(result.payload)
      notifications.success(
        'Batch products generated',
        `${result.payload.generated_products} independent product records, serials and QR credentials were created.`,
      )
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Product generation failed', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const generated = (savedBatch?.generated_products ?? 0) > 0
  const imagePreview = localImagePreview || savedImageUrl
  const title = 'Batch Registration'

  return (
    <section className="bp-shell">
      <header className="bp-page-header">
        <div>
          <div className="pm-breadcrumb"><span>GOVERNMENT PORTAL</span><ArrowRight size={12} /><span>PRODUCTS</span><ArrowRight size={12} /><span>BATCH REGISTRATION</span></div>
          <h1>{title}</h1>
          <p>Save one master product sample, preview it, then generate traceable product records.</p>
        </div>
        <button className="pm-button pm-button-secondary" onClick={() => onPageChange('batchManagement')} type="button">Batch Management</button>
      </header>
      <Notice clear={() => setError('')} error={error} />

      <form className="bp-registration-form" onSubmit={saveSample}>
        <section className="pm-card bp-card">
          <div className="pm-card-heading">
            <span className="pm-card-icon"><ClipboardList size={18} /></span>
            <div><h2>Batch Management</h2><p>Batch ID is assigned by the database; requested quantity is saved with the draft.</p></div>
            {savedBatch && <span className="bp-status bp-status-draft">{savedBatch.status.replaceAll('_', ' ')}</span>}
          </div>
          <div className="bp-form-grid bp-batch-grid">
            <Field label="Batch number *"><input disabled={Boolean(savedBatch)} maxLength={100} onChange={(event) => updateBatch('batch_number', event.target.value)} required value={batch.batch_number} /></Field>
            <Field label="Batch name"><input disabled={generated} maxLength={180} onChange={(event) => updateBatch('name', event.target.value)} value={batch.name} /></Field>
            <Field label="Submitted By"><SubmitterPicker apiRequest={apiRequest} disabled={generated} initialName={savedBatch?.submitted_by_name || ''} onChange={(value) => updateBatch('submitted_by_user_id', value)} session={session} setSession={setSession} value={batch.submitted_by_user_id} /></Field>
            <Field label="Registration date *"><input disabled={generated} onChange={(event) => updateBatch('registration_date', event.target.value)} required type="date" value={batch.registration_date} /></Field>
            <Field label="Total quantity *"><input disabled={generated} max={maxQuantity} min="1" onChange={(event) => updateBatch('total_quantity', event.target.value)} required type="number" value={batch.total_quantity} /><small>Configured maximum: {maxQuantity.toLocaleString()} products.</small></Field>
            <Field label="Description / notes" wide><textarea disabled={generated} maxLength={10000} onChange={(event) => updateBatch('notes', event.target.value)} rows={2} value={batch.notes} /></Field>
          </div>
        </section>

        <section className="pm-card bp-card">
          <div className="pm-card-heading"><span className="pm-card-icon"><Package size={18} /></span><div><h2>Products Sample Generator</h2><p>Choose the product catalog references and values inherited by each generated product.</p></div></div>
          <h3 className="bp-subheading">Product details</h3>
          <div className="bp-form-grid">
            <Field label="Product name *"><input disabled={generated} maxLength={180} onChange={(event) => updateSample('name', event.target.value)} required value={sample.name} /></Field>
            <Field label="Brand *"><input disabled={generated} maxLength={120} onChange={(event) => updateSample('brand', event.target.value)} required value={sample.brand} /></Field>
            <Field label="Product category *"><select disabled={generated} onChange={(event) => updateBatch('category_id', event.target.value)} required value={batch.category_id}><option value="">Select category</option>{categories.filter((item) => item.is_active || item.id === batch.category_id).map((item) => <option key={item.id} value={item.id}>{item.name}{item.is_active ? '' : ' (Inactive)'}</option>)}</select></Field>
            <Field label="Product quality"><select disabled={generated} onChange={(event) => updateSample('product_quality', event.target.value)} value={sample.product_quality}><option value="">Select quality</option>{productQualityOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></Field>
            <Field label="Product image *" wide>
              <input accept="image/jpeg,image/png,image/webp" disabled={generated} onChange={(event) => { setImageFile(event.target.files?.[0] ?? null); setSampleSaved(false) }} required={!savedBatch} type="file" />
              <small>Required. JPEG, PNG or WebP; maximum 5 MB.</small>
            </Field>
          </div>
          <h3 className="bp-subheading">Source & supply</h3>
          <div className="bp-form-grid">
            <Field label="Manufacturer *"><select disabled={generated} onChange={(event) => updateBatch('manufacturer_id', event.target.value)} required value={batch.manufacturer_id}><option value="">Select manufacturer</option>{manufacturers.filter((item) => item.is_active || item.id === batch.manufacturer_id).map((item) => <option key={item.id} value={item.id}>{item.name}{item.is_active ? '' : ' (Inactive)'}</option>)}</select></Field>
            <Field label="Importer *"><select disabled={generated} onChange={(event) => updateSample('importer_id', event.target.value)} required value={sample.importer_id}><option value="">Select importer</option>{importers.filter((item) => item.is_active || item.id === sample.importer_id).map((item) => <option key={item.id} value={item.id}>{item.name}{item.is_active ? '' : ' (Inactive)'}</option>)}</select></Field>
            <Field label="Country of origin *"><input disabled={generated} maxLength={120} minLength={2} onChange={(event) => updateSample('country_of_origin', event.target.value)} required value={sample.country_of_origin} /></Field>
          </div>
          <h3 className="bp-subheading">Extra information</h3>
          <div className="bp-form-grid">
            <Field label="Product description" wide><textarea disabled={generated} maxLength={10000} onChange={(event) => updateSample('description', event.target.value)} rows={3} value={sample.description} /></Field>
            <Field label="Manufacturing date"><input disabled={generated} onChange={(event) => updateSample('manufacturing_date', event.target.value)} type="date" value={sample.manufacturing_date} /></Field>
            <Field label="Expiry date"><input disabled={generated} min={sample.manufacturing_date || undefined} onChange={(event) => updateSample('expiry_date', event.target.value)} type="date" value={sample.expiry_date} /></Field>
            <Field label="Maximum selling price"><input disabled={generated} min="0.01" onChange={(event) => updateSample('max_allowed_selling_price', event.target.value)} step="0.01" type="number" value={sample.max_allowed_selling_price} /></Field>
            <Field label="Currency (3-letter code)"><input disabled={generated} maxLength={3} minLength={3} onChange={(event) => updateSample('currency', event.target.value.toUpperCase())} value={sample.currency} /></Field>
            <Field label="Quality information"><input disabled={generated} maxLength={10000} onChange={(event) => updateSample('quality_information', event.target.value)} value={sample.quality_information} /></Field>
            <Field label="Allowed users / restrictions"><input disabled={generated} maxLength={10000} onChange={(event) => updateSample('allowed_restrictions', event.target.value)} value={sample.allowed_restrictions} /></Field>
            <Field label="References"><input disabled={generated} maxLength={10000} onChange={(event) => updateSample('product_references', event.target.value)} value={sample.product_references} /></Field>
          </div>
        </section>

        <section className="pm-card bp-card">
          <div className="pm-card-heading"><span className="pm-card-icon"><QrCode size={18} /></span><div><h2>Preview & Generate Products</h2><p>Review saved sample values before creating the requested product records.</p></div></div>
          {imagePreview && <img alt={`Master sample preview: ${sample.name || 'product'}`} className="bp-image-preview" src={imagePreview} />}
          <div className="bp-sample-preview">
            <div><small>PRODUCT PREVIEW</small><h3>{sample.name || 'Product name'}</h3><span>{sample.brand || 'Brand'} · {batch.batch_number || 'Batch number'}</span><p>{sample.description || 'Product description preview'}</p></div>
            <dl><div><dt>Manufacturer</dt><dd>{manufacturers.find((item) => item.id === batch.manufacturer_id)?.name || 'Not selected'}</dd></div><div><dt>Category</dt><dd>{categories.find((item) => item.id === batch.category_id)?.name || 'Not selected'}</dd></div><div><dt>Importer</dt><dd>{importers.find((item) => item.id === sample.importer_id)?.name || 'Not selected'}</dd></div><div><dt>Country</dt><dd>{sample.country_of_origin || 'Not set'}</dd></div><div><dt>Product quality</dt><dd>{productQualityLabels[sample.product_quality] || 'Not specified'}</dd></div><div><dt>Maximum price</dt><dd>{sample.max_allowed_selling_price ? `${sample.currency} ${sample.max_allowed_selling_price}` : 'Not set'}</dd></div><div><dt>Manufactured</dt><dd>{formatDate(sample.manufacturing_date)}</dd></div><div><dt>Expires</dt><dd>{formatDate(sample.expiry_date)}</dd></div><div><dt>Quality information</dt><dd>{sample.quality_information || 'Not set'}</dd></div><div><dt>Restrictions</dt><dd>{sample.allowed_restrictions || 'None specified'}</dd></div><div><dt>References</dt><dd>{sample.product_references || 'None specified'}</dd></div></dl>
          </div>
          {!generated && (
            <div className="bp-submit-row">
              <span><ShieldCheck size={16} /> {savedBatch ? `${savedBatch.total_quantity} products requested. Sample and batch details remain editable until generation.` : 'Save the sample and batch details before generation.'}</span>
              <button className="pm-button pm-button-secondary" disabled={busy || categories.length === 0 || manufacturers.length === 0 || importers.length === 0} type="submit"><Check size={16} /> {busy ? 'Saving sample…' : savedBatch ? sampleSaved ? 'Sample saved' : 'Save sample and batch changes' : 'Save batch and sample'}</button>
            </div>
          )}
          {savedBatch && !generated && (
            <div className="bp-generation-control">
              <div className="bp-generation-estimate"><strong>{Number(batch.total_quantity) || 0}</strong><span>independent product records will inherit the saved master sample.</span></div>
              <button className="pm-button pm-button-primary" disabled={busy || !sampleSaved} onClick={generateProducts} type="button"><Package size={16} /> {busy ? 'Generating products…' : `Generate ${Number(batch.total_quantity) || 0} products`}</button>
            </div>
          )}
          {savedBatch && !sampleSaved && !generated && <p className="bp-existing-hint">Save sample and batch changes before generating products.</p>}
        </section>
      </form>

      {generated && (
        <section className="bp-success-card" role="status">
          <span className="bp-success-icon"><Check size={19} /></span>
          <div><strong>Batch products generated</strong><span>{savedBatch.batch_number} · {savedBatch.generated_products} generated · {savedBatch.draft_products} draft, not yet submitted for review</span></div>
          <button className="pm-button pm-button-secondary" onClick={() => onPageChange('batchManagement')} type="button">View Batch Management</button>
        </section>
      )}
    </section>
  )
}

export default function BatchProductWorkflow({
  page,
  apiRequest,
  session,
  setSession,
  onPageChange,
  topbarSearch = '',
  initialBatchId = '',
  onBatchSelection,
}) {
  const notifications = useNotifications()
  const [categories, setCategories] = useState([])
  const [manufacturers, setManufacturers] = useState([])
  const [importers, setImporters] = useState([])
  const [candidates, setCandidates] = useState([])
  const [batches, setBatches] = useState([])
  const [batchDetail, setBatchDetail] = useState(null)
  const [batchForm, setBatchForm] = useState({
    batch_number: '',
    name: '',
    importer_name: '',
    submitted_by_user_id: '',
    category_id: '',
    manufacturer_id: '',
    registration_date: localDate(),
    notes: '',
  })
  const [entries, setEntries] = useState([])
  const [filters, setFilters] = useState(() => ({
    search: topbarSearch,
    category_id: '',
    manufacturer_id: '',
    importer_name: '',
    submitted_by: '',
    registration_date_from: '',
    registration_date_to: '',
    status: '',
  }))
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [reload, setReload] = useState(0)
  const [error, setError] = useState('')
  const [createdBatch, setCreatedBatch] = useState(null)
  const [approvalMode, setApprovalMode] = useState(false)
  const [batchEditMode, setBatchEditMode] = useState(false)
  const [batchApprovalConfirmation, setBatchApprovalConfirmation] = useState(null)
  const [approvalDialogError, setApprovalDialogError] = useState('')
  const [batchRejectionReason, setBatchRejectionReason] = useState('')
  const [historyBatch, setHistoryBatch] = useState(null)
  const [approvalHistory, setApprovalHistory] = useState([])
  const [historyError, setHistoryError] = useState('')
  const [editSubmitterId, setEditSubmitterId] = useState('')
  const [selectedApprovalIds, setSelectedApprovalIds] = useState([])
  const [rejectionReason, setRejectionReason] = useState('')
  const [existingSearch, setExistingSearch] = useState('')
  const [selectedBatchId, setSelectedBatchId] = useState(initialBatchId)
  const [selectedProductIds, setSelectedProductIds] = useState([])
  const [pdfUrl, setPdfUrl] = useState('')
  const [previewOpen, setPreviewOpen] = useState(false)
  const [previewReady, setPreviewReady] = useState(false)
  const previewFrame = useRef(null)

  useEffect(() => {
    let active = true
    async function loadOptions() {
      if (!['batchRegistration', 'batchManagement', 'batchApproval', 'batchQrPrinting'].includes(page)) return
      setLoading(true)
      try {
        const [categoryResult, manufacturerResult, importerResult] = await Promise.all([
          apiRequest('/admin/products/categories?include_inactive=true', {}, session, setSession),
          apiRequest('/admin/products/manufacturers?include_inactive=true', {}, session, setSession),
          apiRequest('/admin/products/importers?include_inactive=true', {}, session, setSession),
        ])
        if (active) {
          setCategories(categoryResult.payload)
          setManufacturers(manufacturerResult.payload)
          setImporters(importerResult.payload)
        }
      } catch (requestError) {
        if (active) setError(requestError.message)
      } finally {
        if (active) setLoading(false)
      }
    }
    loadOptions()
    return () => { active = false }
  }, [apiRequest, page, session, setSession])

  useEffect(() => {
    let active = true
    async function loadCandidates() {
      if (page !== 'batchRegistration') return
      try {
        const query = existingSearch.trim() ? `?search=${encodeURIComponent(existingSearch.trim())}` : ''
        const result = await apiRequest(`${endpoint}/unassigned-products${query}`, {}, session, setSession)
        if (active) setCandidates(result.payload)
      } catch (requestError) {
        if (active) setError(requestError.message)
      }
    }
    loadCandidates()
    return () => { active = false }
  }, [apiRequest, existingSearch, page, reload, session, setSession])

  useEffect(() => {
    let active = true
    async function loadBatches() {
      if (!['batchManagement', 'batchApproval', 'batchQrPrinting'].includes(page)) return
      setLoading(true)
      try {
        const params = new URLSearchParams()
        if (filters.search.trim()) params.set('search', filters.search.trim())
        if (filters.category_id) params.set('category_id', filters.category_id)
        if (filters.manufacturer_id) params.set('manufacturer_id', filters.manufacturer_id)
        if (page === 'batchManagement') {
          if (filters.importer_name.trim()) params.set('importer_name', filters.importer_name.trim())
          if (filters.submitted_by.trim()) params.set('submitted_by', filters.submitted_by.trim())
        }
        if (filters.registration_date_from) params.set('registration_date_from', filters.registration_date_from)
        if (filters.registration_date_to) params.set('registration_date_to', filters.registration_date_to)
        if (filters.status) params.set('status', filters.status)
        const result = await apiRequest(`${endpoint}${params.size ? `?${params}` : ''}`, {}, session, setSession)
        if (active) {
          setBatches(result.payload)
          if (page === 'batchQrPrinting') {
            let nextId = selectedBatchId || initialBatchId || result.payload[0]?.id || ''
            if (!result.payload.some((batch) => batch.id === nextId)) {
              nextId = result.payload[0]?.id || ''
            }
            if (nextId !== selectedBatchId) setSelectedBatchId(nextId)
          }
        }
      } catch (requestError) {
        if (active) setError(requestError.message)
      } finally {
        if (active) setLoading(false)
      }
    }
    loadBatches()
    return () => { active = false }
  }, [apiRequest, filters, initialBatchId, page, reload, session, selectedBatchId, setSession])

  useEffect(() => {
    let active = true
    async function loadSelectedBatch() {
      if (page !== 'batchQrPrinting' || !selectedBatchId) {
        setBatchDetail(null)
        return
      }
      setLoading(true)
      setError('')
      setPdfUrl('')
      setPreviewOpen(false)
      setPreviewReady(false)
      setBatchDetail(null)
      setSelectedProductIds([])
      try {
        const result = await apiRequest(`${endpoint}/${selectedBatchId}`, {}, session, setSession)
        if (active) {
          setBatchDetail(result.payload)
          setSelectedProductIds(
            result.payload.products
              .filter((product) => product.printable)
              .map((product) => product.id),
          )
        }
      } catch (requestError) {
        if (active) setError(requestError.message)
      } finally {
        if (active) setLoading(false)
      }
    }
    loadSelectedBatch()
    return () => { active = false }
  }, [apiRequest, page, selectedBatchId, session, setSession])

  useEffect(() => {
    if (!pdfUrl) return undefined
    return () => URL.revokeObjectURL(pdfUrl)
  }, [pdfUrl])

  function updateEntry(key, updates) {
    setEntries((current) => current.map((entry) => entry.key === key ? { ...entry, ...updates } : entry))
  }

  function addProduct() {
    setEntries((current) => [...current, newEntry(batchForm)])
    setCreatedBatch(null)
  }

  function updateBatchField(field, value) {
    setBatchForm((current) => ({ ...current, [field]: value }))
    if (field === 'category_id' || field === 'manufacturer_id') {
      setEntries((current) => current.map((entry) => (
        entry.existing_product_id || entry[field] ? entry : { ...entry, [field]: value }
      )))
    }
  }

  async function submitBatch(event) {
    event.preventDefault()
    if (busy) return
    setError('')
    if (entries.length === 0) {
      setError('Add at least one product to this batch.')
      return
    }
    const newEntries = entries.filter((entry) => !entry.existing_product_id)
    if (newEntries.some((entry) => !(entry.image_file instanceof File))) {
      setError('Upload a product image for every new product.')
      return
    }
    const signatures = new Set()
    for (const entry of entries) {
      if (entry.existing_product_id) continue
      const signature = [
        entry.name.trim().toLocaleLowerCase(),
        entry.brand.trim().toLocaleLowerCase(),
        entry.category_id,
        entry.manufacturer_id,
      ].join('|')
      if (signatures.has(signature)) {
        setError(`“${entry.name.trim()}” appears more than once in this batch.`)
        return
      }
      signatures.add(signature)
    }

    const products = entries.map((entry) => {
      if (entry.existing_product_id) return { existing_product_id: entry.existing_product_id }
      return {
        name: entry.name.trim(),
        brand: entry.brand.trim(),
        category_id: entry.category_id || null,
        manufacturer_id: entry.manufacturer_id || null,
        country_of_origin: entry.country_of_origin.trim(),
        description: entry.description.trim() || null,
        manufacturing_date: entry.manufacturing_date || null,
        expiry_date: entry.expiry_date || null,
        quality_information: entry.quality_information.trim() || null,
        max_allowed_selling_price: entry.max_allowed_selling_price || null,
        currency: entry.currency.trim().toUpperCase() || 'SOS',
        allowed_restrictions: entry.allowed_restrictions.trim() || null,
        product_references: entry.product_references.trim() || null,
      }
    })
    const body = new FormData()
    body.append('batch_json', JSON.stringify({
      batch_number: batchForm.batch_number.trim(),
      name: batchForm.name.trim() || null,
      importer_name: batchForm.importer_name.trim(),
      submitted_by_user_id: batchForm.submitted_by_user_id || null,
      category_id: batchForm.category_id,
      manufacturer_id: batchForm.manufacturer_id,
      registration_date: batchForm.registration_date,
      notes: batchForm.notes.trim() || null,
    }))
    body.append('products_json', JSON.stringify(products))
    newEntries.forEach((entry) => body.append('files', entry.image_file))

    setBusy(true)
    try {
      const result = await apiRequest(endpoint, { method: 'POST', body }, session, setSession)
      setCreatedBatch(result.payload)
      setEntries([])
      setBatchForm({
        batch_number: '',
        name: '',
        importer_name: '',
        submitted_by_user_id: '',
        category_id: '',
        manufacturer_id: '',
        registration_date: localDate(),
        notes: '',
      })
      setReload((current) => current + 1)
      notifications.success('Batch registered successfully', `${result.payload.total_product_count} product records and their QR credentials were saved.`)
      try {
        await apiRequest('/admin/dashboard', {}, session, setSession)
      } catch {
        notifications.warning('Batch saved', 'The batch was saved, but dashboard data could not be refreshed.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Batch registration failed', requestError.message || 'Check every product and try again.')
    } finally {
      setBusy(false)
    }
  }

  async function loadBatchDetail(batch, approvalMode = false, editMode = false) {
    setBusy(true)
    setError('')
    try {
      const result = await apiRequest(`${endpoint}/${batch.id}`, {}, session, setSession)
      setBatchDetail(result.payload)
      setEditSubmitterId(result.payload.submitted_by_user_id || '')
      setApprovalMode(approvalMode)
      setBatchEditMode(editMode)
      setSelectedApprovalIds(
        result.payload.products
          .filter((product) => product.approval_status === 'PENDING_REVIEW')
          .map((product) => product.id),
      )
      setRejectionReason('')
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  async function updateBatch(event) {
    event.preventDefault()
    if (!batchDetail || busy) return
    const form = new FormData(event.currentTarget)
    const payload = {
      name: form.get('name') || null,
      importer_name: form.get('importer_name'),
      submitted_by_user_id: form.get('submitted_by_user_id') || null,
      category_id: form.get('category_id'),
      manufacturer_id: form.get('manufacturer_id'),
      registration_date: form.get('registration_date'),
      notes: form.get('notes') || null,
    }
    setBusy(true)
    try {
      await apiRequest(`${endpoint}/${batchDetail.id}`, { method: 'PATCH', body: JSON.stringify(payload) }, session, setSession)
      setBatchDetail(null)
      setReload((current) => current + 1)
      notifications.success('Batch updated', 'Batch details have been saved.')
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Batch update failed', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  async function runBatchApprovalAction(action, body = null) {
    if (!batchDetail || busy) return
    const prompts = {
      submit: `Submit eligible products in ${batchDetail.batch_number} for review?`,
      approve: `Approve ${batchDetail.pending_products} pending-review products in ${batchDetail.batch_number}? Already-approved and ineligible products will remain unchanged.`,
      'approve-selected': `Approve ${selectedApprovalIds.length} selected products?`,
      reject: `Reject all pending products in ${batchDetail.batch_number}?`,
    }
    if (action !== 'reject' && !window.confirm(prompts[action])) return
    if (action === 'reject' && !rejectionReason.trim()) {
      setError('Enter a rejection reason before rejecting pending products.')
      return
    }
    if (action === 'reject' && !window.confirm(prompts.reject)) return
    setError('')
    setBusy(true)
    try {
      const result = await apiRequest(
        `${endpoint}/${batchDetail.id}/${action}`,
        { method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) },
        session,
        setSession,
      )
      setBatchDetail(result.payload)
      setSelectedApprovalIds(
        result.payload.products
          .filter((product) => product.approval_status === 'PENDING_REVIEW')
          .map((product) => product.id),
      )
      setRejectionReason('')
      setReload((current) => current + 1)
      notifications.success(
        'Batch approval check complete',
        result.payload.approval_message || `Batch status: ${result.payload.status.replaceAll('_', ' ')}.`,
      )
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Batch approval was not changed', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  async function openBatchApprovalConfirmation(batch) {
    setBusy(true)
    setApprovalDialogError('')
    setBatchRejectionReason('')
    try {
      const result = await apiRequest(`${endpoint}/${batch.id}`, {}, session, setSession)
      setBatchApprovalConfirmation(result.payload)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Batch approval details could not be loaded', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  async function confirmBatchDecision(action) {
    const target = batchApprovalConfirmation
    if (!target || busy) return
    const body = action === 'reject'
      ? { reason: batchRejectionReason.trim() }
      : null
    if (action === 'reject' && !body.reason) {
      setApprovalDialogError('Enter a rejection reason before rejecting pending review products.')
      return
    }
    setBusy(true)
    setApprovalDialogError('')
    try {
      const result = await apiRequest(
        `${endpoint}/${target.id}/${action}`,
        { method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) },
        session,
        setSession,
      )
      setBatchApprovalConfirmation(null)
      setReload((current) => current + 1)
      notifications.success(
        action === 'approve' ? 'Batch approval check complete' : 'Batch products rejected',
        result.payload.approval_message || `Batch status: ${result.payload.status.replaceAll('_', ' ')}.`,
      )
    } catch (requestError) {
      setApprovalDialogError(requestError.message)
      notifications.error('Batch approval was not changed', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  async function loadApprovalHistory(batch) {
    setBusy(true)
    setHistoryError('')
    setApprovalHistory([])
    setHistoryBatch(batch)
    try {
      const result = await apiRequest(
        `${endpoint}/${batch.id}/approval-history`,
        {},
        session,
        setSession,
      )
      setHistoryBatch(batch)
      setApprovalHistory(result.payload)
    } catch (requestError) {
      setHistoryError(requestError.message)
      notifications.error('Approval history could not be loaded', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  function openQrPrinting(batchId) {
    onBatchSelection?.(batchId)
    setSelectedBatchId(batchId)
    setBatchDetail(null)
    setApprovalMode(false)
    setBatchEditMode(false)
    onPageChange('batchQrPrinting')
  }

  async function downloadBatchPdf(batchId, filename) {
    setBusy(true)
    setError('')
    try {
      const { payload } = await apiRequest(`${endpoint}/${batchId}/qr-labels.pdf`, { responseType: 'blob' }, session, setSession)
      const url = URL.createObjectURL(payload)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      notifications.success('Batch PDF generated', 'The selected batch QR labels are ready to print.')
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Batch PDF could not be generated', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  async function generatePdf() {
    if (!batchDetail || selectedProductIds.length === 0) {
      setError('Select at least one printable product.')
      return
    }
    setBusy(true)
    setError('')
    setPreviewReady(false)
    setPdfUrl('')
    const params = new URLSearchParams()
    selectedProductIds.forEach((id) => params.append('product_ids', id))
    try {
      const { payload } = await apiRequest(
        `${endpoint}/${batchDetail.id}/qr-labels.pdf?${params.toString()}`,
        { responseType: 'blob' },
        session,
        setSession,
      )
      setPdfUrl(URL.createObjectURL(payload))
      setPreviewOpen(true)
      setBatchDetail((current) => current && ({
        ...current,
        products: current.products.map((product) => (
          selectedProductIds.includes(product.id)
            ? { ...product, previously_printed: true }
            : product
        )),
      }))
      notifications.success('QR PDF generated', `${selectedProductIds.length} selected labels are ready.`)
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('QR PDF generation failed', requestError.message)
    } finally {
      setBusy(false)
    }
  }

  function downloadPdf() {
    if (!pdfUrl || !batchDetail) return
    const link = document.createElement('a')
    link.href = pdfUrl
    link.download = `${batchDetail.batch_number}-qr-labels.pdf`
    link.click()
  }

  function printPdf() {
    if (previewReady) previewFrame.current?.contentWindow?.print()
  }

  function updatePrintSelection(productIds) {
    setPdfUrl('')
    setPreviewOpen(false)
    setPreviewReady(false)
    setSelectedProductIds(productIds)
  }

  const printableProducts = (batchDetail?.products ?? []).filter((product) => product.printable)
  const selectedProducts = printableProducts.filter((product) => selectedProductIds.includes(product.id))
  const serialCount = new Set(selectedProducts.map((product) => product.serial_number)).size
  const previouslyPrintedCount = (batchDetail?.products ?? []).filter(
    (product) => product.previously_printed,
  ).length

  const pageTitle = page === 'batchRegistration'
    ? 'Batch Product Registration'
    : page === 'batchManagement'
      ? 'Batch Management'
      : page === 'batchApproval'
        ? 'Batch Approval'
        : 'Batch QR Code Printing'
  const pageDescription = page === 'batchRegistration'
    ? 'Register multiple independent product records together under a single traceable batch.'
    : page === 'batchManagement'
      ? 'Search batches by product, importer and submitter; review approvals and manage printing.'
      : page === 'batchApproval'
        ? 'Review product details and approve, reject, or submit products using the existing approval workflow.'
        : 'Select batch products, verify their identifiers, and produce print-ready A4 labels.'

  if (page === 'batchRegistration') {
    return (
      <BatchMasterRegistration
        apiRequest={apiRequest}
        categories={categories}
        importers={importers}
        initialBatchId={initialBatchId}
        manufacturers={manufacturers}
        onPageChange={onPageChange}
        session={session}
        setSession={setSession}
      />
    )
  }

  return (
    <section className="bp-shell">
      <header className="bp-page-header">
        <div>
          <div className="pm-breadcrumb"><span>GOVERNMENT PORTAL</span><ArrowRight size={12} /><span>PRODUCTS</span><ArrowRight size={12} /><span>BATCHES</span></div>
          <h1>{pageTitle}</h1>
          <p>{pageDescription}</p>
        </div>
        <div className="bp-header-actions">
          {page !== 'batchRegistration' && <button className="pm-button pm-button-primary" onClick={() => onPageChange('batchRegistration')} type="button"><Plus size={16} /> Register batch</button>}
          {page === 'batchRegistration' && <button className="pm-button pm-button-secondary" onClick={() => onPageChange('batchManagement')} type="button">Batch Management</button>}
        </div>
      </header>
      <Notice clear={() => setError('')} error={error} />

      {page === 'batchRegistration' && (
        <form className="bp-registration-form" onSubmit={submitBatch}>
          <section className="pm-card bp-card">
            <div className="pm-card-heading">
              <span className="pm-card-icon"><ClipboardList size={18} /></span>
              <div><h2>Batch information</h2><p>Batch ID is generated automatically after the database transaction commits.</p></div>
              <div className="bp-count-badge"><Package size={15} /><strong>{entries.length}</strong><span>products</span></div>
            </div>
            <div className="bp-form-grid bp-batch-grid">
              <Field label="Batch number *"><input maxLength={100} onChange={(event) => updateBatchField('batch_number', event.target.value)} required value={batchForm.batch_number} /></Field>
              <Field label="Batch name"><input maxLength={180} onChange={(event) => updateBatchField('name', event.target.value)} value={batchForm.name} /></Field>
              <Field label="Importer Name *"><input maxLength={180} onChange={(event) => updateBatchField('importer_name', event.target.value)} required value={batchForm.importer_name} /></Field>
              <Field label="Submitted By"><SubmitterPicker apiRequest={apiRequest} onChange={(value) => updateBatchField('submitted_by_user_id', value)} session={session} setSession={setSession} value={batchForm.submitted_by_user_id} /></Field>
              <Field label="Manufacturer *">
                <select onChange={(event) => updateBatchField('manufacturer_id', event.target.value)} required value={batchForm.manufacturer_id}>
                  <option value="">Select manufacturer</option>
                  {manufacturers.filter((item) => item.is_active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </Field>
              <Field label="Product category *">
                <select onChange={(event) => updateBatchField('category_id', event.target.value)} required value={batchForm.category_id}>
                  <option value="">Select category</option>
                  {categories.filter((item) => item.is_active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </Field>
              <Field label="Registration date *"><input onChange={(event) => updateBatchField('registration_date', event.target.value)} required type="date" value={batchForm.registration_date} /></Field>
              <Field label="Batch status"><input disabled value="PENDING REVIEW" /></Field>
              <Field label="Description / notes" wide><textarea maxLength={10000} onChange={(event) => updateBatchField('notes', event.target.value)} rows={3} value={batchForm.notes} /></Field>
            </div>
          </section>

          <section className="pm-card bp-card">
            <div className="bp-products-heading">
              <div className="pm-card-heading"><span className="pm-card-icon"><Package size={18} /></span><div><h2>Products in this batch</h2><p>Each new product receives its own record, code, serial, image and verification QR.</p></div></div>
              <div className="bp-product-controls">
                <label className="bp-search"><Search size={15} /><input aria-label="Search existing products" onChange={(event) => setExistingSearch(event.target.value)} placeholder="Find existing product" value={existingSearch} /></label>
                <button className="pm-button pm-button-primary" onClick={addProduct} type="button"><Plus size={15} /> Add product</button>
              </div>
            </div>
            <p className="bp-existing-hint">Use the optional existing-product selector inside a product card to link an active, unassigned record without duplicating it.</p>
            {entries.length === 0 && <div className="bp-empty"><Package size={22} /><strong>No products added yet</strong><span>Add a new product or select an existing product record.</span><button className="pm-button pm-button-primary" onClick={addProduct} type="button"><Plus size={15} /> Add first product</button></div>}
            <div className="bp-entry-list">
              {entries.map((entry, index) => (
                <ProductEntry
                  candidates={candidates}
                  categories={categories}
                  entries={entries}
                  index={index}
                  key={entry.key}
                  manufacturers={manufacturers}
                  onChange={updateEntry}
                  onRemove={(key) => setEntries((current) => current.filter((item) => item.key !== key))}
                  row={entry}
                />
              ))}
            </div>
            <div className="bp-submit-row">
              <span><ShieldCheck size={16} /> All products and QR credentials are committed together or rolled back together.</span>
              <button className="pm-button pm-button-primary" disabled={busy || categories.length === 0 || manufacturers.length === 0} type="submit"><Check size={16} /> {busy ? 'Saving batch…' : `Save batch · ${entries.length} product${entries.length === 1 ? '' : 's'}`}</button>
            </div>
          </section>
          {createdBatch && (
            <section className="bp-success-card" role="status">
              <span className="bp-success-icon"><Check size={19} /></span>
              <div><strong>Batch registered successfully</strong><span>{createdBatch.batch_number} · Batch ID {createdBatch.id} · {createdBatch.total_product_count} products</span></div>
              <button className="pm-button pm-button-secondary" onClick={() => onPageChange('batchManagement')} type="button">View Batch Management</button>
            </section>
          )}
        </form>
      )}

      {page === 'batchManagement' && (
        <>
          <div className="bp-summary-grid">
            <article><span><ClipboardList size={17} /></span><div><small>Batches</small><strong>{batches.length}</strong></div></article>
            <article><span><Package size={17} /></span><div><small>Registered products</small><strong>{batches.reduce((sum, item) => sum + item.total_product_count, 0)}</strong></div></article>
            <article><span><BadgeCheck size={17} /></span><div><small>Approved products</small><strong>{batches.reduce((sum, item) => sum + item.approved_products, 0)}</strong></div></article>
            <article><span><ShieldCheck size={17} /></span><div><small>Pending products</small><strong>{batches.reduce((sum, item) => sum + item.pending_products, 0)}</strong></div></article>
            <article><span><CircleAlert size={17} /></span><div><small>Recalled products</small><strong>{batches.reduce((sum, item) => sum + item.recalled_products, 0)}</strong></div></article>
          </div>
          <article className="pm-card bp-card">
            <div className="bp-filter-grid">
              <label className="bp-search"><Search size={15} /><input aria-label="Search batches" onChange={(event) => setFilters((current) => ({ ...current, search: event.target.value }))} placeholder="Batch, product, manufacturer, importer or submitter" value={filters.search} /></label>
              <select aria-label="Filter by category" onChange={(event) => setFilters((current) => ({ ...current, category_id: event.target.value }))} value={filters.category_id}><option value="">All categories</option>{categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
              <select aria-label="Filter by manufacturer" onChange={(event) => setFilters((current) => ({ ...current, manufacturer_id: event.target.value }))} value={filters.manufacturer_id}><option value="">All manufacturers</option>{manufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
              <input aria-label="Filter by importer name" maxLength={180} onChange={(event) => setFilters((current) => ({ ...current, importer_name: event.target.value }))} placeholder="Filter importer name" value={filters.importer_name} />
              <input aria-label="Filter by submitted by" maxLength={180} onChange={(event) => setFilters((current) => ({ ...current, submitted_by: event.target.value }))} placeholder="Filter Submitted By" value={filters.submitted_by} />
              <label className="bp-filter-date"><CalendarDays size={14} /><input aria-label="Registration date from" onChange={(event) => setFilters((current) => ({ ...current, registration_date_from: event.target.value }))} type="date" value={filters.registration_date_from} /></label>
              <label className="bp-filter-date"><CalendarDays size={14} /><input aria-label="Registration date to" onChange={(event) => setFilters((current) => ({ ...current, registration_date_to: event.target.value }))} type="date" value={filters.registration_date_to} /></label>
              <select aria-label="Filter by batch status" onChange={(event) => setFilters((current) => ({ ...current, status: event.target.value }))} value={filters.status}><option value="">All batch statuses</option>{batchStatuses.map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}</select>
            </div>
            <div className="bp-table-wrap">
              <table className="pm-table bp-batch-table">
                <thead><tr><th>Batch number / name</th><th>Product name</th><th>Manufacturer</th><th>Importer name</th><th>Submitted By</th><th>Category</th><th>Registration date</th><th>Total</th><th>Draft</th><th>Pending</th><th>Approved</th><th>Rejected</th><th>Suspended</th><th>Recalled</th><th>Status</th><th>Created by</th><th>Actions</th></tr></thead>
                <tbody>
                  {batches.map((batch) => (
                    <tr key={batch.id}>
                      <td><strong>{batch.batch_number}</strong><small>{batch.name || batch.id}</small></td>
                      <td>{batch.product_name || '—'}</td>
                      <td>{batch.manufacturer.name}</td>
                      <td>{batch.importer_name || 'Not recorded'}</td>
                      <td>{batch.submitted_by_name}</td>
                      <td>{batch.category.name}</td>
                      <td>{formatDate(batch.registration_date)}</td>
                      <td>{batch.total_product_count}</td>
                      <td>{batch.draft_products}</td>
                      <td>{batch.pending_products}</td>
                      <td>{batch.approved_products}</td>
                      <td>{batch.rejected_products}</td>
                      <td>{batch.suspended_products}</td>
                      <td>{batch.recalled_products}</td>
                      <td><ProductStatus status={batch.status} /></td>
                      <td>{batch.created_by_username}</td>
                      <td>
                        <div className="bp-row-actions">
                          <button onClick={() => loadBatchDetail(batch)} type="button">View details</button>
                          <button onClick={() => loadBatchDetail(batch, false, true)} type="button">Edit</button>
                          <button onClick={() => loadBatchDetail(batch, true)} type="button">Manage products</button>
                          {batch.status === 'DRAFT' && batch.total_product_count === 0 && <button onClick={() => { onBatchSelection?.(batch.id); onPageChange('batchRegistration') }} type="button">Continue sample</button>}
                          <button disabled={busy || batch.total_product_count === 0} onClick={() => openBatchApprovalConfirmation(batch)} type="button">Approve batch</button>
                          <button disabled={busy} onClick={() => loadApprovalHistory(batch)} type="button">Approval history</button>
                          <button onClick={() => openQrPrinting(batch.id)} type="button">Print QR</button>
                          <button disabled={busy} onClick={() => downloadBatchPdf(batch.id, `${batch.batch_number}-qr-labels.pdf`)} type="button">Export PDF</button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {loading && <div className="bp-empty bp-empty-compact">Loading batches…</div>}
              {!loading && batches.length === 0 && <div className="bp-empty"><ClipboardList size={22} /><strong>No batches match these filters</strong><span>Adjust filters or register a new batch.</span></div>}
            </div>
          </article>
        </>
      )}

      {page === 'batchApproval' && (
        <>
          <div className="bp-summary-grid">
            <article><span><ClipboardList size={17} /></span><div><small>Review batches</small><strong>{batches.length}</strong></div></article>
            <article><span><Package size={17} /></span><div><small>Products in view</small><strong>{batches.reduce((sum, item) => sum + item.total_product_count, 0)}</strong></div></article>
            <article><span><ShieldCheck size={17} /></span><div><small>Pending products</small><strong>{batches.reduce((sum, item) => sum + item.pending_products, 0)}</strong></div></article>
            <article><span><BadgeCheck size={17} /></span><div><small>Approved products</small><strong>{batches.reduce((sum, item) => sum + item.approved_products, 0)}</strong></div></article>
          </div>
          <article className="pm-card bp-card">
            <div className="bp-filter-grid">
              <label className="bp-search"><Search size={15} /><input aria-label="Search approval batches" onChange={(event) => setFilters((current) => ({ ...current, search: event.target.value }))} placeholder="Batch number, manufacturer or category" value={filters.search} /></label>
              <select aria-label="Filter approval batches by category" onChange={(event) => setFilters((current) => ({ ...current, category_id: event.target.value }))} value={filters.category_id}><option value="">All categories</option>{categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
              <select aria-label="Filter approval batches by manufacturer" onChange={(event) => setFilters((current) => ({ ...current, manufacturer_id: event.target.value }))} value={filters.manufacturer_id}><option value="">All manufacturers</option>{manufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
              <label className="bp-filter-date"><CalendarDays size={14} /><input aria-label="Registration date from" onChange={(event) => setFilters((current) => ({ ...current, registration_date_from: event.target.value }))} type="date" value={filters.registration_date_from} /></label>
              <label className="bp-filter-date"><CalendarDays size={14} /><input aria-label="Registration date to" onChange={(event) => setFilters((current) => ({ ...current, registration_date_to: event.target.value }))} type="date" value={filters.registration_date_to} /></label>
              <select aria-label="Filter approval batches by status" onChange={(event) => setFilters((current) => ({ ...current, status: event.target.value }))} value={filters.status}><option value="">All batch statuses</option>{batchStatuses.map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}</select>
            </div>
            <div className="bp-table-wrap">
              <table className="pm-table bp-batch-table">
                <thead><tr><th>Batch</th><th>Product name</th><th>Manufacturer</th><th>Importer</th><th>Submitted By</th><th>Category</th><th>Registered</th><th>Generated</th><th>Draft</th><th>Pending</th><th>Approved</th><th>Rejected</th><th>Suspended / recalled</th><th>Status</th><th>Action</th></tr></thead>
                <tbody>{batches.map((batch) => (
                  <tr key={batch.id}>
                    <td><strong>{batch.batch_number}</strong><small>{batch.name || batch.id}</small></td>
                    <td>{batch.product_name || '—'}</td>
                    <td>{batch.manufacturer.name}</td>
                    <td>{batch.importer_name || 'Not recorded'}</td>
                    <td>{batch.submitted_by_name}</td>
                    <td>{batch.category.name}</td>
                    <td>{formatDate(batch.registration_date)}</td>
                    <td>{batch.total_product_count}</td>
                    <td>{batch.draft_products}</td>
                    <td>{batch.pending_products}</td>
                    <td>{batch.approved_products}</td>
                    <td>{batch.rejected_products}</td>
                    <td>{batch.suspended_products} / {batch.recalled_products}</td>
                    <td><ProductStatus status={batch.status} /></td>
                    <td><button className="pm-button pm-button-small pm-button-secondary" onClick={() => loadBatchDetail(batch, true)} type="button">Review batch</button></td>
                  </tr>
                ))}</tbody>
              </table>
              {loading && <div className="bp-empty bp-empty-compact">Loading approval batches…</div>}
              {!loading && batches.length === 0 && <div className="bp-empty"><BadgeCheck size={22} /><strong>No batches match these filters</strong><span>Adjust filters or register a batch.</span></div>}
            </div>
          </article>
        </>
      )}

      {page === 'batchQrPrinting' && (
        <article className="pm-card bp-card bp-print-card">
          <div className="pm-card-heading"><span className="pm-card-icon"><Printer size={18} /></span><div><h2>Choose batch and products</h2><p>Only approved products with active, matching saved QR and serial identities are printable.</p></div></div>
          <div className="bp-print-filters">
            <label className="bp-search"><Search size={15} /><input aria-label="Search batches by batch number or product name" maxLength={180} onChange={(event) => setFilters((current) => ({ ...current, search: event.target.value }))} placeholder="Search batch number or product name" value={filters.search} /></label>
            <select aria-label="Filter print batches by manufacturer" onChange={(event) => setFilters((current) => ({ ...current, manufacturer_id: event.target.value }))} value={filters.manufacturer_id}><option value="">All manufacturers</option>{manufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
            <select aria-label="Filter print batches by category" onChange={(event) => setFilters((current) => ({ ...current, category_id: event.target.value }))} value={filters.category_id}><option value="">All categories</option>{categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
            <label className="bp-filter-date"><CalendarDays size={14} /><input aria-label="Print batch registration date from" onChange={(event) => setFilters((current) => ({ ...current, registration_date_from: event.target.value }))} type="date" value={filters.registration_date_from} /></label>
            <label className="bp-filter-date"><CalendarDays size={14} /><input aria-label="Print batch registration date to" onChange={(event) => setFilters((current) => ({ ...current, registration_date_to: event.target.value }))} type="date" value={filters.registration_date_to} /></label>
            <select aria-label="Filter print batches by status" onChange={(event) => setFilters((current) => ({ ...current, status: event.target.value }))} value={filters.status}><option value="">All batch statuses</option>{batchStatuses.map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}</select>
          </div>
          <div className="bp-print-selectors">
            <Field label="Registration batch *">
              <select onChange={(event) => { setSelectedBatchId(event.target.value); onBatchSelection?.(event.target.value); setPdfUrl(''); setPreviewOpen(false); setPreviewReady(false) }} value={selectedBatchId}>
                <option value="">Select batch</option>
                {batches.map((batch) => <option key={batch.id} value={batch.id}>{batch.batch_number} · {batch.total_product_count} products</option>)}
              </select>
            </Field>
            {batchDetail && <div className="bp-selected-batch-summary">
              <div><small>Batch</small><strong>{batchDetail.batch_number}</strong><span>{batchDetail.name || 'No batch name'}</span></div>
              <div><small>Manufacturer</small><strong>{batchDetail.manufacturer.name}</strong></div>
              <div><small>Category</small><strong>{batchDetail.category.name}</strong></div>
              <div><small>Registered</small><strong>{formatDate(batchDetail.registration_date)}</strong></div>
              <div><small>Total products</small><strong>{batchDetail.total_product_count}</strong></div>
            </div>}
          </div>
          {batchDetail && (
            <>
              <div className="bp-selection-summary">
                <div><span>Total products</span><strong>{batchDetail.total_product_count}</strong></div>
                <div><span>Selected products</span><strong>{selectedProducts.length}</strong></div>
                <div><span>Printable products</span><strong>{printableProducts.length}</strong></div>
                <div><span>QR codes</span><strong>{selectedProducts.filter((product) => product.qr_generated).length}</strong></div>
                <div><span>Unique serial numbers</span><strong>{serialCount}</strong></div>
                <div><span>Previously printed</span><strong>{previouslyPrintedCount}</strong></div>
                <div><span>Estimated pages</span><strong>{Math.ceil(selectedProducts.length / 12)}</strong></div>
              </div>
              <div className="bp-select-actions">
                <label><input checked={printableProducts.length > 0 && selectedProducts.length === printableProducts.length} onChange={(event) => updatePrintSelection(event.target.checked ? printableProducts.map((product) => product.id) : [])} type="checkbox" /> Select all eligible products</label>
                <button className="pm-button pm-button-secondary" disabled={selectedProductIds.length === 0} onClick={() => updatePrintSelection([])} type="button">Clear selection</button>
              </div>
              <div className="bp-table-wrap">
                <table className="pm-table bp-products-table">
                  <thead><tr><th>Select</th><th>Product</th><th>Product code</th><th>Serial number</th><th>Approval</th><th>QR</th><th>Print eligibility</th><th>Print history</th></tr></thead>
                  <tbody>{batchDetail.products.map((product) => {
                    const printable = product.printable
                    return <tr key={product.id}>
                      <td><input aria-label={`Select ${product.name}`} checked={selectedProductIds.includes(product.id)} disabled={!printable} onChange={(event) => updatePrintSelection(event.target.checked ? [...selectedProductIds, product.id] : selectedProductIds.filter((id) => id !== product.id))} type="checkbox" /></td>
                      <td><strong>{product.name}</strong><small>{product.brand || 'Brand not set'}</small></td>
                      <td>{product.product_code}</td>
                      <td>{product.serial_number}</td>
                      <td><ProductStatus status={product.approval_status} /></td>
                      <td>{product.qr_revoked_at ? 'Revoked' : product.qr_generated ? product.qr_active ? 'Active' : 'Awaiting approval' : 'Missing'}</td>
                      <td><strong>{printable ? 'Eligible' : 'Not printable'}</strong>{!printable && <small className="bp-printability-reason">{product.printability_issues.join('; ')}</small>}</td>
                      <td>{product.previously_printed ? 'Printed before' : 'Not printed yet'}</td>
                    </tr>
                  })}</tbody>
                </table>
              </div>
              <div className="bp-pdf-actions">
                <button className="pm-button pm-button-primary" disabled={busy || selectedProductIds.length === 0} onClick={generatePdf} type="button"><FileSearch size={16} /> {busy ? 'Generating PDF…' : 'Preview QR labels'}</button>
                <button className="pm-button pm-button-secondary" disabled={!previewReady} onClick={downloadPdf} type="button"><ArrowDownToLine size={15} /> Download PDF</button>
                <button className="pm-button pm-button-secondary" disabled={!previewReady} onClick={printPdf} type="button"><Printer size={15} /> Print</button>
              </div>
              <p className="bp-print-note"><ShieldCheck size={15} /> Each label contains only its QR, product name and serial number. A4 portrait · 3 columns × 4 rows · no identifiers are regenerated when reprinting.</p>
            </>
          )}
          {loading && <div className="bp-empty bp-empty-compact">Loading batch products…</div>}
          {!loading && !batchDetail && <div className="bp-empty"><QrCode size={22} /><strong>{batches.length ? 'Select a batch to begin' : 'No batches match these filters'}</strong><span>{batches.length ? 'The total product count and individual records will appear here.' : 'Adjust the search or filters to find another batch.'}</span></div>}
        </article>
      )}

      {previewOpen && pdfUrl && (
        <article className="pm-card bp-card bp-preview-card">
          <div className="pm-card-heading"><span className="pm-card-icon"><FileSearch size={18} /></span><div><h2>PDF label preview</h2><p>Generated from the selected batch records and existing QR images.</p></div></div>
          <iframe onLoad={() => setPreviewReady(true)} ref={previewFrame} src={pdfUrl} title="Batch QR label PDF preview" />
        </article>
      )}

      {batchDetail && ['batchManagement', 'batchApproval'].includes(page) && (
        <div aria-label="Batch details" aria-modal="true" className="bp-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setBatchDetail(null) }} role="dialog">
          <section className="bp-modal">
            <header><div><small>REGISTRATION BATCH</small><h2>{batchDetail.batch_number}</h2><p>Batch ID: {batchDetail.id}</p></div><button aria-label="Close batch details" className="bp-icon-button" onClick={() => setBatchDetail(null)} type="button"><X size={18} /></button></header>
            {approvalMode ? (
              <>
                <div className="bp-modal-summary"><span>Batch status: <strong>{batchDetail.status.replaceAll('_', ' ')}</strong></span><span>Importer: <strong>{batchDetail.importer_name || 'Not recorded'}</strong></span><span>Submitted By: <strong>{batchDetail.submitted_by_name}</strong></span><span>Quantity: <strong>{batchDetail.total_quantity}</strong></span><span>{batchDetail.generated_products} generated</span><span>{batchDetail.draft_products} draft</span><span>{batchDetail.pending_products} pending review</span><span>{batchDetail.approved_products} approved</span><span>{batchDetail.rejected_products} rejected</span><span>{batchDetail.suspended_products} suspended</span><span>{batchDetail.recalled_products} recalled</span></div>
                {batchDetail.master_sample && <article className="bp-sample-detail">
                  <div><MasterSampleImage apiRequest={apiRequest} path={batchDetail.master_sample.image_url} session={session} setSession={setSession} title={`${batchDetail.master_sample.name} master sample`} /><small>MASTER PRODUCT SAMPLE</small><h3>{batchDetail.master_sample.name}</h3><span>{batchDetail.master_sample.brand} · {batchDetail.master_sample.country_of_origin}</span><p>{batchDetail.master_sample.description || 'No description'}</p></div>
                  <dl><div><dt>Manufactured</dt><dd>{formatDate(batchDetail.master_sample.manufacturing_date)}</dd></div><div><dt>Expires</dt><dd>{formatDate(batchDetail.master_sample.expiry_date)}</dd></div><div><dt>Maximum price</dt><dd>{batchDetail.master_sample.max_allowed_selling_price ? `${batchDetail.master_sample.currency} ${batchDetail.master_sample.max_allowed_selling_price}` : 'Not set'}</dd></div><div><dt>Quality</dt><dd>{batchDetail.master_sample.quality_information || 'Not set'}</dd></div><div><dt>Restrictions</dt><dd>{batchDetail.master_sample.allowed_restrictions || 'None specified'}</dd></div><div><dt>References</dt><dd>{batchDetail.master_sample.product_references || 'None specified'}</dd></div></dl>
                </article>}
                <div className="bp-approval-toolbar">
                  {(batchDetail.products.some((product) => ['DRAFT', 'REJECTED'].includes(product.approval_status))) && <button className="pm-button pm-button-secondary" disabled={busy} onClick={() => runBatchApprovalAction('submit')} type="button"><RefreshCw size={15} /> Submit eligible products</button>}
                  <button className="pm-button pm-button-primary" disabled={busy || batchDetail.generated_products === 0} onClick={() => runBatchApprovalAction('approve')} type="button"><BadgeCheck size={15} /> Approve entire batch</button>
                  <button className="pm-button pm-button-secondary" disabled={busy || selectedApprovalIds.length === 0} onClick={() => runBatchApprovalAction('approve-selected', { product_ids: selectedApprovalIds })} type="button"><Check size={15} /> Approve selected ({selectedApprovalIds.length})</button>
                </div>
                <div className="bp-rejection-control">
                  <Field label="Rejection reason *"><textarea maxLength={2000} onChange={(event) => setRejectionReason(event.target.value)} placeholder="Explain why pending products are rejected" rows={2} value={rejectionReason} /></Field>
                  <button className="pm-button pm-button-secondary" disabled={busy || batchDetail.pending_products === 0 || !rejectionReason.trim()} onClick={() => runBatchApprovalAction('reject', { reason: rejectionReason.trim() })} type="button">Reject all pending products</button>
                </div>
                <p className="bp-approval-note"><ShieldCheck size={15} /> Approval validates every selected product and rolls back the full action if any product is ineligible. Suspended and recalled products cannot be overridden here.</p>
                <div className="bp-table-wrap bp-modal-table"><table className="pm-table bp-approval-table"><thead><tr><th>Select</th><th>Product</th><th>Image</th><th>Code / serial</th><th>Manufactured / expires</th><th>Quality / price</th><th>Restrictions</th><th>Status</th></tr></thead><tbody>
                  {batchDetail.products.map((product) => (
                    <tr key={product.id}>
                      <td><input aria-label={`Select ${product.name} for approval`} checked={selectedApprovalIds.includes(product.id)} disabled={busy || product.approval_status !== 'PENDING_REVIEW'} onChange={(event) => setSelectedApprovalIds((current) => event.target.checked ? [...current, product.id] : current.filter((id) => id !== product.id))} type="checkbox" /></td>
                      <td><strong>{product.name}</strong><small>{product.brand} · {product.manufacturer.name} · {product.category.name}</small><small>{product.country_of_origin}</small></td>
                      <td>{product.image_url ? <MasterSampleImage apiRequest={apiRequest} path={product.image_url} session={session} setSession={setSession} title={`${product.name} product image`} /> : 'Missing'}</td>
                      <td>{product.product_code}<small>{product.serial_number}</small></td>
                      <td>{formatDate(product.manufacturing_date)}<small>{formatDate(product.expiry_date)}</small></td>
                      <td>{product.quality_information || 'Not specified'}<small>{product.max_allowed_selling_price ? `${product.currency || 'SOS'} ${product.max_allowed_selling_price}` : 'Price not set'}</small></td>
                      <td>{product.allowed_restrictions || 'None specified'}<small>{product.product_references || ''}</small></td>
                      <td><ProductStatus status={product.approval_status} /></td>
                    </tr>
                  ))}
                </tbody></table></div>
              </>
            ) : (
              <>
                <div className="bp-modal-summary"><span>Manufacturer: <strong>{batchDetail.manufacturer.name}</strong></span><span>Importer Name: <strong>{batchDetail.importer_name || 'Not recorded'}</strong></span><span>Submitted By: <strong>{batchDetail.submitted_by_name}</strong></span><span>Category: <strong>{batchDetail.category.name}</strong></span><span>Master product: <strong>{batchDetail.master_product_name || batchDetail.product_name || 'Not saved'}</strong></span><span>Quantity: <strong>{batchDetail.total_quantity}</strong></span><span>Generated: <strong>{batchDetail.generated_products}</strong></span></div>
                {batchDetail.master_sample && <article className="bp-sample-detail">
                  <div><MasterSampleImage apiRequest={apiRequest} path={batchDetail.master_sample.image_url} session={session} setSession={setSession} title={`${batchDetail.master_sample.name} master sample`} /><small>MASTER PRODUCT SAMPLE</small><h3>{batchDetail.master_sample.name}</h3><span>{batchDetail.master_sample.brand} · {batchDetail.master_sample.country_of_origin}</span><p>{batchDetail.master_sample.description || 'No description'}</p></div>
                  <dl><div><dt>Manufactured</dt><dd>{formatDate(batchDetail.master_sample.manufacturing_date)}</dd></div><div><dt>Expires</dt><dd>{formatDate(batchDetail.master_sample.expiry_date)}</dd></div><div><dt>Maximum price</dt><dd>{batchDetail.master_sample.max_allowed_selling_price ? `${batchDetail.master_sample.currency} ${batchDetail.master_sample.max_allowed_selling_price}` : 'Not set'}</dd></div><div><dt>Quality</dt><dd>{batchDetail.master_sample.quality_information || 'Not set'}</dd></div><div><dt>Restrictions</dt><dd>{batchDetail.master_sample.allowed_restrictions || 'None specified'}</dd></div><div><dt>References</dt><dd>{batchDetail.master_sample.product_references || 'None specified'}</dd></div></dl>
                </article>}
                {batchEditMode ? (
                  <form className="bp-form-grid bp-edit-form" onSubmit={updateBatch}>
                  <Field label="Batch name"><input defaultValue={batchDetail.name || ''} maxLength={180} name="name" /></Field>
                  <Field label="Importer Name *"><input defaultValue={batchDetail.importer_name || ''} maxLength={180} minLength={1} name="importer_name" required /></Field>
                  <Field label="Submitted By"><SubmitterPicker apiRequest={apiRequest} initialName={batchDetail.submitted_by_name} onChange={setEditSubmitterId} session={session} setSession={setSession} value={editSubmitterId} /></Field>
                  <Field label="Category"><select defaultValue={batchDetail.category.id} name="category_id" required>{categories.filter((item) => item.is_active || item.id === batchDetail.category.id).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>
                  <Field label="Manufacturer"><select defaultValue={batchDetail.manufacturer.id} name="manufacturer_id" required>{manufacturers.filter((item) => item.is_active || item.id === batchDetail.manufacturer.id).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>
                  <Field label="Registration date"><input defaultValue={batchDetail.registration_date} name="registration_date" required type="date" /></Field>
                  <Field label="Notes" wide><textarea defaultValue={batchDetail.notes || ''} maxLength={10000} name="notes" rows={3} /></Field>
                  <div className="bp-modal-actions bp-field-wide"><button className="pm-button pm-button-secondary" onClick={() => setBatchDetail(null)} type="button">Cancel</button><button className="pm-button pm-button-primary" disabled={busy} type="submit"><Check size={15} /> Save changes</button></div>
                  </form>
                ) : (
                  <>
                    <dl className="bp-details-grid">
                      <div><dt>Batch name</dt><dd>{batchDetail.name || 'Not provided'}</dd></div>
                      <div><dt>Batch number</dt><dd>{batchDetail.batch_number}</dd></div>
                      <div><dt>Importer Name</dt><dd>{batchDetail.importer_name || 'Not recorded'}</dd></div>
                      <div><dt>Submitted By</dt><dd>{batchDetail.submitted_by_name}</dd></div>
                      <div><dt>Created By</dt><dd>{batchDetail.created_by_username}</dd></div>
                      <div><dt>Registration date</dt><dd>{formatDate(batchDetail.registration_date)}</dd></div>
                      <div><dt>Manufacturer</dt><dd>{batchDetail.manufacturer.name}</dd></div>
                      <div><dt>Category</dt><dd>{batchDetail.category.name}</dd></div>
                      <div><dt>Batch status</dt><dd><ProductStatus status={batchDetail.status} /></dd></div>
                      <div><dt>Notes</dt><dd>{batchDetail.notes || 'No notes'}</dd></div>
                    </dl>
                    <div className="bp-table-wrap bp-modal-table">
                      <table className="pm-table">
                        <thead><tr><th>Product name</th><th>Product code</th><th>Serial number</th><th>Status</th></tr></thead>
                        <tbody>{batchDetail.products.map((product) => (
                          <tr key={product.id}>
                            <td>{product.name}</td><td>{product.product_code}</td><td>{product.serial_number}</td><td><ProductStatus status={product.approval_status} /></td>
                          </tr>
                        ))}</tbody>
                      </table>
                    </div>
                    <div className="bp-modal-actions bp-details-actions">
                      <button className="pm-button pm-button-secondary" onClick={() => setApprovalMode(true)} type="button">Manage products</button>
                      <button className="pm-button pm-button-primary" onClick={() => setBatchEditMode(true)} type="button">Edit batch</button>
                    </div>
                  </>
                )}
              </>
            )}
          </section>
        </div>
      )}

      {batchApprovalConfirmation && (
        <div
          aria-label="Approve or reject registration batch"
          aria-modal="true"
          className="bp-modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !busy) setBatchApprovalConfirmation(null)
          }}
          role="dialog"
        >
          <section className="bp-modal bp-confirm-modal">
            <header>
              <div><small>BATCH APPROVAL CONFIRMATION</small><h2>{batchApprovalConfirmation.batch_number}</h2><p>{batchApprovalConfirmation.name || 'Batch name not provided'}</p></div>
              <button aria-label="Close batch approval confirmation" className="bp-icon-button" disabled={busy} onClick={() => setBatchApprovalConfirmation(null)} type="button"><X size={18} /></button>
            </header>
            <div className="bp-modal-summary">
              <span>Importer Name: <strong>{batchApprovalConfirmation.importer_name || 'Not recorded'}</strong></span>
              <span>Submitted By: <strong>{batchApprovalConfirmation.submitted_by_name}</strong></span>
              <span>Total products: <strong>{batchApprovalConfirmation.total_product_count}</strong></span>
              <span>Pending review: <strong>{batchApprovalConfirmation.pending_products}</strong></span>
              <span>Draft: <strong>{batchApprovalConfirmation.draft_products}</strong></span>
              <span>Approved: <strong>{batchApprovalConfirmation.approved_products}</strong></span>
              <span>Rejected: <strong>{batchApprovalConfirmation.rejected_products}</strong></span>
              <span>Suspended: <strong>{batchApprovalConfirmation.suspended_products}</strong></span>
              <span>Recalled: <strong>{batchApprovalConfirmation.recalled_products}</strong></span>
            </div>
            {approvalDialogError && <Notice clear={() => setApprovalDialogError('')} error={approvalDialogError} />}
            {batchApprovalConfirmation.draft_products > 0 && (
              <p className="bp-approval-warning">This batch contains draft products. Submit the products for review before approving the entire batch.</p>
            )}
            <p className="bp-approval-note"><ShieldCheck size={15} /> Only valid pending-review products will be approved. Already-approved, draft, rejected, suspended, and recalled products will not be approved again; drafts must first be submitted for review. Any validation failure blocks approval of all pending products. Reject Entire Batch rejects pending-review products only.</p>
            <Field label="Rejection reason (required to reject)"><textarea maxLength={2000} onChange={(event) => setBatchRejectionReason(event.target.value)} rows={3} value={batchRejectionReason} /></Field>
            <div className="bp-modal-actions bp-confirm-actions">
              <button className="pm-button pm-button-secondary" disabled={busy || batchApprovalConfirmation.pending_products === 0 || !batchRejectionReason.trim()} onClick={() => confirmBatchDecision('reject')} type="button">{busy ? 'Processing…' : 'Reject Entire Batch'}</button>
              <button className="pm-button pm-button-primary" disabled={busy || batchApprovalConfirmation.total_product_count === 0} onClick={() => confirmBatchDecision('approve')} type="button"><BadgeCheck size={15} /> {busy ? 'Processing…' : 'Approve Eligible Products'}</button>
              <button className="pm-button pm-button-secondary" disabled={busy} onClick={() => setBatchApprovalConfirmation(null)} type="button">Cancel</button>
            </div>
          </section>
        </div>
      )}

      {historyBatch && (
        <div
          aria-label="Batch approval history"
          aria-modal="true"
          className="bp-modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setHistoryBatch(null)
          }}
          role="dialog"
        >
          <section className="bp-modal">
            <header>
              <div><small>APPROVAL HISTORY</small><h2>{historyBatch.batch_number}</h2><p>Product status changes, actors, timestamps and recorded notes.</p></div>
              <button aria-label="Close approval history" className="bp-icon-button" onClick={() => setHistoryBatch(null)} type="button"><X size={18} /></button>
            </header>
            {historyError && <Notice clear={() => setHistoryError('')} error={historyError} />}
            <div className="bp-table-wrap bp-history-table">
              <table className="pm-table">
                <thead><tr><th>Product</th><th>Action</th><th>Previous status</th><th>New status</th><th>Admin</th><th>Date and time</th><th>Note / reason</th></tr></thead>
                <tbody>
                  {approvalHistory.map((item) => (
                    <tr key={item.id}>
                      <td><strong>{item.product_name}</strong><small>{item.product_code}</small></td>
                      <td>{item.action.replaceAll('_', ' ')}</td>
                      <td>{item.previous_status || '—'}</td>
                      <td>{item.new_status}</td>
                      <td>{item.actor_username || 'Former user'}</td>
                      <td>{new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.created_at))}</td>
                      <td>{item.note || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {approvalHistory.length === 0 && !historyError && <div className="bp-empty bp-empty-compact">No product approval history has been recorded for this batch.</div>}
            </div>
          </section>
        </div>
      )}
    </section>
  )
}
