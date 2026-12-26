export function createRegistrationBatchPayload(batch, importerName) {
  return {
    batch_number: batch.batch_number.trim(),
    name: batch.name.trim() || null,
    importer_name: importerName,
    submitted_by_user_id: batch.submitted_by_user_id || null,
    category_id: batch.category_id,
    manufacturer_id: batch.manufacturer_id,
    registration_date: batch.registration_date,
    total_quantity: Number(batch.total_quantity),
    notes: batch.notes.trim() || null,
  }
}

export function createRegistrationBatchUpdatePayload(batch, importerName, submitterId) {
  const payload = {
    name: batch.name.trim() || null,
    importer_name: importerName,
    category_id: batch.category_id,
    manufacturer_id: batch.manufacturer_id,
    registration_date: batch.registration_date,
    total_quantity: Number(batch.total_quantity),
    notes: batch.notes.trim() || null,
  }
  if (submitterId) payload.submitted_by_user_id = submitterId
  return payload
}

export function createMasterSamplePayload(sample) {
  return {
    name: sample.name.trim(),
    brand: sample.brand.trim(),
    country_of_origin: sample.country_of_origin.trim(),
    importer_id: sample.importer_id || null,
    description: sample.description.trim() || null,
    manufacturing_date: sample.manufacturing_date || null,
    expiry_date: sample.expiry_date || null,
    product_quality: sample.product_quality || null,
    max_allowed_selling_price: sample.max_allowed_selling_price || null,
    currency: sample.currency.trim().toUpperCase() || 'SOS',
  }
}

export function validateProductGenerationCount(value, savedBatchQuantity, maxQuantity) {
  const quantity = Number(value)
  if (!Number.isInteger(quantity) || quantity < 1) {
    return 'Generation Count must be a positive whole number.'
  }
  if (quantity > Number(savedBatchQuantity)) {
    return 'Generation Count cannot exceed Batch Total Quantity.'
  }
  if (quantity > maxQuantity) {
    return `Generation Count cannot exceed the configured maximum of ${maxQuantity.toLocaleString()}.`
  }
  return ''
}

export function createProductGenerationPayload(quantity) {
  return { quantity: Number(quantity) }
}
