import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const source = readFileSync(new URL('../src/api/consultations.js', import.meta.url), 'utf8').replace(/^import .*$/gm, '').replace(/^export /gm, '')
function setup(data) {
  const calls = []
  const api = {
    post: (...args) => {calls.push(args); return Promise.resolve({})},
    get: (...args) => {calls.push(args); return Promise.resolve(data)},
  }
  const methods = runInNewContext(`${source};({createConfirmedConsultation, updateConfirmedConsultation, findSavedConfirmation})`, {api})
  return {calls, ...methods}
}
test('新增和编辑建项独立等待三分钟，保留编号和幂等请求头', async () => {
  const h = setup(), config = {headers: {'X-Idempotency-Key': 'same-request'}}
  await h.createConfirmedConsultation({}, {}, config)
  await h.updateConfirmedConsultation('c1', {}, {}, config)
  for (const call of h.calls) {
    assert.equal(call[2].timeout, 180000)
    assert.equal(call[2].headers['X-Idempotency-Key'], 'same-request')
  }
})
test('超时核对已有咨询只发送详情读取', async () => {
  const h = setup({id: 'c1', translation_project_id: 'p1'})
  assert.equal((await h.findSavedConfirmation('c1', 'EQ-261202-001')).translation_project_id, 'p1')
  assert.equal(h.calls.length, 1)
  assert.equal(h.calls[0][0], '/consultations/c1')
})
test('新增咨询通过完整编号精确核对，不能把其他记录当作成功结果', async () => {
  const h = setup({items: [{consultation_code: 'EQ-261202-0010'}, {consultation_code: 'EQ-261202-001', id: 'c1'}]})
  assert.equal((await h.findSavedConfirmation(null, 'EQ-261202-001')).id, 'c1')
  assert.equal(await h.findSavedConfirmation(null, ''), null)
})
