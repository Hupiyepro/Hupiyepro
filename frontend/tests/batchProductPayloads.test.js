import assert from 'node:assert/strict'
import test from 'node:test'

import {
  createMasterSamplePayload,
  createProductGenerationPayload,
  createRegistrationBatchPayload,
  createRegistrationBatchUpdatePayload,
  validateProductGenerationCount,
} from '../src/batchProductPayloads.js'

test('batch payload contains required importer snapshot and total quantity', () => {
  const payload = createRegistrationBatchPayload({
    batch_number: '  BATCH-42  ',
    name: '  Rice  ',
    submitted_by_user_id: 'user-id',
    category_id: 'category-id',
    manufacturer_id: 'manufacturer-id',
    registration_date: '2026-12-26',
    total_quantity: '1000',
    notes: '  Batch notes  ',
  }, 'Registered Importer')

  assert.equal(payload.batch_number, 'BATCH-42')
  assert.equal(payload.importer_name, 'Registered Importer')
  assert.equal(payload.total_quantity, 1000)
  assert.equal(payload.name, 'Rice')
  assert.equal(payload.notes, 'Batch notes')
})

test('batch update payload keeps batch fields separate from the master sample', () => {
  const payload = createRegistrationBatchUpdatePayload({
    name: ' Rice ',
    category_id: 'category-id',
    manufacturer_id: 'manufacturer-id',
    registration_date: '2026-12-26',
    total_quantity: '1000',
    notes: ' Batch notes ',
  }, 'Registered Importer', 'submitter-id')

  assert.equal(payload.importer_name, 'Registered Importer')
  assert.equal(payload.total_quantity, 1000)
  assert.equal(payload.submitted_by_user_id, 'submitter-id')
  assert.equal(Object.hasOwn(payload, 'batch_number'), false)
  assert.equal(Object.hasOwn(payload, 'importer_id'), false)
})

test('master sample payload uses the selected importer ID and excludes batch fields', () => {
  const payload = createMasterSamplePayload({
    name: ' Sample rice ',
    brand: ' Hubiye ',
    country_of_origin: ' Somalia ',
    importer_id: 'registered-importer-uuid',
    description: ' Description ',
    manufacturing_date: '2026-01-01',
    expiry_date: '2027-01-01',
    product_quality: 'standard',
    max_allowed_selling_price: '18.25',
    currency: 'sos',
    total_quantity: 1000,
  })

  assert.equal(payload.importer_id, 'registered-importer-uuid')
  assert.equal(payload.country_of_origin, 'Somalia')
  assert.equal(payload.currency, 'SOS')
  assert.equal(Object.hasOwn(payload, 'total_quantity'), false)
  assert.equal(Object.hasOwn(payload, 'importer_name'), false)
})

test('generation uses the saved batch limit and sends the supported quantity field', () => {
  assert.equal(validateProductGenerationCount(8, 7, 1000), 'Generation Count cannot exceed Batch Total Quantity.')
  assert.equal(validateProductGenerationCount(8, 10, 5), 'Generation Count cannot exceed the configured maximum of 5.')
  assert.equal(validateProductGenerationCount(0, 10, 1000), 'Generation Count must be a positive whole number.')
  assert.deepEqual(createProductGenerationPayload('7'), { quantity: 7 })
})
