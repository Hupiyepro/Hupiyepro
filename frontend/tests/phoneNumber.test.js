import assert from 'node:assert/strict'
import test from 'node:test'
import { isPhoneNumberInput, normalizePublicPhoneNumber } from '../src/phoneNumber.js'

test('normalizes all supported Somali phone formats to one E.164 value', () => {
  for (const input of ['634083927', '252634083927', '+252634083927']) {
    assert.equal(normalizePublicPhoneNumber(input), '+252634083927')
  }
})

test('trims and removes permitted phone separators without duplicating +252', () => {
  assert.equal(normalizePublicPhoneNumber(' 634 083-927 '), '+252634083927')
  assert.equal(normalizePublicPhoneNumber('+252 (634) 083-927'), '+252634083927')
  assert.equal(normalizePublicPhoneNumber('+252634083927'), '+252634083927')
})

test('accepts international E.164 numbers and legacy Somali trunk-prefix input', () => {
  assert.equal(normalizePublicPhoneNumber('+254712345678'), '+254712345678')
  assert.equal(normalizePublicPhoneNumber('0612345678'), '+252612345678')
})

test('rejects invalid lengths, letters, and malformed country prefixes', () => {
  for (const input of [
    '',
    '63408392',
    '6340839270',
    '25263408392',
    '+25263408392',
    '+252252634083927',
    '63408A927',
    '++252634083927',
    '634.083.927',
  ]) {
    assert.throws(() => normalizePublicPhoneNumber(input), Error, input)
  }
})

test('recognizes phone-shaped login identifiers only', () => {
  assert.equal(isPhoneNumberInput('634083927'), true)
  assert.equal(isPhoneNumberInput('+252 634-083-927'), true)
  assert.equal(isPhoneNumberInput('customer@example.org'), false)
  assert.equal(isPhoneNumberInput('customer-9'), false)
  assert.equal(isPhoneNumberInput('12345678'), false)
})
