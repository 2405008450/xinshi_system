import test from 'node:test'
import assert from 'node:assert/strict'
import { createRenderer, h, reactive, nextTick } from 'vue'
import { createMailDraftStore, normalizeMailDraftFields, useMailDraftCache, validDraftRecipients, projectMailDraftKey } from '../src/composables/useMailDraftCache.js'

function fixture() {
  const rows = new Map()
  const storage = { getItem: key => rows.get(key) ?? null, setItem: (key, value) => rows.set(key, value), removeItem: key => rows.delete(key) }
  let user = 'a'
  let now = Date.parse('2026-10-26T08:00:00+08:00')
  const store = createMailDraftStore({ storage: () => storage, user: () => user, now: () => now })
  return { rows, storage, store, user: value => { user = value }, advance: value => { now += value } }
}

test('用户及业务对象隔离，旧编辑器不能写入新账号', () => {
  const f = fixture()
  f.store.save('project:1', { body: '草稿' }, { body: '默认' })
  const owner = f.store.storageKey()
  assert.equal(f.store.restore('project:1').fields.body, '草稿')
  assert.equal(f.store.restore('project:2'), null)
  f.user('b')
  assert.equal(f.store.restore('project:1'), null)
  f.store.save('project:1', { body: '泄漏' }, {}, owner)
  assert.equal(f.store.restore('project:1'), null)
  f.user('a')
  assert.equal(f.store.restore('project:1').fields.body, '草稿')
})

test('基线比较、恢复默认删除、发送成功清除', () => {
  const { store } = fixture()
  store.save('x', { body: '默认' }, { body: '默认' })
  assert.equal(store.restore('x'), null)
  store.save('x', { body: '编辑' }, { body: '默认' })
  assert.ok(store.restore('x'))
  store.save('x', { body: '默认' }, { body: '默认' })
  assert.equal(store.restore('x'), null)
  store.save('x', { body: '编辑' }, { body: '默认' })
  store.clear('x')
  assert.equal(store.restore('x'), null)
})

test('7 天有效期边界，未修改内容不会延长有效期，时间明确为 UTC+8', () => {
  const f = fixture()
  f.store.save('x', { body: '编辑' }, {})
  assert.equal(f.store.restore('x').savedAt, '2026-10-26T08:00:00+08:00')
  f.advance(7 * 86400000 - 1)
  f.store.save('x', { body: '编辑' }, {})
  assert.equal(f.store.restore('x').savedAt, '2026-10-26T08:00:00+08:00')
  f.advance(1)
  assert.equal(f.store.restore('x'), null)
})

test('最多保留 30 条，淘汰最旧草稿', () => {
  const f = fixture()
  for (let i = 0; i < 31; i++) {
    f.store.save(`x${i}`, { body: `${i}` }, {})
    f.advance(1000)
  }
  assert.equal(f.store.restore('x0'), null)
  assert.ok(f.store.restore('x30'))
  assert.equal(Object.keys(JSON.parse(f.rows.get('mail-drafts:a'))).length, 30)
})

test('同秒写入达到上限时保留新草稿，只缓存修改过的字段', () => {
  const f = fixture()
  for (let i = 0; i < 31; i++) f.store.save(`x${i}`, { body: `${i}`, subject: '系统主题' }, { subject: '系统主题' })
  assert.equal(f.store.restore('x0'), null)
  assert.deepEqual(f.store.restore('x30').fields, { body: '30' })
})

test('损坏内容、无效时间、禁用存储和容量不足均降级', () => {
  const f = fixture()
  for (const raw of ['{', 'null', '[]', '1', '{"x":{"savedAt":"invalid","fields":{}}}']) {
    f.rows.set('mail-drafts:a', raw)
    assert.equal(f.store.restore('x'), null)
  }
  const store = createMailDraftStore({ storage: () => { throw new Error('blocked') } })
  assert.doesNotThrow(() => { store.save('x', {}, {}); store.clear('x') })
  assert.equal(store.restore('x'), null)
  f.storage.setItem = () => { throw new Error('quota') }
  assert.doesNotThrow(() => f.store.save('x', { body: '编辑' }, {}))
})

test('咨询建项交接同一份图文与名单，写入失败时原草稿仍可恢复', () => {
  const { store, storage } = fixture()
  const original = 'consultation:new:first'
  const project = projectMailDraftKey('recruitment', 'one')
  const baseline = { body: '原文', bodyHtml: '<p>原文</p>', inlineImages: [], toUserIds: [] }
  store.save(original, { ...baseline, bodyHtml: '<p><strong>原文</strong></p>', toUserIds: ['a', 'b'] }, baseline)
  const entry = store.restore(original)
  assert.equal(entry.fields.body, '原文')
  assert.deepEqual(entry.fields.inlineImages, [])
  assert.deepEqual(validDraftRecipients(entry.fields, [{ id: 'b' }]), { toUserIds: ['b'] })
  const setItem = storage.setItem
  storage.setItem = () => { throw new Error('quota') }
  assert.equal(store.move(original, project), false)
  assert.deepEqual(store.restore(original), entry)
  storage.setItem = setItem
  assert.equal(store.move(original, project), true)
  assert.deepEqual(store.restore(project), entry)
  assert.equal(store.restore(original), null)
  assert.equal(store.restore('consultation:new:second'), null)
})

test('图片 ID 与元数据保留，临时 Blob 地址不持久化且不触发伪修改', () => {
  const fields = src => ({ body: '文字', html: `<p>文字</p><img src="${src}" data-mail-image-id="123">`, images: [{ id: '123' }] })
  const { store } = fixture()
  store.save('x', fields('blob:first'), fields('blob:second'))
  assert.equal(store.restore('x'), null)
  assert.equal(normalizeMailDraftFields(fields('blob:abc')).html, '<p>文字</p><img src="" data-mail-image-id="123">')
})

test('400ms 防抖、关闭立即落盘、暂停后重置不覆盖、清除不复活、卸载落盘', async () => {
  const f = fixture()
  globalThis.localStorage = f.storage
  f.storage.setItem('user_id', 'qa')
  let cache
  const form = reactive({ body: '默认' })
  const renderer = createRenderer({ createElement: () => ({}), insert() {}, remove() {}, setElementText() {}, patchProp() {} })
  const cloud={readCloudDraft:async()=>null,queueCloudDraft:()=>{},clearCloudDraft:()=>{},cloudDraftStatus:()=>({state:'local',error:''})}
  const app = renderer.createApp({ setup() { cache = useMailDraftCache(undefined,{cloud}); return () => h('div') } })
  app.mount({})
  try {
    cache.track('x', () => ({ ...form }), { ...form })
    form.body = '编辑'
    assert.equal(f.rows.has('mail-drafts:qa'), false)
    await new Promise(resolve => setTimeout(resolve, 450))
    assert.equal(cache.restore('x').fields.body, '编辑')
    form.body = '关闭前编辑'
    cache.pause()
    form.body = ''
    assert.equal(cache.restore('x').fields.body, '关闭前编辑')
    form.body = '重开编辑'
    cache.track('x', () => ({ ...form }), { body: '默认' })
    cache.clear()
    cache.pause()
    assert.equal(cache.restore('x'), null)
    cache.track('x', () => ({ ...form }), { body: '默认' })
    form.body = '卸载前编辑'
  } finally { app.unmount(); delete globalThis.localStorage }
  assert.equal(JSON.parse(f.rows.get('mail-drafts:qa')).x.fields.body, '卸载前编辑')
})

test('邮件云端恢复不覆盖晚输入，空白副窗关闭不清除远端，发送后同步清除',async()=>{
 const f=fixture();globalThis.localStorage=f.storage;f.storage.setItem('user_id','qa')
 let cache,resolve;const writes=[],clears=[],form=reactive({body:'默认',toUserIds:[]})
 const cloud={readCloudDraft:()=>new Promise(done=>resolve=done),queueCloudDraft:(...args)=>writes.push(args),clearCloudDraft:(...args)=>clears.push(args),cloudDraftStatus:()=>({state:'synced',error:''})}
 const renderer=createRenderer({createElement:()=>({}),insert(){},remove(){},setElementText(){},patchProp(){}})
 const app=renderer.createApp({setup(){cache=useMailDraftCache(undefined,{cloud});return()=>h('div')}});app.mount({})
 const settle=async()=>{await nextTick();await Promise.resolve();await nextTick()}
 try{
  cache.track('x',()=>({...form}),{...form},fields=>Object.assign(form,fields));await settle();cache.pause();resolve({payload:null,revision:0});await settle();assert.equal(writes.length,0)
  cache.track('x',()=>({...form}),{...form},fields=>Object.assign(form,fields));await settle();const now=new Date().toISOString();resolve({payload:{fields:{body:'云端正文',toUserIds:null},savedAt:now},updated_at:now,revision:1});await settle()
  assert.equal(form.body,'云端正文');assert.deepEqual([...form.toUserIds],[])
  cache.clear();await settle();assert.equal(clears.length,1)
  cache.track('y',()=>({...form}),{...form},fields=>Object.assign(form,fields));await settle();form.body='当前输入';resolve({payload:{fields:{body:'旧响应'},savedAt:now},updated_at:now,revision:1});await settle();assert.equal(form.body,'当前输入')
 }finally{app.unmount();await settle();delete globalThis.localStorage}
})
