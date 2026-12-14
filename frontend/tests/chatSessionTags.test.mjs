import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { ref, computed } from 'vue'

function mount(storage) {
  const source = readFileSync(new URL('../src/composables/useChatSessionTags.js', import.meta.url),'utf8')
  let serial = 0
  return runInNewContext(source.replace(/^import .*$/gm,'').replaceAll('export ', '') +
    ';({useChatSessionTags, useSessionTagFilter})', {
    ref, computed, createUuid: () => String(++serial),
    localStorage: { getItem: key => storage.get(key), setItem: (key,value) => storage.set(key,value) },
  })
}

test('会话彩色标签支持多选、跨会话修改、取消关联和按账号隔离', () => {
  const storage = new Map([['user_id','alice']])
  const app = mount(storage)
  const { tags, save, toggle, remove, bySession } = app.useChatSessionTags()
  const { matchedKeys, selected } = app.useSessionTagFilter()
  assert.equal(save('', '待跟进', '#2563eb', 'discussion:a'), '')
  assert.equal(save('', '紧急', '#be123c', 'discussion:b'), '')
  assert.ok(save('', ' 待跟进 ', '#2563eb', 'discussion:b'))
  const [a,b] = tags.value
  toggle(a.id, 'discussion:b')
  assert.equal(bySession.value.get('discussion:b').length, 2)
  selected.value=[a.id,b.id]
  assert.deepEqual([...matchedKeys.value], ['discussion:a','discussion:b'])
  toggle(a.id, 'discussion:b')
  save(a.id,'已处理','#047857','discussion:a')
  const persisted = mount(storage).useChatSessionTags()
  assert.equal(persisted.tags.value[0].name,'已处理')
  assert.equal(persisted.tags.value[0].color,'#047857')
  remove(b.id)
  assert.deepEqual([...matchedKeys.value], ['discussion:a'])
  assert.equal(bySession.value.has('discussion:b'), false)
  storage.set('user_id','bob')
  assert.equal(app.useChatSessionTags().tags.value.length,0)
  assert.equal(tags.value.length,1)
})
