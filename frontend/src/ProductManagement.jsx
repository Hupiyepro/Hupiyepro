import { useEffect, useMemo, useState } from 'react'
import {
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Check,
  CircleAlert,
  FileImage,
  FilePlus2,
  Package,
  Pencil,
  Plus,
  QrCode,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { useNotifications } from './notification-context.js'
import { productQualityOptions } from './productQuality.js'
import ProductImage from './ProductImage.jsx'
import { safeProductImageUrl } from './productImageUrls.js'

const pageDetails = {
  products: {
    title: 'Government products',
    description: 'Register, review and maintain the official product catalogue.',
  },
  addProduct: {
    title: 'Register a product',
    description: 'Create a government product record before submitting it for review.',
  },
  categories: {
    title: 'Product categories',
    description: 'Organize registered products using government-managed categories.',
  },
  manufacturers: {
    title: 'Manufacturers',
    description: 'Maintain verified manufacturer and country-of-origin records.',
  },
  importers: {
    title: 'Importers',
    description: 'Maintain organizations responsible for importing products.',
  },
  batches: {
    title: 'Product batches',
    description: 'Track batch dates, quality, inspections and package quantities.',
  },
  serials: {
    title: 'Package serial numbers',
    description: 'Review unique package serials and their QR activation status.',
  },
  qr: {
    title: 'QR management',
    description: 'Review product QR credentials, package codes and approved label sheets.',
  },
  approval: {
    title: 'Product approval',
    description: 'Review submitted records and manage government approval status.',
  },
}

const statusClass = {
  DRAFT: 'draft',
  PENDING_REVIEW: 'review',
  APPROVED: 'approved',
  REJECTED: 'rejected',
  SUSPENDED: 'suspended',
  RECALLED: 'recalled',
}

const qualityStatusOptions = [
  ['PENDING', 'Pending'],
  ['PASSED', 'Passed'],
  ['FAILED', 'Failed'],
]

const inspectionStatusOptions = [
  ['NOT_INSPECTED', 'Not inspected'],
  ['PENDING', 'Pending'],
  ['PASSED', 'Passed'],
  ['FAILED', 'Failed'],
]
const netWeightUnits = ['kg', 'g', 'mg', 'L', 'ml']

function parseNetWeight(value) {
  const match = /^\s*((?:\d+(?:\.\d+)?|\.\d+))\s*(kg|g|mg|l|ml)\s*$/i.exec(value || '')
  if (!match) return { amount: '', unit: 'kg', isStructured: false }
  const rawUnit = match[2].toLowerCase()
  return {
    amount: match[1],
    unit: rawUnit === 'l' ? 'L' : rawUnit,
    isStructured: true,
  }
}

function ProductStatus({ status }) {
  return <span className={`pm-status pm-status-${statusClass[status] ?? 'draft'}`}>{status?.replaceAll('_', ' ')}</span>
}

function Notice({ error, clear }) {
  if (!error) return null
  return (
    <div className="pm-notice" role="alert">
      <CircleAlert size={16} />
      <span>{error}</span>
      <button aria-label="Dismiss message" onClick={clear} type="button"><X size={15} /></button>
    </div>
  )
}

function ProductThumbnail({ product, apiRequest, session, setSession, large = false }) {
  const [imageState, setImageState] = useState(null)
  const externalUrl = safeProductImageUrl(product.primary_image_url)
    || safeProductImageUrl(product.secondary_image_url)

  useEffect(() => {
    let active = true
    let objectUrl
    if (externalUrl || !product.has_image || !product.image_url) return () => { active = false }

    apiRequest(product.image_url, { responseType: 'blob' }, session, setSession)
      .then(({ payload }) => {
        objectUrl = URL.createObjectURL(payload)
        if (active) setImageState({ productId: product.id, url: objectUrl, error: false })
        else URL.revokeObjectURL(objectUrl)
      })
      .catch(() => {
        if (active) setImageState({ productId: product.id, url: null, error: true })
      })
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [apiRequest, externalUrl, product.has_image, product.id, product.image_url, session, setSession])

  const currentImage = imageState?.productId === product.id ? imageState : null
  const imageFailed = imageState?.productId === product.id
    && imageState.url === externalUrl
    && imageState.error
  return (
    <span
      className={`pm-product-thumb${large ? ' pm-detail-thumb' : ''}`}
      title={currentImage?.error ? 'Product image could not be loaded' : product.has_image ? 'Product image' : 'No product image'}
    >
      {externalUrl ? (
        imageFailed
          ? <FileImage size={large ? 20 : 16} />
          : <img
              alt=""
              className="pm-product-thumb-image"
              onError={() => setImageState({ productId: product.id, url: externalUrl, error: true })}
              src={externalUrl}
            />
      ) : currentImage?.url ? (
        <img alt="" className="pm-product-thumb-image" src={currentImage.url} />
      ) : product.has_image ? <FileImage size={large ? 20 : 16} /> : <Package size={large ? 20 : 16} />}
    </span>
  )
}

function Field({ label, children, className = '' }) {
  return (
    <label className={`pm-field ${className}`}>
      <span>{label}</span>
      {children}
    </label>
  )
}

function ProductForm({ initial, categories, manufacturers, importers, busy, onCancel, onSubmit }) {
  const initialWeight = parseNetWeight(initial?.net_weight)
  const [values, setValues] = useState({
    name: initial?.name ?? '',
    brand: initial?.brand ?? '',
    category_id: initial?.category?.id ?? '',
    manufacturer_id: initial?.manufacturer?.id ?? '',
    importer_id: initial?.importer?.id ?? '',
    country_of_origin: initial?.country_of_origin ?? '',
    description: initial?.description ?? '',
    quality_information: initial?.quality_information ?? '',
    product_quality: initial?.product_quality ?? '',
    primary_image_url: initial?.primary_image_url ?? '',
    secondary_image_url: initial?.secondary_image_url ?? '',
  })
  const [netWeightAmount, setNetWeightAmount] = useState(initialWeight.amount)
  const [netWeightUnit, setNetWeightUnit] = useState(initialWeight.unit)
  const [netWeightEdited, setNetWeightEdited] = useState(false)
  const [netWeightError, setNetWeightError] = useState('')
  const [imageFile, setImageFile] = useState(null)
  const imagePreview = useMemo(
    () => imageFile ? URL.createObjectURL(imageFile) : null,
    [imageFile],
  )

  useEffect(() => () => {
    if (imagePreview) URL.revokeObjectURL(imagePreview)
  }, [imagePreview])

  function change(field, value) {
    setValues((current) => ({ ...current, [field]: value }))
  }

  const selectableCategories = categories.filter(
    (item) => item.is_active || item.id === values.category_id,
  )
  const selectableManufacturers = manufacturers.filter(
    (item) => item.is_active || item.id === values.manufacturer_id,
  )
  const selectableImporters = importers.filter(
    (item) => item.is_active || item.id === values.importer_id,
  )

  return (
    <form
      className="pm-form-grid"
      onSubmit={(event) => {
        event.preventDefault()
        const amount = netWeightAmount.trim()
        let netWeight
        if (initial && !netWeightEdited) {
          netWeight = undefined
        } else if (!amount) {
          netWeight = null
        } else if (!Number.isFinite(Number(amount)) || Number(amount) <= 0) {
          setNetWeightError('Net Weight must be a number greater than zero.')
          return
        } else {
          netWeight = `${amount} ${netWeightUnit}`
        }
        setNetWeightError('')
        onSubmit({
          ...values,
          importer_id: values.importer_id || null,
          description: values.description || null,
          quality_information: values.quality_information.trim() || null,
          product_quality: values.product_quality || null,
          primary_image_url: values.primary_image_url || null,
          secondary_image_url: values.secondary_image_url || null,
          net_weight: netWeight,
          image_file: imageFile,
        })
      }}
    >
      {initial ? (
        <div className="pm-generated-identifiers">
          <span>Generated code <strong>{initial.product_code}</strong></span>
          <span>Product serial <strong>{initial.serial_number}</strong></span>
        </div>
      ) : (
        <div className="pm-generated-identifiers">
          <span>Product code and serial are generated securely when this record is saved.</span>
        </div>
      )}
      <Field label="Product name *">
        <input maxLength={180} onChange={(event) => change('name', event.target.value)} required value={values.name} />
      </Field>
      <Field label="Brand *">
        <input maxLength={120} onChange={(event) => change('brand', event.target.value)} required value={values.brand} />
      </Field>
      <Field label="Country of origin *">
        <input maxLength={120} onChange={(event) => change('country_of_origin', event.target.value)} required value={values.country_of_origin} />
      </Field>
      <Field label="Category *">
        <select onChange={(event) => change('category_id', event.target.value)} required value={values.category_id}>
          <option value="">Select category</option>
          {selectableCategories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </Field>
      <Field label="Manufacturer *">
        <select onChange={(event) => change('manufacturer_id', event.target.value)} required value={values.manufacturer_id}>
          <option value="">Select manufacturer</option>
          {selectableManufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}{item.country ? ` — ${item.country}` : ''}</option>)}
        </select>
      </Field>
      <Field label="Importer">
        <select onChange={(event) => change('importer_id', event.target.value)} value={values.importer_id}>
          <option value="">No importer</option>
          {selectableImporters.map((item) => <option key={item.id} value={item.id}>{item.name}{item.country ? ` — ${item.country}` : ''}</option>)}
        </select>
      </Field>
      <Field className="pm-field-wide" label="Description">
        <textarea maxLength={10000} onChange={(event) => change('description', event.target.value)} rows={4} value={values.description} />
      </Field>
      <Field label="Product quality">
        <select onChange={(event) => change('product_quality', event.target.value)} value={values.product_quality}>
          <option value="">Not specified</option>
          {productQualityOptions.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
      </Field>
      <Field label="Net Weight">
        <input
          min="0"
          onChange={(event) => {
            setNetWeightAmount(event.target.value)
            setNetWeightEdited(true)
            setNetWeightError('')
          }}
          step="any"
          type="number"
          value={netWeightAmount}
        />
        {initial?.net_weight && !initialWeight.isStructured && !netWeightEdited && (
          <small className="pm-form-hint">Saved value: {initial.net_weight}. Enter a new value only to replace it.</small>
        )}
        {netWeightError && <small className="pm-form-hint" role="alert">{netWeightError}</small>}
      </Field>
      <Field label="Weight unit">
        <select
          onChange={(event) => {
            setNetWeightUnit(event.target.value)
            if (netWeightAmount.trim()) setNetWeightEdited(true)
            setNetWeightError('')
          }}
          value={netWeightUnit}
        >
          {netWeightUnits.map((unit) => <option key={unit} value={unit}>{unit}</option>)}
        </select>
      </Field>
      <Field className="pm-field-wide" label="Product quality information">
        <textarea maxLength={10000} onChange={(event) => change('quality_information', event.target.value)} rows={3} value={values.quality_information} />
        <small className="pm-form-hint">Legacy quality notes are preserved separately from the classification above. Batch quality and inspection status are recorded separately.</small>
      </Field>
      <Field className="pm-field-wide" label="Primary product image URL">
        <input
          autoComplete="url"
          maxLength={2048}
          onChange={(event) => change('primary_image_url', event.target.value)}
          placeholder="https://example.com/product.jpg"
          type="url"
          value={values.primary_image_url}
        />
        <small className="pm-form-hint">Use an HTTPS image URL ending in JPG, JPEG, PNG, WEBP, or AVIF. The URL is stored as supplied.</small>
        {safeProductImageUrl(values.primary_image_url) && (
          <ProductImage
            alt="Primary product preview"
            className="pm-image-preview"
            primaryUrl={values.primary_image_url}
          />
        )}
      </Field>
      <Field className="pm-field-wide" label="Secondary product image URL">
        <input
          autoComplete="url"
          maxLength={2048}
          onChange={(event) => change('secondary_image_url', event.target.value)}
          placeholder="https://example.com/product-detail.webp"
          type="url"
          value={values.secondary_image_url}
        />
        <small className="pm-form-hint">Optional additional product image.</small>
        {safeProductImageUrl(values.secondary_image_url) && (
          <ProductImage
            alt="Secondary product preview"
            className="pm-image-preview"
            primaryUrl={values.secondary_image_url}
          />
        )}
      </Field>
      {!initial && (
        <Field className="pm-field-wide" label="Legacy product image upload">
          <input
            accept="image/jpeg,image/png,image/webp"
            onChange={(event) => setImageFile(event.target.files?.[0] ?? null)}
            required={!values.primary_image_url}
            type="file"
          />
          <small className="pm-form-hint">Optional when a primary image URL is provided. Existing local-image uploads remain supported.</small>
          {imagePreview && <img alt="Selected product preview" className="pm-image-preview" src={imagePreview} />}
        </Field>
      )}
      {(categories.length === 0 || manufacturers.length === 0) && (
        <p className="pm-form-hint pm-field-wide">
          Add at least one active category and manufacturer before registering a product.
        </p>
      )}
      <div className="pm-form-actions pm-field-wide">
        {onCancel && <button className="pm-button pm-button-secondary" onClick={onCancel} type="button">Cancel</button>}
        <button className="pm-button pm-button-primary" disabled={busy || categories.length === 0 || manufacturers.length === 0} type="submit">
          <Check size={16} /> {busy ? 'Saving…' : initial ? 'Save changes' : 'Save & generate QR'}
        </button>
      </div>
    </form>
  )
}

function OrganizationForm({ kind, initial, busy, onSubmit }) {
  const [name, setName] = useState(initial?.name ?? '')
  const [country, setCountry] = useState(initial?.country ?? '')
  return (
    <form
      className="pm-inline-form"
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit({
          name,
          country: country || null,
          ...(initial ? { is_active: initial.is_active } : {}),
        })
      }}
    >
      <Field label={`${kind} name *`}>
        <input maxLength={180} onChange={(event) => setName(event.target.value)} required value={name} />
      </Field>
      <Field label="Country">
        <input maxLength={120} onChange={(event) => setCountry(event.target.value)} value={country} />
      </Field>
      <button className="pm-button pm-button-primary" disabled={busy} type="submit">
        {busy ? 'Saving…' : initial ? 'Save changes' : `Add ${kind.toLowerCase()}`}
      </button>
    </form>
  )
}

function ApprovalActions({ product, busy, onAction }) {
  const actions = product.approval_status === 'DRAFT' || product.approval_status === 'REJECTED'
    ? [['SUBMIT', 'Submit for review']]
    : product.approval_status === 'PENDING_REVIEW'
      ? [['APPROVE', 'Approve'], ['REJECT', 'Reject']]
      : product.approval_status === 'APPROVED'
        ? [['SUSPEND', 'Suspend'], ['RECALL', 'Recall']]
        : product.approval_status === 'SUSPENDED'
          ? [['RECALL', 'Recall']]
          : []
  return actions.length > 0 ? (
    <div className="pm-action-row">
      {actions.map(([action, label]) => (
        <button
          className={`pm-button ${action === 'APPROVE' ? 'pm-button-primary' : 'pm-button-secondary'}`}
          disabled={busy}
          key={action}
          onClick={() => onAction(product, action)}
          type="button"
        >
          {action === 'APPROVE' ? <BadgeCheck size={15} /> : null}{label}
        </button>
      ))}
    </div>
  ) : <span className="pm-muted">No workflow actions available</span>
}

export default function ProductManagement({
  page,
  apiRequest,
  session,
  setSession,
  onPageChange,
  onDashboardRefresh,
  onLogout,
  topbarSearch,
}) {
  const notifications = useNotifications()
  const [products, setProducts] = useState([])
  const [productOptions, setProductOptions] = useState([])
  const [categories, setCategories] = useState([])
  const [manufacturers, setManufacturers] = useState([])
  const [importers, setImporters] = useState([])
  const [batches, setBatches] = useState([])
  const [serials, setSerials] = useState([])
  const [qrFrom, setQrFrom] = useState('')
  const [qrTo, setQrTo] = useState('')
  const [qrCategory, setQrCategory] = useState('')
  const [qrManufacturer, setQrManufacturer] = useState('')
  const [selectedQrIds, setSelectedQrIds] = useState([])
  const [selectedProduct, setSelectedProduct] = useState(null)
  const [editingProduct, setEditingProduct] = useState(null)
  const [editingOrganization, setEditingOrganization] = useState(null)
  const [editingCategory, setEditingCategory] = useState(null)
  const [productsPage, setProductsPage] = useState(1)
  const [productsTotal, setProductsTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [filterCategory, setFilterCategory] = useState('')
  const [filterManufacturer, setFilterManufacturer] = useState('')
  const [filterBrand, setFilterBrand] = useState('')
  const [filterStatus, setFilterStatus] = useState('')
  const [searchState, setSearchState] = useState(() => ({
    topbarValue: topbarSearch,
    value: topbarSearch,
  }))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [reload, setReload] = useState(0)
  const [batchProduct, setBatchProduct] = useState('')
  const [uploadingImage, setUploadingImage] = useState(false)
  const pageInfo = pageDetails[page] ?? pageDetails.products
  const pageCount = Math.max(1, Math.ceil(productsTotal / 20))

  if (searchState.topbarValue !== topbarSearch) {
    setSearchState({ topbarValue: topbarSearch, value: topbarSearch })
  }
  const search = searchState.value

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      try {
        const [categoryResult, manufacturerResult, importerResult] = await Promise.all([
          apiRequest('/admin/products/categories?include_inactive=true', {}, session, setSession),
          apiRequest('/admin/products/manufacturers?include_inactive=true', {}, session, setSession),
          apiRequest('/admin/products/importers?include_inactive=true', {}, session, setSession),
        ])
        if (!active) return
        setCategories(categoryResult.payload)
        setManufacturers(manufacturerResult.payload)
        setImporters(importerResult.payload)

        if (['products', 'addProduct', 'approval', 'qr'].includes(page)) {
          const query = new URLSearchParams({ page: String(productsPage), page_size: '20' })
          if (search.trim()) query.set('search', search.trim())
          if (filterCategory) query.set('category_id', filterCategory)
          if (filterManufacturer) query.set('manufacturer_id', filterManufacturer)
          if (filterBrand.trim()) query.set('brand', filterBrand.trim())
          if (filterStatus) query.set('status', filterStatus)
          const result = await apiRequest(`/admin/products?${query}`, {}, session, setSession)
          if (active) {
            setProducts(result.payload.items)
            setProductsTotal(result.payload.total)
          }
        } else {
          setProducts([])
          setProductsTotal(0)
        }

        if (page === 'batches') {
          const [batchResult, firstProductsPage] = await Promise.all([
            apiRequest('/admin/products/batches', {}, session, setSession),
            apiRequest('/admin/products?page=1&page_size=100&is_active=true', {}, session, setSession),
          ])
          const options = [...firstProductsPage.payload.items]
          const pageCount = Math.ceil(firstProductsPage.payload.total / firstProductsPage.payload.page_size)
          for (let productPage = 2; productPage <= pageCount; productPage += 1) {
            const result = await apiRequest(
              `/admin/products?page=${productPage}&page_size=100&is_active=true`,
              {},
              session,
              setSession,
            )
            options.push(...result.payload.items)
          }
          if (active) {
            setBatches(batchResult.payload)
            setProductOptions(options)
          }
        } else if (page === 'serials') {
          const [serialResult, batchResult] = await Promise.all([
            apiRequest('/admin/serials?page_size=200', {}, session, setSession),
            apiRequest('/admin/products/batches', {}, session, setSession),
          ])
          if (active) {
            setSerials(serialResult.payload.map((item) => ({ ...item, qr_type: 'PACKAGE' })))
            setBatches(batchResult.payload)
          }
        } else if (page === 'qr') {
          const first = await apiRequest('/admin/serials?page=1&page_size=200', {}, session, setSession)
          const all = [...first.payload]
          for (let current = 2; current <= Math.ceil(first.total / 200); current += 1) {
            const result = await apiRequest(`/admin/serials?page=${current}&page_size=200`, {}, session, setSession)
            all.push(...result.payload)
          }
          if (active) {
            setSerials(all.map((item) => ({ ...item, qr_type: 'PACKAGE' })))
            setSelectedQrIds([])
          }
        }
      } catch (requestError) {
        if (active) setError(requestError.message)
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => { active = false }
  }, [
    page,
    reload,
    productsPage,
    search,
    filterCategory,
    filterManufacturer,
    filterBrand,
    filterStatus,
    apiRequest,
    session,
    setSession,
    qrFrom,
    qrTo,
    qrCategory,
    qrManufacturer,
  ])

  const organizations = page === 'manufacturers' ? manufacturers : importers
  const visibleProducts = products
  const p10Batches = batches.filter((batch) => batch.batch_code === 'P10')
  const p10Summary = {
    totalProducts: new Set(p10Batches.map((batch) => batch.product_id)).size,
    assignedSerials: p10Batches.reduce((total, batch) => total + batch.serial_count, 0),
    missingSerials: Math.max(
      0,
      p10Batches.reduce((total, batch) => total + batch.quantity, 0)
        - p10Batches.reduce((total, batch) => total + batch.serial_count, 0),
    ),
  }

  async function submitProduct(values) {
    setBusy(true)
    setError('')
    const wasEditing = Boolean(editingProduct)
    try {
      const { image_file: imageFile, ...productValues } = values
      let body
      if (editingProduct) {
        body = JSON.stringify(productValues)
      } else {
        if (!(imageFile instanceof File) && !productValues.primary_image_url) {
          throw new Error('A primary image URL or local product image is required.')
        }
        body = new FormData()
        Object.entries(productValues).forEach(([key, value]) => {
          if (value !== null && value !== undefined && value !== '') {
            body.append(key, String(value))
          }
        })
        if (imageFile instanceof File && !productValues.primary_image_url) {
          body.append('file', imageFile)
        }
      }
      const result = await apiRequest(
        editingProduct ? `/admin/products/${editingProduct.id}` : '/admin/products',
        { method: editingProduct ? 'PATCH' : 'POST', body },
        session,
        setSession,
      )
      setSelectedProduct(result.payload)
      setEditingProduct(null)
      onPageChange('products')
      setReload((current) => current + 1)
      notifications.success(
        wasEditing ? 'Product updated successfully!' : 'Product created successfully!',
        wasEditing ? 'Your product changes have been saved.' : 'The product has been created as a draft.',
      )
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('Saved successfully', 'The record was saved, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error(
        wasEditing ? 'Failed to update product' : 'Failed to create product',
        requestError.message || 'Please check the required fields and try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function fetchProductDetails(product) {
    const response = await apiRequest(`/admin/products/${product.id}`, {}, session, setSession)
    return response.payload
  }

  async function openDetails(product) {
    setError('')
    try {
      setSelectedProduct(await fetchProductDetails(product))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function openProductEditor(product) {
    setError('')
    try {
      setEditingProduct(await fetchProductDetails(product))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function changeApproval(product, action) {
    const note = action === 'REJECT'
      ? window.prompt('Enter the reason for rejecting this product:')
      : action === 'APPROVE' || action === 'SUBMIT'
        ? undefined
        : window.prompt(`Optional note for ${action.toLowerCase()}:`)
    if (note === null) return
    if (action === 'REJECT' && !note.trim()) {
      setError('A rejection reason is required.')
      notifications.error('Unable to reject product', 'A rejection reason is required.')
      return
    }
    if (!window.confirm(`${action === 'SUBMIT' ? 'Submit' : action.charAt(0) + action.slice(1).toLowerCase()} ${product.name} (${product.approval_status.replaceAll('_', ' ')})?`)) return
    setBusy(true)
    setError('')
    try {
      const response = await apiRequest(
        `/admin/products/${product.id}/approval`,
        { method: 'POST', body: JSON.stringify({ action, note: note || null }) },
        session,
        setSession,
      )
      if (selectedProduct?.id === product.id) setSelectedProduct(response.payload)
      setReload((current) => current + 1)
      notifications.success(
        action === 'APPROVE'
          ? 'Product approved successfully!'
          : action === 'REJECT'
            ? 'Product rejected successfully!'
            : 'Product status updated successfully!',
        'The approval status and related records were updated.',
      )
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('Status saved', 'The product status changed, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to update approval', requestError.message || 'Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function archiveProduct(product) {
    if (!window.confirm(`Deactivate ${product.name}? Existing records are retained.`)) return
    try {
      await apiRequest(`/admin/products/${product.id}/archive`, { method: 'POST' }, session, setSession)
      setReload((current) => current + 1)
      notifications.success('Product deactivated successfully!', 'The existing product record was retained.')
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('Product saved', 'The product was deactivated, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to deactivate product', requestError.message || 'Please try again.')
    }
  }

  async function uploadImage(product, file) {
    if (!file) return
    const body = new FormData()
    body.append('file', file)
    setUploadingImage(true)
    setError('')
    try {
      const response = await apiRequest(
        `/admin/products/${product.id}/image`,
        { method: 'POST', body },
        session,
        setSession,
      )
      setSelectedProduct(response.payload)
      setReload((current) => current + 1)
      notifications.success('Product image uploaded successfully!', 'The product image has been saved.')
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to upload product image', requestError.message || 'Please try again.')
    } finally {
      setUploadingImage(false)
    }
  }

  async function removeImage(product) {
    if (!window.confirm(`Remove the product image for ${product.name}?`)) return
    setUploadingImage(true)
    setError('')
    try {
      await apiRequest(
        `/admin/products/${product.id}/image`,
        { method: 'DELETE' },
        session,
        setSession,
      )
      setSelectedProduct((current) => current?.id === product.id
        ? {
            ...current,
            has_image: Boolean(current.primary_image_url || current.secondary_image_url),
            image_url: null,
          }
        : current)
      setReload((current) => current + 1)
      notifications.success('Product image removed', 'Other products sharing this image remain unchanged.')
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to remove product image', requestError.message || 'Please try again.')
    } finally {
      setUploadingImage(false)
    }
  }

  async function createCategory(event) {
    event.preventDefault()
    if (busy) return
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const categoryId = editingCategory?.id
    setBusy(true)
    setError('')
    try {
      await apiRequest(
        `/admin/products/categories${categoryId ? `/${categoryId}` : ''}`,
        {
          method: categoryId ? 'PATCH' : 'POST',
          body: JSON.stringify({
            name: form.get('name'),
            parent_id: form.get('parent_id') || null,
          }),
        },
        session,
        setSession,
      )
      formElement.reset()
      setEditingCategory(null)
      setReload((current) => current + 1)
      notifications.success(
        categoryId ? 'Category updated successfully!' : 'Category created successfully!',
        categoryId ? 'The category changes have been saved.' : 'The category is now available for product records.',
      )
    } catch (requestError) {
      setError(requestError.message)
      notifications.error(
        categoryId ? 'Failed to update category' : 'Failed to create category',
        requestError.message || 'Please check the required fields and try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function archiveCategory(category) {
    try {
      await apiRequest(
        `/admin/products/categories/${category.id}/archive`,
        { method: 'POST' },
        session,
        setSession,
      )
      setReload((current) => current + 1)
      notifications.success('Category archived successfully!', 'The category remains in existing records.')
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to archive category', requestError.message || 'Please try again.')
    }
  }

  async function saveOrganization(values) {
    const endpoint = page === 'manufacturers' ? 'manufacturers' : 'importers'
    const id = editingOrganization?.id
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await apiRequest(
        `/admin/products/${endpoint}${id ? `/${id}` : ''}`,
        { method: id ? 'PATCH' : 'POST', body: JSON.stringify(values) },
        session,
        setSession,
      )
      setEditingOrganization(null)
      setReload((current) => current + 1)
      notifications.success(
        id ? 'Organization updated successfully!' : 'Organization created successfully!',
        id ? 'The organization changes have been saved.' : 'The organization is now available for product records.',
      )
    } catch (requestError) {
      setError(requestError.message)
      notifications.error(
        id ? 'Failed to update organization' : 'Failed to create organization',
        requestError.message || 'Please check the required fields and try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function createBatch(event) {
    event.preventDefault()
    if (busy) return
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const quantity = Number(form.get('quantity'))
    const payload = {
      batch_code: form.get('batch_code'),
      manufacture_date: form.get('manufacture_date') || null,
      expiry_date: form.get('expiry_date') || null,
      quantity,
      quality_status: form.get('quality_status'),
      inspection_status: form.get('inspection_status'),
    }
    setBusy(true)
    setError('')
    try {
      await apiRequest(
        `/admin/products/${batchProduct}/batches`,
        { method: 'POST', body: JSON.stringify(payload) },
        session,
        setSession,
      )
      formElement.reset()
      setBatchProduct('')
      setReload((current) => current + 1)
      notifications.success('Batch created successfully!', 'The batch and its initial records have been saved.')
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('Batch saved', 'The batch was created, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to create batch', requestError.message || 'Please check the required fields and try again.')
    } finally {
      setBusy(false)
    }
  }

  async function updateBatch(batchId, field, value) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await apiRequest(
        `/admin/products/batches/${batchId}`,
        { method: 'PATCH', body: JSON.stringify({ [field]: value }) },
        session,
        setSession,
      )
      setReload((current) => current + 1)
      notifications.success('Batch updated successfully!', 'The batch changes have been saved.')
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('Batch saved', 'The batch changed, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to update batch', requestError.message || 'Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function revokeSerial(serial) {
    if (!window.confirm(`Revoke the QR credential for serial ${serial.serial_number}? This cannot be undone.`)) return
    const reason = window.prompt('Reason for revoking this QR credential:')
    if (reason === null) return
    if (!reason.trim()) {
      setError('A revocation reason is required.')
      notifications.error('Unable to revoke serial', 'A revocation reason is required.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await apiRequest(
        `/admin/serials/${serial.id}/revoke`,
        { method: 'POST', body: JSON.stringify({ reason: reason.trim() }) },
        session,
        setSession,
      )
      setReload((current) => current + 1)
      notifications.success('Serial QR revoked successfully!', 'The serial credential is no longer active.')
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('Serial revoked', 'The QR credential was revoked, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to revoke serial QR', requestError.message || 'Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function revokeProductQr(product) {
    if (!window.confirm(`Revoke the product QR for ${product.serial_number}? This cannot be undone.`)) return
    const reason = window.prompt('Reason for revoking this QR credential:')
    if (reason === null) return
    if (!reason.trim()) {
      setError('A revocation reason is required.')
      notifications.error('Unable to revoke QR', 'A revocation reason is required.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const response = await apiRequest(
        `/admin/products/${product.product_id || product.id}/qr/revoke`,
        { method: 'POST', body: JSON.stringify({ reason: reason.trim() }) },
        session,
        setSession,
      )
      setSelectedProduct(response.payload)
      setReload((current) => current + 1)
      notifications.success('Product QR revoked successfully!', 'The product QR credential is no longer active.')
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('QR revoked', 'The QR credential was revoked, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to revoke product QR', requestError.message || 'Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function generateProductQr(product) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const response = await apiRequest(
        `/admin/products/${product.id}/qr`,
        { method: 'POST' },
        session,
        setSession,
      )
      setSelectedProduct(response.payload)
      setReload((current) => current + 1)
      notifications.success('QR generated successfully!', 'The product QR credential is ready.')
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('QR generated', 'The QR credential was created, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to generate QR', requestError.message || 'Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function generateMissingSerials(batch) {
    const missing = Math.max(0, batch.quantity - batch.serial_count)
    if (!missing || !window.confirm(`Generate the ${missing} missing package serial${missing === 1 ? '' : 's'} for ${batch.batch_code}? Existing serials will be preserved.`)) return
    setBusy(true)
    setError('')
    try {
      await apiRequest(
        `/admin/products/batches/${batch.id}/serials/generate-missing`,
        { method: 'POST' },
        session,
        setSession,
      )
      setReload((current) => current + 1)
      notifications.success('Missing serials generated successfully!', 'Existing serial numbers were preserved.')
      try {
        await onDashboardRefresh()
      } catch {
        notifications.warning('Serials generated', 'Missing serials were created, but dashboard counts could not refresh.')
      }
    } catch (requestError) {
      setError(requestError.message)
      notifications.error('Failed to generate serial numbers', requestError.message || 'Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function downloadFile(path, filename) {
    try {
      const response = await apiRequest(path, { responseType: 'blob' }, session, setSession)
      const link = document.createElement('a')
      link.href = URL.createObjectURL(response.payload)
      link.download = filename
      link.click()
      URL.revokeObjectURL(link.href)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function exportQrLabels(selectedOnly = false, mode = 'download') {
    const params = new URLSearchParams()
    if (qrFrom) params.set('start_date', qrFrom)
    if (qrTo) params.set('end_date', qrTo)
    if (qrCategory) params.set('category_id', qrCategory)
    if (qrManufacturer) params.set('manufacturer_id', qrManufacturer)
    if (selectedOnly) selectedQrIds.forEach((id) => params.append('serial_ids', id))
    try {
      const { payload } = await apiRequest(`/admin/qr-labels.pdf?${params}`, { responseType: 'blob' }, session, setSession)
      const url = URL.createObjectURL(payload)
      if (mode === 'preview') window.open(url, '_blank', 'noopener,noreferrer')
      else if (mode === 'print') {
        const frame = document.createElement('iframe')
        frame.style.display = 'none'
        frame.src = url
        frame.onload = () => frame.contentWindow?.print()
        document.body.appendChild(frame)
        window.setTimeout(() => { frame.remove(); URL.revokeObjectURL(url) }, 60000)
      } else {
        const link = document.createElement('a')
        link.href = url
        link.download = 'hubiye-qr-labels.pdf'
        link.click()
        window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      }
    } catch (requestError) {
      notifications.error('QR PDF export failed', requestError.message || 'No labels matched these filters.')
    }
  }

  const activeProducts = (page === 'batches' ? productOptions : products).filter((product) => product.is_active)

  return (
    <section className="pm-shell">
      <header className="pm-page-header">
        <div>
          <div className="pm-breadcrumb"><span>GOVERNMENT PORTAL</span><ArrowRight size={12} /> <span>PRODUCTS</span></div>
          <h1>{pageInfo.title}</h1>
          <p>{pageInfo.description}</p>
        </div>
        <div className="pm-header-actions">
          {page !== 'addProduct' && page !== 'categories' && page !== 'manufacturers' && page !== 'importers' && (
            <button className="pm-button pm-button-primary" onClick={() => onPageChange('addProduct')} type="button">
              <Plus size={16} /> Add product
            </button>
          )}
          {page === 'addProduct' && (
            <button className="pm-button pm-button-secondary" onClick={() => onPageChange('products')} type="button">
              <ArrowLeft size={15} /> Back to products
            </button>
          )}
        </div>
      </header>

      <Notice clear={() => setError('')} error={error} />

      {page === 'addProduct' && (
        <article className="pm-card pm-form-card">
          <div className="pm-card-heading">
            <span className="pm-card-icon"><FilePlus2 size={18} /></span>
            <div><h2>Product information</h2><p>New records are saved as drafts and are not publicly visible.</p></div>
          </div>
          <ProductForm
            busy={busy}
            categories={categories.filter((item) => item.is_active)}
            importers={importers.filter((item) => item.is_active)}
            manufacturers={manufacturers.filter((item) => item.is_active)}
            onSubmit={submitProduct}
          />
        </article>
      )}

      {(page === 'products' || page === 'approval' || page === 'qr') && (
        <>
          <article className="pm-card pm-product-list">
            <div className="pm-toolbar">
              <label className="pm-search">
                <Search size={16} />
                <input aria-label="Search products" onChange={(event) => { setProductsPage(1); setSearchState({ topbarValue: topbarSearch, value: event.target.value }) }} placeholder="Search name, code or brand…" value={search} />
              </label>
              <input aria-label="Filter by brand" className="pm-brand-filter" onChange={(event) => { setProductsPage(1); setFilterBrand(event.target.value) }} placeholder="Brand" value={filterBrand} />
              <select aria-label="Filter by category" onChange={(event) => { setProductsPage(1); setFilterCategory(event.target.value) }} value={filterCategory}>
                <option value="">All categories</option>
                {categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
              <select aria-label="Filter by manufacturer" onChange={(event) => { setProductsPage(1); setFilterManufacturer(event.target.value) }} value={filterManufacturer}>
                <option value="">All manufacturers</option>
                {manufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
              <select aria-label="Filter by approval status" onChange={(event) => { setProductsPage(1); setFilterStatus(event.target.value) }} value={filterStatus}>
                <option value="">All statuses</option>
                {Object.keys(statusClass).map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
              </select>
            </div>
            <div className="pm-table-wrap">
              <table className="pm-table">
                <thead><tr>
                  <th>PRODUCT</th><th>CATEGORY</th><th>MANUFACTURER</th>
                  {page === 'qr' ? <><th>BATCH / SERIAL</th><th>APPROVAL</th><th>QR STATUS</th><th>QR CREATED</th></> : page === 'approval' ? <><th>STATUS</th><th>BATCHES</th><th>QR STATUS</th><th>REGISTERED</th></> : <><th>STATUS</th><th>BATCHES</th><th>RECORD</th></>}
                  <th />
                </tr></thead>
                <tbody>
                  {visibleProducts.map((product) => (
                    <tr key={product.id}>
                      <td>
                        <button className="pm-product-cell" onClick={() => openDetails(product)} type="button">
                          <ProductThumbnail apiRequest={apiRequest} product={product} session={session} setSession={setSession} />
                          <span><strong>{product.name}</strong><small>{product.product_code} · {product.serial_number} · {product.brand || 'Brand not set'}</small></span>
                        </button>
                      </td>
                      <td>{product.category.name}</td>
                      <td>{product.manufacturer.name}</td>
                      {page === 'qr' ? (
                        <>
                          <td>{product.latest_batch_code || 'No batch'}<small className="pm-cell-subtitle">{product.serial_number}</small></td>
                          <td><ProductStatus status={product.approval_status} /></td>
                          <td>
                            <span className={`pm-active-state ${product.qr_active ? 'is-active' : ''}`}>
                              {product.qr_revoked_at ? 'Revoked' : product.qr_active ? 'Active' : product.qr_generated ? product.is_active ? 'Awaiting approval' : 'Inactive · archived' : 'Not generated'}
                            </span>
                            {product.qr_revocation_reason && <small className="pm-cell-subtitle">{product.qr_revocation_reason}</small>}
                          </td>
                          <td>{product.qr_created_at ? new Date(product.qr_created_at).toLocaleDateString() : '—'}</td>
                          <td>
                            <div className="pm-action-row">
                              {!product.qr_generated && <button className="pm-button pm-button-small pm-button-secondary" disabled={busy} onClick={() => generateProductQr(product)} type="button"><QrCode size={14} /> Generate QR</button>}
                              {product.qr_active && product.qr_download_url && <button className="pm-button pm-button-small pm-button-secondary" onClick={() => downloadFile(product.qr_download_url, `${product.serial_number}.png`)} type="button"><ArrowDownToLine size={14} /> Download</button>}
                              {product.qr_active && <button className="pm-button pm-button-small pm-button-secondary" disabled={busy} onClick={() => revokeProductQr({ ...product, product_id: product.id })} type="button">Revoke</button>}
                              {product.approval_status === 'APPROVED' && product.qr_active && <button className="pm-button pm-button-small pm-button-secondary" onClick={() => downloadFile(`/api/v1/admin/products/${product.id}/qr-labels.pdf`, `${product.product_code}-qr-labels.pdf`)} type="button">Print labels</button>}
                            </div>
                          </td>
                        </>
                      ) : page === 'approval' ? (
                        <>
                          <td><ProductStatus status={product.approval_status} /></td>
                          <td>{product.batch_count}{product.latest_batch_code && <small className="pm-cell-subtitle">{product.latest_batch_code}</small>}</td>
                          <td><span className={`pm-active-state ${product.qr_active ? 'is-active' : ''}`}>{product.qr_revoked_at ? 'Revoked' : product.qr_active ? 'Active' : product.qr_generated ? 'Generated · inactive' : 'Missing'}</span></td>
                          <td>{new Date(product.created_at).toLocaleDateString()}</td>
                          <td>
                            <div className="pm-approval-row-actions">
                              <ApprovalActions busy={busy} onAction={changeApproval} product={product} />
                              <button aria-label={`View ${product.name}`} className="pm-icon-action" onClick={() => openDetails(product)} title="View details and history" type="button"><Search size={15} /></button>
                            </div>
                          </td>
                        </>
                      ) : (
                        <>
                          <td><ProductStatus status={product.approval_status} /></td>
                          <td>{product.batch_count}</td>
                          <td><span className={`pm-active-state ${product.is_active ? 'is-active' : ''}`}>{product.is_active ? 'Active' : 'Archived'}</span></td>
                          <td>
                            <div className="pm-row-actions">
                              <button aria-label={`View ${product.name}`} onClick={() => openDetails(product)} title="View details" type="button"><Search size={15} /></button>
                              <button aria-label={`Edit ${product.name}`} onClick={() => openProductEditor(product)} title="Edit product" type="button"><Pencil size={15} /></button>
                              {product.is_active && <button aria-label={`Archive ${product.name}`} onClick={() => archiveProduct(product)} title="Deactivate product" type="button"><Trash2 size={15} /></button>}
                            </div>
                          </td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
              {loading ? <div className="pm-empty"><strong>Loading products…</strong></div> : visibleProducts.length === 0 && (
                <div className="pm-empty"><span><Package size={21} /></span><strong>{page === 'approval' ? 'No matching products to review' : page === 'qr' ? 'No matching products' : 'No products found'}</strong><p>{page === 'approval' ? 'Draft, submitted, approved, rejected, suspended and recalled products are listed here. Use the filters to narrow the results.' : 'Product records come from the government database. Register a product to get started.'}</p>{page !== 'approval' && page !== 'qr' && <button className="pm-button pm-button-primary" onClick={() => onPageChange('addProduct')} type="button"><Plus size={15} /> Register product</button>}</div>
              )}
            </div>
            {productsTotal > 20 && (
              <div className="pm-pagination">
                <span>{productsTotal} products</span>
                <div>
                  <button disabled={productsPage <= 1} onClick={() => setProductsPage((current) => current - 1)} type="button">Previous</button>
                  <span>{productsPage} / {pageCount}</span>
                  <button disabled={productsPage >= pageCount} onClick={() => setProductsPage((current) => current + 1)} type="button">Next</button>
                </div>
              </div>
            )}
          </article>
          {page === 'approval' && visibleProducts.length > 0 && (
            <p className="pm-approval-hint"><ShieldCheck size={15} /> Approval and QR activation are recorded in the product audit history.</p>
          )}
        </>
      )}

      {page === 'categories' && (
        <>
          <article className="pm-card pm-form-card pm-compact-form">
            <div className="pm-card-heading"><span className="pm-card-icon">{editingCategory ? <Pencil size={18} /> : <Plus size={18} />}</span><div><h2>{editingCategory ? 'Edit category' : 'Add category'}</h2><p>Category names are unique. In-use categories cannot be archived.</p></div></div>
            <form className="pm-inline-form" onSubmit={createCategory}>
              <Field label="Category name *"><input defaultValue={editingCategory?.name ?? ''} maxLength={120} name="name" required /></Field>
              <input defaultValue={editingCategory?.parent_id ?? ''} name="parent_id" type="hidden" />
              <button className="pm-button pm-button-primary" disabled={busy} type="submit">{busy ? 'Saving…' : editingCategory ? <><Check size={15} /> Save category</> : <><Plus size={15} /> Add category</>}</button>
              {editingCategory && <button className="pm-button pm-button-secondary" onClick={() => setEditingCategory(null)} type="button">Cancel</button>}
            </form>
          </article>
          <article className="pm-card pm-table-wrap">
            <table className="pm-table">
              <thead><tr><th>CATEGORY</th><th>PRODUCTS</th><th>STATUS</th><th /></tr></thead>
              <tbody>
                {categories.map((category) => (
                  <tr key={category.id}>
                    <td><strong>{category.name}</strong></td>
                    <td>{products.find((item) => item.category.id === category.id)?.batch_count ?? '—'}</td>
                    <td><span className={`pm-active-state ${category.is_active ? 'is-active' : ''}`}>{category.is_active ? 'Active' : 'Archived'}</span></td>
                    <td>
                      <div className="pm-row-actions">
                        <button aria-label={`Edit ${category.name}`} onClick={() => setEditingCategory(category)} title="Edit category" type="button"><Pencil size={15} /></button>
                        {category.is_active && <button aria-label={`Archive ${category.name}`} onClick={() => archiveCategory(category)} title="Archive category" type="button"><Trash2 size={15} /></button>}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {categories.length === 0 && <div className="pm-empty"><span><Package size={21} /></span><strong>No categories yet</strong><p>Add categories for government product registration.</p></div>}
          </article>
        </>
      )}

      {(page === 'manufacturers' || page === 'importers') && (
        <>
          <article className="pm-card pm-form-card pm-compact-form">
            <div className="pm-card-heading"><span className="pm-card-icon"><Plus size={18} /></span><div><h2>Add {page === 'manufacturers' ? 'manufacturer' : 'importer'}</h2><p>Organization records are kept for future registrations and audit history.</p></div></div>
            <OrganizationForm kind={page === 'manufacturers' ? 'Manufacturer' : 'Importer'} busy={busy} onSubmit={saveOrganization} />
          </article>
          <article className="pm-card pm-table-wrap">
            <table className="pm-table">
              <thead><tr><th>ORGANIZATION</th><th>COUNTRY</th><th>STATUS</th><th /></tr></thead>
              <tbody>
                {organizations.map((organization) => (
                  <tr key={organization.id}>
                    <td><strong>{organization.name}</strong></td>
                    <td>{organization.country || '—'}</td>
                    <td><span className={`pm-active-state ${organization.is_active ? 'is-active' : ''}`}>{organization.is_active ? 'Active' : 'Archived'}</span></td>
                    <td><button className="pm-icon-action" onClick={() => setEditingOrganization(organization)} title="Edit organization" type="button"><Pencil size={15} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {organizations.length === 0 && <div className="pm-empty"><span><Package size={21} /></span><strong>No organizations yet</strong><p>Organization records are loaded from the database.</p></div>}
          </article>
        </>
      )}

      {page === 'batches' && (
        <>
          <article className="pm-card pm-form-card">
            <div className="pm-card-heading"><span className="pm-card-icon"><Package size={18} /></span><div><h2>Create a product batch</h2><p>Each package receives its own unique serial and inactive QR credential until approval.</p></div></div>
            {activeProducts.length === 0 ? (
              <div className="pm-empty pm-empty-compact"><strong>No active products</strong><p>Register a product before adding batches.</p><button className="pm-button pm-button-primary" onClick={() => onPageChange('addProduct')} type="button"><Plus size={15} /> Add product</button></div>
            ) : (
              <form className="pm-form-grid" onSubmit={createBatch}>
                <Field className="pm-field-wide" label="Product *">
                  <select onChange={(event) => setBatchProduct(event.target.value)} required value={batchProduct}>
                    <option value="">Select product</option>
                    {activeProducts.map((product) => <option key={product.id} value={product.id}>{product.product_code} · {product.name}</option>)}
                  </select>
                </Field>
                <Field label="Batch number *"><input maxLength={100} name="batch_code" required /></Field>
                <Field label="Package quantity *"><input max={1000} min={1} name="quantity" required type="number" /></Field>
                <Field label="Manufacturing date"><input name="manufacture_date" type="date" /></Field>
                <Field label="Expiry date"><input name="expiry_date" type="date" /></Field>
                <Field label="Quality status"><select defaultValue="PENDING" name="quality_status">{qualityStatusOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></Field>
                <Field label="Inspection status"><select defaultValue="NOT_INSPECTED" name="inspection_status">{inspectionStatusOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></Field>
                <div className="pm-form-actions pm-field-wide"><button className="pm-button pm-button-primary" disabled={busy || !batchProduct} type="submit"><Plus size={16} /> {busy ? 'Creating…' : 'Create batch and package serials'}</button></div>
              </form>
            )}
          </article>
          <article className="pm-card pm-table-wrap">
            <table className="pm-table">
              <thead><tr><th>PRODUCT / MANUFACTURER</th><th>BATCH</th><th>DATES</th><th>PACKAGES</th><th>SERIAL STATUS</th><th>QUALITY</th><th>INSPECTION</th></tr></thead>
              <tbody>
                {batches.map((batch) => {
                  const missing = Math.max(0, batch.quantity - batch.serial_count)
                  return (
                  <tr key={batch.id}>
                    <td><strong>{batch.product_name}</strong><small className="pm-cell-subtitle">{batch.manufacturer_name}</small></td>
                    <td><strong>{batch.batch_code}</strong><small className="pm-cell-subtitle">Registered {new Date(batch.created_at).toLocaleDateString()}</small></td>
                    <td>{batch.manufacture_date || '—'} → {batch.expiry_date || '—'}</td>
                    <td>{batch.quantity} packages<small className="pm-cell-subtitle">{batch.serial_count} package serials</small></td>
                    <td>
                      <span className={`pm-active-state ${missing === 0 && batch.serial_count === batch.quantity ? 'is-active' : ''}`}>{missing > 0 ? `Open · ${missing} missing` : batch.serial_count > batch.quantity ? 'Over-assigned' : 'Completed'}</span>
                      {missing > 0 && <button className="pm-button pm-button-small pm-button-secondary pm-generate-serials" disabled={busy} onClick={() => generateMissingSerials(batch)} type="button">Generate missing</button>}
                    </td>
                    <td><select aria-label={`Quality status for ${batch.batch_code}`} className="pm-inline-select" onChange={(event) => updateBatch(batch.id, 'quality_status', event.target.value)} value={batch.quality_status}>{qualityStatusOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></td>
                    <td><select aria-label={`Inspection status for ${batch.batch_code}`} className="pm-inline-select" onChange={(event) => updateBatch(batch.id, 'inspection_status', event.target.value)} value={batch.inspection_status}>{inspectionStatusOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></td>
                  </tr>
                  )
                })}
              </tbody>
            </table>
            {batches.length === 0 && <div className="pm-empty"><span><Package size={21} /></span><strong>No batches yet</strong><p>Batch and package records will appear here after they are created.</p></div>}
          </article>
        </>
      )}

      {page === 'qr' && (
        <article className="pm-card pm-table-wrap">
          <div className="pm-card-heading pm-card-heading-compact"><span className="pm-card-icon"><QrCode size={18} /></span><div><h2>Package QR credentials</h2><p>Package serial QR codes remain inactive until their product is approved.</p></div></div>
          <div className="pm-qr-export-tools">
            <label>Start date <input type="date" value={qrFrom} onChange={(event) => setQrFrom(event.target.value)} /></label>
            <label>End date <input type="date" value={qrTo} onChange={(event) => setQrTo(event.target.value)} /></label>
            <label>Category <select value={qrCategory} onChange={(event) => setQrCategory(event.target.value)}><option value="">All categories</option>{categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
            <label>Manufacturer <select value={qrManufacturer} onChange={(event) => setQrManufacturer(event.target.value)}><option value="">All manufacturers</option>{manufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
            <div className="pm-action-row"><button className="pm-button pm-button-primary" onClick={() => exportQrLabels(false)} type="button">Export all · PDF</button><button className="pm-button pm-button-secondary" disabled={!selectedQrIds.length} onClick={() => exportQrLabels(true)} type="button">Export selected · PDF ({selectedQrIds.length})</button><button className="pm-button pm-button-secondary" onClick={() => exportQrLabels(false, 'preview')} type="button">Preview</button><button className="pm-button pm-button-secondary" onClick={() => exportQrLabels(false, 'print')} type="button">Print PDF</button></div>
          </div>
          <table className="pm-table">
            <thead><tr><th><input aria-label="Select all QR codes" checked={serials.filter((s) => s.qr_active).length > 0 && selectedQrIds.length === serials.filter((s) => s.qr_active).length} onChange={(event) => setSelectedQrIds(event.target.checked ? serials.filter((s) => s.qr_active).map((s) => s.id) : [])} type="checkbox" /></th><th>PRODUCT / SERIAL</th><th>PRODUCT CODE</th><th>BATCH</th><th>QR STATUS</th><th /></tr></thead>
            <tbody>
              {serials.map((serial) => (
                <tr key={serial.id}>
                  <td><input aria-label={`Select ${serial.serial_number}`} checked={selectedQrIds.includes(serial.id)} disabled={!serial.qr_active} onChange={(event) => setSelectedQrIds((ids) => event.target.checked ? [...ids, serial.id] : ids.filter((id) => id !== serial.id))} type="checkbox" /></td>
                  <td><strong>{serial.product_name}</strong><small className="pm-cell-subtitle">{serial.serial_number}</small></td>
                  <td>{serial.product_code || '—'}</td>
                  <td>{serial.batch_code}</td>
                  <td><span className={`pm-active-state ${serial.qr_active ? 'is-active' : ''}`}>{serial.qr_revoked_at ? 'Revoked' : serial.qr_active ? 'Active' : 'Awaiting approval'}</span></td>
                  <td>
                    <div className="pm-action-row">
                      {serial.qr_active && serial.qr_download_url && <button className="pm-button pm-button-small pm-button-secondary" onClick={() => downloadFile(serial.qr_download_url, `${serial.serial_number}.png`)} type="button"><ArrowDownToLine size={14} /> Download</button>}
                      {serial.qr_active && <button className="pm-button pm-button-small pm-button-secondary" disabled={busy} onClick={() => revokeSerial(serial)} type="button">Revoke</button>}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {loading ? <div className="pm-empty"><strong>Loading package QR credentials…</strong></div> : serials.length === 0 && <div className="pm-empty"><span><QrCode size={21} /></span><strong>No package QR credentials</strong><p>Package QR credentials are generated when a batch is registered.</p></div>}
        </article>
      )}

      {page === 'serials' && (
        <>
          {p10Batches.length > 0 && (
            <article aria-label="P10 batch serial summary" className="pm-card pm-p10-summary">
              <div>
                <span>Batch P10</span>
                <strong>Serial assignment</strong>
              </div>
              <div className="pm-p10-metrics">
                <div><span>Total Products</span><strong>{p10Summary.totalProducts}</strong></div>
                <div><span>Assigned Serials</span><strong>{p10Summary.assignedSerials}</strong></div>
                <div><span>Missing Serials</span><strong>{p10Summary.missingSerials}</strong></div>
              </div>
            </article>
          )}
          <article className="pm-card pm-table-wrap">
            <table className="pm-table">
              <thead><tr><th>PRODUCT / SERIAL</th><th>PRODUCT CODE</th><th>BATCH / QR TYPE</th><th>QR STATUS</th><th /></tr></thead>
              <tbody>
                {serials.map((serial) => (
                  <tr key={serial.id}>
                    <td><strong>{serial.product_name}</strong><small className="pm-cell-subtitle">{serial.serial_number}</small></td>
                    <td>{serial.product_code || '—'}</td>
                    <td>{serial.batch_code}</td>
                    <td><span className={`pm-active-state ${serial.qr_active ? 'is-active' : ''}`}>{serial.qr_revoked_at ? 'Revoked' : serial.qr_active ? 'Activated' : 'Awaiting approval'}</span></td>
                    <td>
                      {serial.qr_active && serial.qr_download_url && (
                        <div className="pm-action-row">
                          <button className="pm-button pm-button-small pm-button-secondary" onClick={() => downloadFile(serial.qr_download_url, `${serial.serial_number}.png`)} type="button"><ArrowDownToLine size={14} /> PNG</button>
                          <button className="pm-button pm-button-small pm-button-secondary" disabled={busy} onClick={() => serial.qr_type === 'PRODUCT' ? revokeProductQr(serial) : revokeSerial(serial)} type="button">Revoke</button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {loading ? <div className="pm-empty"><strong>Loading serial numbers…</strong></div> : serials.length === 0 && <div className="pm-empty"><span><QrCode size={21} /></span><strong>No package serials yet</strong><p>Package serials are created when a product batch is registered.</p></div>}
          </article>
        </>
      )}

      {selectedProduct && page !== 'addProduct' && (
        <div className="pm-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setSelectedProduct(null) }} role="presentation">
          <section aria-labelledby="pm-detail-title" aria-modal="true" className="pm-modal pm-detail-modal" role="dialog">
            <button aria-label="Close details" className="pm-modal-close" onClick={() => setSelectedProduct(null)} type="button"><X size={18} /></button>
            <div className="pm-detail-heading">
              <ProductThumbnail apiRequest={apiRequest} large product={selectedProduct} session={session} setSession={setSession} />
              <div><span className="pm-kicker">{selectedProduct.product_code}</span><h2 id="pm-detail-title">{selectedProduct.name}</h2><p>{selectedProduct.brand || 'Brand not recorded'} · {selectedProduct.country_of_origin || 'Origin not recorded'}</p></div>
            </div>
            <div className="pm-detail-status"><ProductStatus status={selectedProduct.approval_status} /><span className={`pm-active-state ${selectedProduct.is_active ? 'is-active' : ''}`}>{selectedProduct.is_active ? 'Active record' : 'Archived'}</span></div>
            <div className="pm-detail-grid">
              <div><span>Product serial</span><strong>{selectedProduct.serial_number}</strong></div>
              <div><span>Category</span><strong>{selectedProduct.category.name}</strong></div>
              <div><span>Manufacturer</span><strong>{selectedProduct.manufacturer.name}</strong></div>
              <div><span>Importer</span><strong>{selectedProduct.importer?.name || '—'}</strong></div>
              <div><span>Registered</span><strong>{new Date(selectedProduct.created_at).toLocaleDateString()}</strong></div>
            </div>
            <div className="pm-description"><span>Description</span><p>{selectedProduct.description || 'No description has been added.'}</p></div>
            <div className="pm-description"><span>Product quality</span><p>{productQualityOptions.find((option) => option.value === selectedProduct.product_quality)?.label || 'Not specified'}</p></div>
            <div className="pm-description"><span>Net weight</span><p>{selectedProduct.net_weight || 'Not recorded'}</p></div>
            <div className="pm-description"><span>Packaging information</span><p>{selectedProduct.packaging_information || 'Not recorded'}</p></div>
            <div className="pm-description"><span>Product quality notes</span><p>{selectedProduct.quality_information || 'No quality notes have been added.'}</p></div>
            <div className="pm-detail-tools">
              <label className="pm-button pm-button-secondary pm-upload-button">
                <Upload size={15} /> {uploadingImage ? 'Saving…' : selectedProduct.image_url ? 'Replace local image' : 'Upload local image'}
                <input accept="image/jpeg,image/png,image/webp" disabled={uploadingImage} onChange={(event) => uploadImage(selectedProduct, event.target.files?.[0])} type="file" />
              </label>
              {selectedProduct.image_url && <button className="pm-button pm-button-secondary" onClick={() => downloadFile(selectedProduct.image_url, `${selectedProduct.product_code}-image`)} type="button"><ArrowDownToLine size={15} /> View local image</button>}
              {selectedProduct.image_url && <button className="pm-button pm-button-secondary" disabled={uploadingImage} onClick={() => removeImage(selectedProduct)} type="button"><Trash2 size={15} /> Remove local image</button>}
              {selectedProduct.qr_active && selectedProduct.qr_download_url && <button className="pm-button pm-button-secondary" onClick={() => downloadFile(selectedProduct.qr_download_url, `${selectedProduct.serial_number}.png`)} type="button"><QrCode size={15} /> Download product QR</button>}
              {selectedProduct.qr_active && <button className="pm-button pm-button-secondary" disabled={busy} onClick={() => revokeProductQr(selectedProduct)} type="button">Revoke product QR</button>}
              {selectedProduct.approval_status === 'APPROVED' && <button className="pm-button pm-button-secondary" onClick={() => downloadFile(`/api/v1/admin/products/${selectedProduct.id}/qr-labels.pdf`, `${selectedProduct.product_code}-qr-labels.pdf`)} type="button"><QrCode size={15} /> Print QR labels</button>}
              <button className="pm-button pm-button-secondary" onClick={() => { setEditingProduct(selectedProduct); setSelectedProduct(null) }} type="button"><Pencil size={15} /> Edit details</button>
            </div>
            <div className="pm-detail-section">
              <h3>Product QR credential</h3>
              <div className="pm-qr-detail">
                <QrCode size={18} />
                <div>
                  <strong>{selectedProduct.qr_revoked_at ? 'Revoked' : selectedProduct.qr_active ? 'Active' : selectedProduct.qr_generated ? 'Generated · awaiting approval' : 'Not generated'}</strong>
                  <small>{selectedProduct.qr_revocation_reason || (selectedProduct.qr_active ? 'Credential is active for this approved product.' : 'The credential cannot verify this product until approval.')}</small>
                </div>
              </div>
            </div>
            <div className="pm-detail-section">
              <h3>Batch and package tracking <span>{selectedProduct.batches.length}</span></h3>
              {selectedProduct.batches.length === 0 ? <p className="pm-muted">No batches have been registered.</p> : selectedProduct.batches.map((batch) => (
                <div className="pm-batch-detail" key={batch.id}>
                  <div><strong>{batch.batch_code}</strong><small>{batch.quantity} packages · Expires {batch.expiry_date || 'not set'}</small><small>Quality {batch.quality_status.toLowerCase()} · Inspection {batch.inspection_status.toLowerCase()}</small></div>
                  <div className="pm-serial-pills">{batch.serials.slice(0, 5).map((serial) => <span key={serial.id}>{serial.serial_number}{serial.qr_revoked_at ? ' · QR revoked' : serial.qr_active ? ' · QR active' : ' · Awaiting approval'}</span>)}{batch.serials.length > 5 && <small>+{batch.serials.length - 5} more packages</small>}</div>
                </div>
              ))}
            </div>
            <div className="pm-detail-section">
              <h3>Approval history <span>{selectedProduct.approval_history.length}</span></h3>
              {selectedProduct.approval_history.length === 0 ? <p className="pm-muted">No approval events are recorded.</p> : selectedProduct.approval_history.map((event) => (
                <div className="pm-history-row" key={event.id}><span className="pm-history-dot" /><div><strong>{event.action.replaceAll('_', ' ')} · {event.new_status.replaceAll('_', ' ')}</strong><small>{event.actor_username || 'Former administrator'} · {new Date(event.created_at).toLocaleString()}</small>{event.note && <small>{event.note}</small>}</div></div>
              ))}
            </div>
            <div className="pm-detail-section">
              <h3>Registered price history <span>{selectedProduct.prices.length}</span></h3>
              {selectedProduct.prices.length === 0 ? <p className="pm-muted">No product prices are recorded.</p> : selectedProduct.prices.map((price) => (
                <div className="pm-history-row" key={`${price.price_type}-${price.effective_from}`}>
                  <span className="pm-history-dot" />
                  <div>
                    <strong>{price.price_type.replaceAll('_', ' ')} · {price.currency} {Number(price.official_mrp).toFixed(2)} · {price.status}</strong>
                    <small>Effective {new Date(price.effective_from).toLocaleDateString()}{price.effective_until ? ` – ${new Date(price.effective_until).toLocaleDateString()}` : ''}</small>
                  </div>
                </div>
              ))}
            </div>
            <div className="pm-detail-section">
              <h3>Quality inspections <span>{selectedProduct.inspections.length}</span></h3>
              {selectedProduct.inspections.length === 0 ? <p className="pm-muted">No quality inspections are recorded.</p> : selectedProduct.inspections.map((inspection) => (
                <div className="pm-history-row" key={inspection.id}>
                  <span className="pm-history-dot" />
                  <div>
                    <strong>{inspection.result} · {inspection.batch_code || 'Product-level inspection'}</strong>
                    <small>{new Date(inspection.inspected_at).toLocaleString()}</small>
                    {inspection.notes && <small>{inspection.notes}</small>}
                  </div>
                </div>
              ))}
            </div>
            <div className="pm-detail-approval">
              <span>Government workflow</span>
              <ApprovalActions busy={busy} onAction={changeApproval} product={selectedProduct} />
            </div>
          </section>
        </div>
      )}

      {editingProduct && (
        <div className="pm-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setEditingProduct(null) }} role="presentation">
          <section aria-labelledby="pm-edit-title" aria-modal="true" className="pm-modal" role="dialog">
            <button aria-label="Close edit form" className="pm-modal-close" onClick={() => setEditingProduct(null)} type="button"><X size={18} /></button>
            <div className="pm-card-heading"><span className="pm-card-icon"><Pencil size={18} /></span><div><h2 id="pm-edit-title">Edit product record</h2><p>Editing an approved product sends it back for review and disables existing QR credentials.</p></div></div>
            <ProductForm
              busy={busy}
              categories={categories}
              importers={importers}
              initial={editingProduct}
              manufacturers={manufacturers}
              onCancel={() => setEditingProduct(null)}
              onSubmit={submitProduct}
            />
          </section>
        </div>
      )}

      {editingOrganization && (
        <div className="pm-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setEditingOrganization(null) }} role="presentation">
          <section aria-labelledby="pm-organization-title" aria-modal="true" className="pm-modal pm-organization-modal" role="dialog">
            <button aria-label="Close organization form" className="pm-modal-close" onClick={() => setEditingOrganization(null)} type="button"><X size={18} /></button>
            <div className="pm-card-heading"><span className="pm-card-icon"><Pencil size={18} /></span><div><h2 id="pm-organization-title">Edit organization</h2><p>Archiving preserves all product references and audit history.</p></div></div>
            <OrganizationForm busy={busy} initial={editingOrganization} kind={page === 'manufacturers' ? 'Manufacturer' : 'Importer'} onSubmit={saveOrganization} />
          </section>
        </div>
      )}
      <div className="pm-bottom-tools">
        <span><ShieldCheck size={15} /> Government operations are protected and audited</span>
        <button onClick={onLogout} type="button">Sign out <ArrowRight size={14} /></button>
      </div>
    </section>
  )
}
