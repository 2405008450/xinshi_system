import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { createRenderer, defineComponent, h, reactive, ref, onMounted } from 'vue'
import { createFilterSessionStore } from '../src/utils/filterSessionStore.js'

const require = createRequire(import.meta.url)
const source = readFileSync(new URL('../src/composables/useFilterSession.js', import.meta.url), 'utf8')
  .replace("from 'vue'", `from '${pathToFileURL(require.resolve('vue')).href}'`)
  .replace("from '@/utils/filterSessionStore'", `from '${new URL('../src/utils/filterSessionStore.js', import.meta.url).href}'`)
const { useFilterSession, useFilterSessionReset, installFilterSessions } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
const renderer = createRenderer({
  createElement: type => ({ type, children: [] }), createText: text => ({ text }), createComment: text => ({ text }),
  insert: (child, parent) => parent.children.push(child), remove() {}, setText() {}, setElementText() {},
  parentNode: () => null, nextSibling: () => null, patchProp() {},
})

test('筛选快照按范围独立，支持日期，读取修改不污染保存值', () => {
  const store = createFilterSessionStore(), date = new Date('2026-12-03T00:00:00+08:00')
  store.write('a', { filters: { keyword: '英语', dates: [date] } })
  store.write('b', { filters: { keyword: '日语' } })
  const value = store.read('a', 'filters'); value.keyword = '修改'; value.dates[0].setTime(0)
  assert.equal(store.read('a', 'filters').keyword, '英语')
  assert.equal(store.read('a', 'filters').dates[0].getTime(), date.getTime())
  assert.equal(store.read('b', 'filters').keyword, '日语')
  store.clear(); assert.equal(store.has('a', 'filters'), false)
})

test('销毁重建前恢复查询条件与页码，重置保留业务默认；退出后不复活旧条件', () => {
  globalThis.localStorage = { getItem: key => key === 'user_id' ? 'qa' : null }
  globalThis.location = { pathname: '/resource' }
  globalThis.window = new EventTarget()
  let before, after, current, requested
  const stop = installFilterSessions({ beforeEach(fn) { before = fn; return () => {} }, afterEach(fn) { after = fn; return () => {} } })
  const Screen = defineComponent({ setup() {
    const filters = reactive({ keyword: '', manager: 'self', dates: [] }), page = ref(1), editForm = reactive({ text: '未保存业务内容' })
    useFilterSession('test-screen', { filters, page })
    const reset = useFilterSessionReset('test-screen')
    current = { filters, page, reset, editForm }
    onMounted(() => { requested = { keyword: filters.keyword, manager: filters.manager, page: page.value } })
    return () => h('div')
  } })
  let app = renderer.createApp(Screen); app.mount({ children: [] })
  current.filters.keyword = '英语'; current.filters.dates = [new Date('2026-12-03T08:00:00+08:00')]; current.page.value = 3
  before({ path: '/other' }, { path: '/resource' })
  // 原页面的 route watcher 在导航提交时改写值，也不能覆盖离开前的快照。
  current.filters.keyword = 'route watcher'
  app.unmount(); location.pathname = '/other'; after()
  location.pathname = '/resource'; app = renderer.createApp(Screen); app.mount({ children: [] }); after()
  assert.deepEqual(requested, { keyword: '英语', manager: 'self', page: 3 })
  assert.ok(current.filters.dates[0] instanceof Date)
  current.reset(); assert.equal(current.filters.keyword, ''); assert.equal(current.filters.manager, 'self'); assert.equal(current.page.value, 1)
  assert.equal(current.editForm.text, '未保存业务内容')
  current.filters.keyword = '退出前'; window.dispatchEvent(new Event('auth-session-clearing')); app.unmount()
  app = renderer.createApp(Screen); app.mount({ children: [] })
  assert.equal(current.filters.keyword, '')
  app.unmount(); stop()
})

test('相同列表组件的不同分组分别恢复；重置一个条件不影响其他条件', () => {
  globalThis.localStorage = { getItem: () => 'qa-groups' }
  globalThis.location = { pathname: '/statements' }; globalThis.window = new EventTarget()
  const current = new Map(), stop = installFilterSessions({ beforeEach() { return () => {} }, afterEach() { return () => {} } })
  const Group = defineComponent({ props: ['required'], setup(props) {
    const keyword = ref(''), dates = ref(['2026-12']); useFilterSession('statement-group', { keyword, dates })
    current.set(props.required, { keyword, dates, reset: useFilterSessionReset('statement-group') })
    return () => h('div')
  } })
  const Root = () => h('section', [h(Group, { required: true, key: 'required' }), h(Group, { required: false, key: 'optional' })])
  let app = renderer.createApp(Root); app.mount({ children: [] })
  current.get(true).keyword.value = '客户甲'; current.get(false).keyword.value = '客户乙'; app.unmount()
  app = renderer.createApp(Root); app.mount({ children: [] })
  assert.equal(current.get(true).keyword.value, '客户甲'); assert.equal(current.get(false).keyword.value, '客户乙')
  current.get(true).dates.value = ['2026-11']; current.get(true).reset(['keyword'])
  assert.equal(current.get(true).keyword.value, ''); assert.deepEqual(current.get(true).dates.value, ['2026-11'])
  assert.equal(current.get(false).keyword.value, '客户乙'); app.unmount(); stop()
})
