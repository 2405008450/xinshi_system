import test from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { createUuid } from '../src/utils/uuid.js'

const UUID_V4_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

function walk(dir) {
  const files = []
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry)
    if (statSync(full).isDirectory()) files.push(...walk(full))
    else files.push(full)
  }
  return files
}

test('createUuid uses crypto.randomUUID when available', () => {
  const expected = '11111111-2222-4333-8444-555555555555'
  assert.equal(createUuid({ randomUUID: () => expected }), expected)
})

test('createUuid falls back to crypto.getRandomValues in non-secure HTTP contexts', () => {
  const fakeCrypto = {
    getRandomValues(array) {
      for (let i = 0; i < array.length; i += 1) array[i] = (i * 17 + 5) & 0xff
      return array
    },
  }
  const value = createUuid(fakeCrypto)
  assert.match(value, UUID_V4_PATTERN)
})

test('createUuid falls back to Math.random when crypto is missing', () => {
  const value = createUuid(null)
  assert.match(value, UUID_V4_PATTERN)
})

test('frontend/src does not call crypto.randomUUID directly outside utils/uuid.js', () => {
  const srcRoot = join(import.meta.dirname, '..', 'src')
  const offenders = []
  for (const file of walk(srcRoot)) {
    const rel = relative(srcRoot, file).replace(/\\/g, '/')
    if (rel === 'utils/uuid.js') continue
    if (!/\.(js|mjs|ts|vue)$/.test(rel)) continue
    const content = readFileSync(file, 'utf8')
    if (/crypto\.randomUUID\s*\(/.test(content)) offenders.push(rel)
  }
  assert.deepEqual(offenders, [])
})
