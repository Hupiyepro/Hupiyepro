import assert from 'node:assert/strict'
import test from 'node:test'

import { evaluatePasswordStrength } from '../src/passwordStrength.js'

test('evaluates the four customer password strength levels', () => {
  assert.equal(evaluatePasswordStrength('short').label, 'Weak')
  assert.equal(evaluatePasswordStrength('birdwatching').label, 'Medium')
  assert.equal(evaluatePasswordStrength('Waveslike29').label, 'Good')
  assert.equal(evaluatePasswordStrength('Waveslike29!').label, 'Strong')
})

test('marks common passwords weak and reports unmet checklist requirements', () => {
  const common = evaluatePasswordStrength('P@ssw0rd!')
  const short = evaluatePasswordStrength('tiny')

  assert.equal(common.label, 'Weak')
  assert.equal(common.requirements.find((item) => item.key === 'Not common or easily guessed').met, false)
  assert.equal(short.requirements.find((item) => item.key === 'At least 8 characters').met, false)
  assert.match(short.message, /at least 8 characters/i)
})
