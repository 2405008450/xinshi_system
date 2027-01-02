import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { financeWorkflowSections } from '../src/utils/financeWorkflowHelp.js'
import { chatNavigationHelpSections } from '../src/utils/chatNavigationHelp.js'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'

test('进账、付款复核及会话提醒帮助入口与按钮截图完整', () => {
  const files = new Set()
  for (const sections of [financeWorkflowSections, buildModuleHelp('/finance-management/translation', '笔译财务')]) {
    for (const label of ['继续提取未完成截图','查看排队截图','恢复覆盖前的值','返回前三推荐','查看已核对','在原子会话中补充通知']) {
      assert.ok(JSON.stringify(sections).includes(label), label)
    }
    for (const img of sections.flatMap(s => s.images || [])) {
      if (!img.src?.startsWith('/help/20270102/')) continue
      assert.ok(img.alt && img.caption)
      const bytes = readFileSync(new URL('../public' + img.src, import.meta.url))
      assert.equal(bytes.subarray(0,8).toString('hex'), '89504e470d0a1a0a')
      files.add(img.src.split('/').pop())
    }
  }
  for (const sections of [chatNavigationHelpSections, buildModuleHelp('/chat','会话')]) {
    assert.ok(sections.some(s => s.id === 'incoming-supplement-notice' && s.images.length === 2))
  }
  assert.deepEqual([...files].sort(), readdirSync(new URL('../public/help/20270102/', import.meta.url)).sort())
  assert.equal(files.size, 10)
})
