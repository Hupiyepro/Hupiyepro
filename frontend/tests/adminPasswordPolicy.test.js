import assert from 'node:assert/strict'
import test from 'node:test'
import { getAdminPasswordPolicyErrors } from '../src/adminPasswordPolicy.js'

const validPassword = 'Admin-Strong-8!'

test('accepts a Government Admin password with every required character type', () => {
  assert.deepEqual(getAdminPasswordPolicyErrors(validPassword), [])
})

test('reports each missing Government Admin password requirement', () => {
  const cases = [
    ['Aa1!', 'at least 8 characters'],
    ['lowercase1!', 'one uppercase English letter (A-Z)'],
    ['UPPERCASE1!', 'one lowercase English letter (a-z)'],
    ['NoDigit!!', 'one digit (0-9)'],
    ['NoSymbol1', 'one special symbol'],
  ]

  for (const [password, requirement] of cases) {
    assert.ok(getAdminPasswordPolicyErrors(password).includes(requirement), requirement)
  }
})
