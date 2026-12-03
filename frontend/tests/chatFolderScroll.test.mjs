import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { reactive, ref, watch, nextTick } from 'vue'

const source = readFileSync(new URL('../src/components/chat/ChatSessionFolderTree.vue', import.meta.url), 'utf8')
test('目录更新不抢占滚动且保留展开状态', () => {
  assert.equal(source.includes('()=>reveal()'), false)
  assert.equal(source.includes('if (active) expanded.value = new Set()'), false)
  assert.ok(source.includes('expanded: [...expanded.value]'))
})

test('全部分组折叠展开函数位于 script setup 顶层作用域且支持持久化', () => {
  const scriptMatch = source.match(/<script setup>([\s\S]*?)<\/script>/)
  assert.ok(scriptMatch, 'should have <script setup>')
  const script = scriptMatch[1]
  // 确保 toggleAll 不被误嵌套在 toggleArchived 或其他函数体内
  assert.match(script, /\nfunction toggleAll\s*\(\)/)
  assert.doesNotMatch(script, /function toggleArchived\([^)]*\)\s*\{[^}]*function toggleAll/)
  // 确保 toggleAll 调用 persist() 持久化展开状态
  const toggleAllMatch = script.match(/\nfunction toggleAll\s*\(\)\s*\{([\s\S]*?)\n\}/)
  assert.ok(toggleAllMatch, 'should define top-level toggleAll')
  assert.ok(toggleAllMatch[1].includes('persist()'), 'toggleAll should persist expanded state')
  // 确保桌面端点击分组行名称可切换展开/折叠
  assert.match(source, /function openChild\(row\)\s*\{[\s\S]*?toggle\(row\.id\)/)
})
