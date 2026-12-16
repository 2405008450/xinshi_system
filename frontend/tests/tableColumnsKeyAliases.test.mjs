import assert from 'node:assert/strict'
import test from 'node:test'
import { effectScope, nextTick } from 'vue'
import { useTableColumns } from '../src/composables/useTableColumns.js'

const columns = ['orderNo', 'sourceFileName', 'clientShortName', 'emailSubjectPreview'].map((key) => ({ key }))
const defaults = ['orderNo', 'sourceFileName', 'clientShortName']
const options = {
  keyAliases: { projectName: 'sourceFileName' },
  legacyDefaultKeys: [['orderNo', 'projectName', 'clientShortName', 'removedManager']],
}
const storageKey = (user = 'user-1') => `table-columns:translation-alias-test:${user}`

function setup(t, stored) {
  const values = new Map([['user_id', 'user-1']])
  if (stored !== undefined) values.set(storageKey(), stored)
  const originalStorage = globalThis.localStorage
  globalThis.localStorage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  }
  const scope = effectScope()
  t.after(() => {
    scope.stop()
    if (originalStorage === undefined) delete globalThis.localStorage
    else globalThis.localStorage = originalStorage
  })
  const open = (overrides = options) => scope.run(() => useTableColumns('translation-alias-test', columns, defaults, overrides))
  return { values, open }
}

test('自定义配置迁移同数量字段键，并持久化去重结果', (t) => {
  const { values, open } = setup(t, JSON.stringify(['projectName', 'emailSubjectPreview']))
  assert.deepEqual(open().selectedKeys.value, ['sourceFileName', 'emailSubjectPreview'])
  assert.deepEqual(JSON.parse(values.get(storageKey())), ['sourceFileName', 'emailSubjectPreview'])
  values.set(storageKey(), JSON.stringify(['projectName', 'sourceFileName', 'emailSubjectPreview', 'removed']))
  assert.deepEqual(open().selectedKeys.value, ['sourceFileName', 'emailSubjectPreview'])
  assert.deepEqual(JSON.parse(values.get(storageKey())), ['sourceFileName', 'emailSubjectPreview'])
})

test('历史默认配置先映射再匹配，并恢复当前默认字段', (t) => {
  const { values, open } = setup(t, JSON.stringify(['orderNo', 'projectName', 'clientShortName', 'removedManager']))
  assert.deepEqual(open().selectedKeys.value, defaults)
  assert.deepEqual(JSON.parse(values.get(storageKey())), defaults)
})

test('按账号一次性迁移旧默认，主动取消新增列后刷新不再恢复它', async (t) => {
  const old = ['orderNo', 'sourceFileName']
  const { values, open } = setup(t, JSON.stringify(old))
  const versioned = { legacyDefaultKeys: [old], defaultsVersion: 'new-column' }
  const first = open(versioned)
  assert.deepEqual(first.selectedKeys.value, defaults)
  first.selectedKeys.value = old
  await nextTick()
  assert.deepEqual(open(versioned).selectedKeys.value, old)
  values.set('user_id', 'user-2')
  values.set(storageKey('user-2'), JSON.stringify(old))
  assert.deepEqual(open(versioned).selectedKeys.value, defaults)
  values.set('user_id', 'user-3')
  values.set(storageKey('user-3'), JSON.stringify(['sourceFileName']))
  assert.deepEqual(open(versioned).selectedKeys.value, ['sourceFileName'])
  values.set('user_id', 'user-4')
  const fresh = open(versioned)
  assert.deepEqual(fresh.selectedKeys.value, defaults)
  fresh.selectedKeys.value = old
  await nextTick()
  assert.deepEqual(open(versioned).selectedKeys.value, old)
})

test('全部取消不会因字段迁移而恢复默认，恢复默认可持久化', async (t) => {
  const { values, open } = setup(t, '[]')
  const settings = open()
  assert.deepEqual(settings.selectedKeys.value, [])
  settings.reset()
  await nextTick()
  assert.deepEqual(JSON.parse(values.get(storageKey())), defaults)
  settings.selectedKeys.value = []
  await nextTick()
  assert.deepEqual(open().selectedKeys.value, [])
})

test('迁移按用户隔离，刷新后保留各自自定义选择', async (t) => {
  const { values, open } = setup(t, JSON.stringify(['projectName']))
  assert.deepEqual(open().selectedKeys.value, ['sourceFileName'])
  values.set('user_id', 'user-2')
  const second = open()
  assert.deepEqual(second.selectedKeys.value, defaults)
  second.selectedKeys.value = ['emailSubjectPreview']
  await nextTick()
  assert.deepEqual(open().selectedKeys.value, ['emailSubjectPreview'])
  values.set('user_id', 'user-1')
  assert.deepEqual(open().selectedKeys.value, ['sourceFileName'])
})

test('无配置或损坏配置使用默认值，损坏配置清理', (t) => {
  const { values, open } = setup(t)
  assert.deepEqual(open().selectedKeys.value, defaults)
  for (const invalid of ['bad-json', '{}']) {
    values.set(storageKey(), invalid)
    assert.deepEqual(open().selectedKeys.value, defaults)
    assert.equal(values.has(storageKey()), false)
  }
})

test('未启用映射的模块继续过滤失效字段，不自动显示文件名', (t) => {
  const { values, open } = setup(t, JSON.stringify(['orderNo', 'projectName', 'emailSubjectPreview']))
  assert.deepEqual(open({}).selectedKeys.value, ['orderNo', 'emailSubjectPreview'])
  assert.deepEqual(JSON.parse(values.get(storageKey())), ['orderNo', 'emailSubjectPreview'])
})

test('一列拆分多列时保留用户其他选择，去重并持久化，全部隐藏仍保持', (t) => {
  const { values, open } = setup(t, JSON.stringify(['projectName', 'clientShortName', 'emailSubjectPreview']))
  const splitOptions = {keyAliases:{projectName:['sourceFileName','clientShortName']}}
  assert.deepEqual(open(splitOptions).selectedKeys.value, ['sourceFileName','clientShortName','emailSubjectPreview'])
  assert.deepEqual(JSON.parse(values.get(storageKey())), ['sourceFileName','clientShortName','emailSubjectPreview'])
  values.set(storageKey(), '[]')
  assert.deepEqual(open(splitOptions).selectedKeys.value, [])
})
