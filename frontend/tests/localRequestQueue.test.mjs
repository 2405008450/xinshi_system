import test from 'node:test'
import assert from 'node:assert/strict'
import { createLocalRequestQueue } from '../src/utils/localRequestQueue.js'

function lockManager() {
  const tails = new Map()
  return { request(name, options, callback) {
    const previous = tails.get(name) || Promise.resolve()
    const current = previous.catch(() => {}).then(() => {
      if (options.signal?.aborted) throw Object.assign(new Error(), { name: 'AbortError' })
      return callback()
    })
    tails.set(name, current)
    return current
  } }
}
const canceledError = () => Object.assign(new Error('canceled'), { code: 'ERR_CANCELED' })

test('提及和会话提醒增量查询不排在普通慢查询之后', async()=>{
 const queue=createLocalRequestQueue({locks:lockManager(),hostname:'localhost',canceledError,slots:1})
 let release
 const slow=queue({url:'/slow-business'},()=>new Promise(resolve=>{release=resolve}))
 await new Promise(resolve=>setImmediate(resolve))
 for(const url of ['/chat/mentions','/chat/mentions/senders','/chat/sessions/updates']){
  assert.equal(await queue({url},async()=>url),url)
 }
 release('done');await slow
})

test('reports do not block option lists or ordinary queries', async () => {
  const queue=createLocalRequestQueue({locks:lockManager(),hostname:'localhost',canceledError,slots:1})
  let release
  const report=queue({url:'/translation-revenue'},()=>new Promise(resolve=>{release=resolve}))
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(await queue({url:'/translation-customer-finance/manager-options'},async()=> 'options'),'options')
  assert.equal(await queue({url:'/projects'},async()=> 'projects'),'projects')
  release('report');await report
})

test('slow finance and notifications do not block reports; finance pages stay serialized across tabs', async () => {
  const locks=lockManager()
  const tabs=Array.from({length:2},()=>createLocalRequestQueue({locks,hostname:'localhost',canceledError,slots:1}))
  let releaseFinance,releaseNotifications,financeStarted=0
  const finance=tabs[0]({url:'/translation-customer-finance/page'},()=>new Promise(resolve=>{financeStarted++;releaseFinance=resolve}))
  const notifications=tabs[0]({url:'/notifications/unread-count'},()=>new Promise(resolve=>{releaseNotifications=resolve}))
  await new Promise(resolve=>setImmediate(resolve))
  const nextFinance=tabs[1]({url:'/business-finance/annotation/page'},async()=>{financeStarted++;return 'finance'})
  assert.equal(await tabs[0]({url:'/daily-reports/received'},async()=> 'reports'),'reports')
  assert.equal(await tabs[1]({url:'/projects'},async()=> 'projects'),'projects')
  assert.equal(financeStarted,1)
  releaseFinance();releaseNotifications()
  await Promise.all([finance,notifications,nextFinance])
  assert.equal(financeStarted,2)
})

test('localhost tabs share two business slots and keep authentication independent', async () => {
  const locks = lockManager()
  const tabs = Array.from({ length: 3 }, () => createLocalRequestQueue({ locks, hostname: 'localhost', canceledError }))
  let active = 0, peak = 0
  const release = []
  const send = () => { active++; peak = Math.max(peak, active); return new Promise(resolve => release.push(() => { active--; resolve('ok') })) }
  const pending = tabs.flatMap(queue => Array.from({ length: 4 }, () => queue({ url: '/projects' }, send)))
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(active, 2)
  assert.equal(await tabs[0]({ url: '/auth/session' }, async () => 'session'), 'session')
  while (release.length || active) {
    release.splice(0).forEach(resolve => resolve())
    await new Promise(resolve => setImmediate(resolve))
  }
  assert.equal((await Promise.all(pending)).length, 12)
  assert.equal(peak, 2)
})

test('canceled queued queries never send; failures release slots', async () => {
  const queue = createLocalRequestQueue({ locks: lockManager(), hostname: 'localhost', canceledError, slots: 1 })
  let release
  const first = queue({ url: '/projects' }, () => new Promise(resolve => { release = resolve }))
  await new Promise(resolve => setImmediate(resolve))
  const controller = new AbortController()
  const second = queue({ url: '/projects', signal: controller.signal }, () => assert.fail('canceled request sent'))
  const canceled = assert.rejects(second, { code: 'ERR_CANCELED' })
  controller.abort(); release()
  await Promise.all([first, canceled])
  await assert.rejects(queue({ url: '/projects' }, async () => { throw new Error('failed') }), /failed/)
  assert.equal(await queue({ url: '/projects' }, async () => 'recovered'), 'recovered')
})

test('未启用共享队列的正式域名和没有 Web Locks 的浏览器保持原有传输', async () => {
  for (const options of [{ hostname: 'oa.example', shared: false, locks: { request() { assert.fail() } } }, { hostname: 'localhost' }]) {
    const queue = createLocalRequestQueue({ ...options, canceledError })
    assert.equal(await queue({}, async () => 'ok'), 'ok')
  }
})

test('正式域名启用共享队列后使用 Web Locks', async () => {
  let called = false
  const queue = createLocalRequestQueue({ hostname: 'oa.example', shared: true,
    locks: { request: async (name, options, callback) => { called = true; return callback() } }, canceledError })
  assert.equal(await queue({ url: '/notifications/' }, async () => 'ok'), 'ok')
  assert.equal(called, true)
})

test('only explicitly retryable local reads retry, with a bounded number of attempts', async () => {
  const delays = []
  const queue = createLocalRequestQueue({ hostname: 'localhost', canceledError, pause: async delay => delays.push(delay) })
  const busy = { response: { status: 503, headers: { 'retry-after': '1' } } }
  let calls = 0
  assert.equal(await queue({ method: 'get' }, async () => { if (++calls < 3) throw busy; return 'ok' }), 'ok')
  assert.equal(calls, 3)
  assert.deepEqual(delays, [1000, 1000])
  calls = 0
  await assert.rejects(queue({ method: 'get' }, async () => { calls++; throw busy }))
  assert.equal(calls, 3)
  for (const [config, error] of [[{ method: 'post' }, busy], [{ method: 'get' }, { response: { status: 503 } }],
    [{ method: 'get' }, { response: { status: 500 } }], [{ method: 'get' }, new Error('timeout')]]) {
    calls = 0
    await assert.rejects(queue(config, async () => { calls++; throw error }))
    assert.equal(calls, 1)
  }
})

test('canceling a delayed read stops retries', async () => {
  const controller = new AbortController()
  let calls = 0
  const queue = createLocalRequestQueue({ hostname: 'localhost', canceledError,
    pause: async () => { controller.abort(); throw canceledError() } })
  await assert.rejects(queue({ method: 'get', signal: controller.signal }, async () => {
    calls++; throw { response: { status: 503, headers: { 'retry-after': '1' } } }
  }), { code: 'ERR_CANCELED' })
  assert.equal(calls, 1)
})


test('会话目录不被首页后台请求堵塞，多个标签页的目录仍串行', async () => {
 const locks=lockManager(),queue=createLocalRequestQueue({locks,hostname:'localhost',canceledError,slots:1})
 let releaseBackground,releaseCatalog,started=0
 const background=queue({url:'/reports'},()=>new Promise(resolve=>{releaseBackground=resolve}))
 await new Promise(resolve=>setImmediate(resolve))
 const catalog=queue({url:'/chat/sessions'},()=>new Promise(resolve=>{started++;releaseCatalog=resolve}))
 const second=createLocalRequestQueue({locks,hostname:'localhost',canceledError})({url:'/chat/topics'},async()=>{started++;return 'topics'})
 await new Promise(resolve=>setImmediate(resolve))
 assert.equal(started,1)
 releaseCatalog('sessions');assert.equal(await catalog,'sessions');assert.equal(await second,'topics')
 assert.equal(started,2)
 releaseBackground();await background
})

test('付款截图进度不被同一截图的识别任务阻塞', async()=>{
  const queue=createLocalRequestQueue({locks:lockManager(),hostname:'localhost',canceledError,slots:1})
  const url='/finance-payment-screenshots/shop/record/ocr/image'
  let release
  const job=queue({url,method:'post'},()=>new Promise(resolve=>{release=resolve}))
  await new Promise(resolve=>setImmediate(resolve))
  try {
    for(let i=0;i<3;i++)assert.equal(await queue({url,method:'get'},async()=>i),i)
  } finally {
    release()
    await job
  }
})

test('正式域名只排队高频读取，财务保存和发送消息不等锁，503 不在锁内重试', async () => {
  const names = []
  const queue = createLocalRequestQueue({ hostname: 'oa.example', shared: true, canceledError,
    locks: { request: async (name, options, callback) => { names.push(name); return callback() } },
    pause: () => assert.fail() })
  for (const [method,url] of [['patch','/translation-customer-finance/project/id/table'],
    ['post','/chat/direct/id/messages'],['get','/projects'],['post','/notifications/read-all']]) {
    await queue({method,url}, async () => 'ok')
  }
  assert.deepEqual(names, [])
  await queue({url:'/chat/sessions'}, async () => 'ok')
  const error = {response:{status:503,headers:{'retry-after':'1'}}}
  await assert.rejects(queue({url:'/notifications/unread-count'}, async () => {throw error}), e => e === error)
  assert.deepEqual(names,['xinshi-local-api-chat-catalog','xinshi-local-api-notifications'])
})
