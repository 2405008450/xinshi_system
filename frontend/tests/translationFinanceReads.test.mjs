import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import * as vue from 'vue'
import { createFinanceWriteGuard } from '../src/utils/financeWriteGuard.js'
import * as merge from '../src/utils/savedDataMerge.js'
import { getCachedOptions, invalidateOptionCache } from '../src/utils/optionCache.js'

const source = file => readFileSync(new URL('../src/' + file, import.meta.url), 'utf8')
  .replace(/^import .*$/gm, '').replace(/^export /gm, '')

test('项目页仅编辑模式跳过隐藏列表，普通财务页仍执行刷新', async () => {
  const code = source('views/project/translation/CustomerFinance.vue')
  const start = code.indexOf('async function loadRows(')
  const end = code.indexOf('const current=++sequence', start)
  assert.ok(start > 0 && end > start)
  const refresh = new Function('props', 'editorLoading',
    code.slice(start, end) + 'return true } return loadRows({fromTable:true})')
  assert.equal(await refresh({ editorOnly: true }, vue.ref(false)), undefined)
  assert.equal(await refresh({ editorOnly: false }, vue.ref(false)), true)
})

function financeApi(get) {
  const code = source('api/translationCustomerFinance.js')
  return new Function('api', 'getCachedOptions', 'invalidateOptionCache', 'createFinanceWriteGuard', code + '\nreturn { getFinanceRowFilterOptions, getCustomerFinancePage, getFinancePaymentSummary, getCustomerFinanceProject }')({ get }, getCachedOptions, invalidateOptionCache, createFinanceWriteGuard)
}

test('笔译列筛选按用户、月份、客户、经理和排除范围共享短期请求，写入和超时后重新加载', async t => {
  invalidateOptionCache()
  t.after(() => { invalidateOptionCache(); delete globalThis.localStorage })
  let calls = 0, now = 1000
  const account = { user_id: 'a', user_roles: 'admin', user_permissions: 'write' }
  globalThis.localStorage = { getItem: key => account[key] ?? null }
  t.mock.method(Date, 'now', () => now)
  const { getFinanceRowFilterOptions: read } = financeApi(async (_, config) => {
    assert.equal(config.paramsSerializer.indexes, null)
    return { clients: [{ id: ++calls }], directions: ['示例'] }
  })
  const params = { client_ids: ['2', '1'], manager_basis: 'customer', only_mine: true, billing_month: '2026-12' }
  const controller = new AbortController()
  const first = read(params, controller.signal)
  const second = read({ billing_month: '2026-12', ...params, client_ids: ['1', '2'] })
  controller.abort()
  await assert.rejects(first, { code: 'ERR_CANCELED' })
  assert.equal((await second).clients[0].id, 1)
  await read(params)
  assert.equal(calls, 1)
  assert.deepEqual(params.client_ids, ['2', '1'])
  for (const change of [{ billing_month: '2026-11' }, { manager_basis: 'project' }, { client_ids: ['1'] },
    { only_mine: false }, { manager_ids: ['3'] }, { excluded_customers: 'c1' }]) await read({ ...params, ...change })
  assert.equal(calls, 7)
  account.user_id = 'b'
  await read(params)
  account.user_permissions = 'read'
  await read(params)
  account.user_roles = 'user'
  await read(params)
  invalidateOptionCache()
  await read(params)
  now += 31_000
  await read(params)
  assert.equal(calls, 12)
})

test('切换条件时仅在最后一个使用方退出后取消网络读取，失败和取消均可重试', async t => {
  invalidateOptionCache()
  t.after(() => invalidateOptionCache())
  let active, calls = 0
  const { getFinanceRowFilterOptions: read } = financeApi(async (_, { signal }) => {
    calls++
    if (calls === 1) {
      active = signal
      return new Promise((_, reject) => signal.addEventListener('abort', () => reject(new Error('cancelled'))))
    }
    if (calls === 2) throw new Error('offline')
    return { clients: [], directions: [] }
  })
  const first = new AbortController(), second = new AbortController()
  const a = read({}, first.signal), b = read({}, second.signal)
  await Promise.resolve()
  first.abort()
  await assert.rejects(a, { code: 'ERR_CANCELED' })
  assert.equal(active.aborted, false)
  second.abort()
  await assert.rejects(b, { code: 'ERR_CANCELED' })
  assert.equal(active.aborted, true)
  await assert.rejects(read({}, first.signal), { code: 'ERR_CANCELED' })
  await assert.rejects(read(), /offline/)
  await read()
  assert.equal(calls, 3)
})

// 复用真实的来源登记、可见性判定及合并逻辑，仅替换网络、页面和定时器。
function registry() {
  const timers = new Map(), requests = []
  let version = 1
  const context = vm.createContext({
    ...merge, ...vue, JSON, Object, Promise, Element: class {}, localStorage: { getItem: () => 'user' },
    document: { hidden: false }, clearTimeout: id => timers.delete(id),
    setTimeout: (fn, ms) => { timers.set(ms, fn); return ms },
    send: async request => {
      if (request.url === '/saved-data-sync/versions') return { versions: { project: version } }
      requests.push(request)
      return { items: [{ id: 'one', name: '更新' }] }
    },
  })
  const hooks = vm.runInContext(source('utils/savedDataRegistry.js') + `
    started = true
    request = send
    const view = {}
    views.set(1, { active: true, instance: { setupState: view } })
    ;({ view, check, savedReadPromise, rememberSavedRead, savedDataChanged })
  `, context)
  const api = financeApi((url, config) => hooks.savedReadPromise(Promise.resolve(
    hooks.rememberSavedRead({ config: { ...config, method: 'get', url }, headers: { 'x-saved-resources': 'project' },
      data: { items: [{ id: 'one', name: '初始' }] } }),
  )))
  return { ...hooks, ...api, requests, change: () => version++, timers }
}

test('同一结算组打开23个订单，仅刷新当前付款汇总，关闭后不重放历史订单', async () => {
  const r = registry()
  // 真实页面的列表与多个付款汇总包含同一订单，不能仅依据订单 ID 推断窗口仍打开。
  r.view.rows = [{id:'one'}]
  for(let i=0;i<23;i++){
    const summary=await r.getFinancePaymentSummary(i,'monthly')
    r.view.summary={...summary,rootId:i}
  }
  await r.check()
  r.requests.length=0
  r.change()
  await r.check()
  assert.deepEqual(r.requests.map(x=>x.url), ['/translation-customer-finance/project/22/payment-summary'])
  r.view.summary=null
  r.requests.length=0
  r.savedDataChanged(['project'])
  r.timers.get(180)()
  await r.check()
  assert.equal(r.requests.length,0)
})

test('同 ID 的历史财务详情和完整列表不会被项目页的推送唤醒',async()=>{
  const r=registry()
  r.view.rows=[{id:'one'}]
  await r.getCustomerFinancePage({skip:0})
  await r.getCustomerFinanceProject('one')
  await r.check()
  r.change()
  await r.check()
  assert.equal(r.requests.length,0)
})

test('首屏临时数据不注册同步，付款详情完成前也不会重复加载预览', async () => {
  const r = registry()
  r.view.preview = (await r.getCustomerFinancePage({ load_stage: 'overview' })).items
  await r.check()
  r.change()
  await r.check()
  assert.deepEqual(r.requests, [])
})

test('财务首轮同步只记录版本，后续版本变化和推送仍更新当前页，不重放同 ID 的旧页', async () => {
  const r = registry()
  const read = async skip => { r.view.rows = (await r.getCustomerFinancePage({ skip, load_stage: 'details' })).items }
  await read(0)
  await r.check()
  assert.equal(r.requests.length, 0)
  await read(20)
  await r.check()
  assert.equal(r.requests.length, 0)
  r.change()
  await r.check()
  assert.deepEqual(r.requests.map(item => item.params.skip), [20])
  assert.equal(r.requests[0].timeout, 60000)
  assert.equal(r.view.rows[0].name, '更新')
  await r.check()
  assert.equal(r.requests.length, 1)
  r.savedDataChanged(['project'])
  r.timers.get(180)()
  assert.deepEqual(r.requests.map(item => item.params.skip), [20, 20])
})

test('版本查询未返回时切换阶段，只同步最新详情和小计，不回放旧概览', async () => {
  const r = registry()
  r.view.rows = (await r.getCustomerFinancePage({ load_stage: 'overview' })).items
  await r.check()
  const details = await r.getCustomerFinancePage({ load_stage: 'details' })
  const subtotals = await r.getCustomerFinancePage({ load_stage: 'subtotals' })
  r.change()
  const pending = r.check()
  r.view.rows = details.items
  r.view.subtotals = subtotals.items
  await pending
  assert.equal(r.requests.length, 0)
  await r.check()
  r.change()
  await r.check()
  assert.deepEqual(r.requests.map(item => item.params.load_stage), ['details', 'subtotals'])
})

test('列筛选首轮不重放，其他业务仍按原规则刷新', async t => {
  invalidateOptionCache()
  t.after(() => invalidateOptionCache())
  const r = registry()
  r.view.filter = await r.getFinanceRowFilterOptions({ client_ids: ['one'] })
  r.view.other = r.rememberSavedRead({ config: { method: 'get', url: '/other' },
    headers: { 'x-saved-resources': 'project' }, data: { items: [{ id: 'one', name: '旧' }] } })
  await r.check()
  assert.deepEqual(r.requests.map(item => item.url), ['/other'])
  const previous = r.view.filter
  delete r.view.filter
  r.savedDataChanged(['unrelated'])
  assert.equal(await r.getFinanceRowFilterOptions({ client_ids: ['one'] }), previous)
  r.savedDataChanged(['project'])
  assert.notEqual(await r.getFinanceRowFilterOptions({ client_ids: ['one'] }), previous)
})
