import assert from 'node:assert/strict'
import test from 'node:test'

import {
  productImageSource,
  safeProductImageUrl,
} from '../src/productImageUrls.js'

const avifUrl = 'https://user86394.na.imgto.link/public/20261227/c92eaac611dd7bbf738e1dd4-bariis-sample.avif'

test('accepts supported HTTPS URLs without changing their text', () => {
  assert.equal(safeProductImageUrl(avifUrl), avifUrl)
  const url = 'https://images.example.test/product.jpeg?version=3'
  assert.equal(safeProductImageUrl(url), url)
})

test('rejects unsafe schemes, credentials, and unsupported formats', () => {
  assert.equal(safeProductImageUrl('javascript:alert(1)'), null)
  assert.equal(safeProductImageUrl('file:///product.png'), null)
  assert.equal(safeProductImageUrl('http://images.example.test/product.png'), null)
  assert.equal(safeProductImageUrl('https://user:pass@images.example.test/product.png'), null)
  assert.equal(safeProductImageUrl('https://images.example.test/product.gif'), null)
})

test('prefers external image URLs and preserves legacy API paths', () => {
  assert.equal(
    productImageSource(avifUrl, '/api/v1/public/products/1/image', 'https://api.example.test'),
    avifUrl,
  )
  assert.equal(
    productImageSource(null, '/api/v1/public/products/1/image', 'https://api.example.test'),
    'https://api.example.test/api/v1/public/products/1/image',
  )
})
