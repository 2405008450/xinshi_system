import test from 'node:test'
import assert from 'node:assert/strict'
import { createFinanceWriteGuard } from '../src/utils/financeWriteGuard.js'

test('identical pending writes share a request only within the same user and payload', async () => {
  let user = 'one'
  let count = 0
  const save = createFinanceWriteGuard(async (method, id, data, config) => {
    assert.equal(config.retry, false)
    assert.equal(config.timeout, 30000)
    return ++count
  }, assert.fail, () => user)
  const first = save('put', 1, {version:'a'})
  assert.equal(first, save('put', 1, {version:'a'}))
  const next = save('put', 1, {version:'b'})
  user = 'two'
  const other = save('put', 1, {version:'a'})
  assert.deepEqual(await Promise.all([first,next,other]),[1,2,3])
  assert.equal(await save('put',1,{version:'a'}),4)
})

test('lost response permits one read but never a blind write retry or false payment success', async () => {
  let reads = 0, writes = 0
  const save = createFinanceWriteGuard(async () => {
    writes++
    throw Object.assign(new Error(),{code:'ECONNABORTED'})
  },async () => { reads++; return {version:'b'} },()=>'one')
  await assert.rejects(save('patch',1,{version:'a'}),e=>e.financeSnapshot?.version==='b')
  await assert.rejects(save('put',1,{version:'a'}),e=>!e.financeSnapshot && e.message.includes('核对'))
  assert.equal(reads,2)
  assert.equal(writes,2)
})

test('a rejected version is not treated as an ambiguous timeout', async () => {
  const conflict = {response:{status:409}}
  const save = createFinanceWriteGuard(async()=>{ throw conflict },assert.fail,()=>1)
  await assert.rejects(save('patch',1,{}),e=>e===conflict)
})
