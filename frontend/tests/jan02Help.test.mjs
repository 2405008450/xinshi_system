import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { financeWorkflowSections } from '../src/utils/financeWorkflowHelp.js'
import { chatNavigationHelpSections } from '../src/utils/chatNavigationHelp.js'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'

test('进账、付款复核及会话提醒帮助入口与按钮截图完整', () => {
  const files = new Set()
  for (const sections of [financeWorkflowSections, buildModuleHelp('/finance-management/translation', '笔译财务')]) {
    for (const label of ['继续提取未完成截图','查看排队截图','恢复覆盖前的值','返回前三推荐','候选项目 · 系统已核对','候选项目 · 人工已核对','在原子会话中补充通知']) {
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

test('会话、人才概览和进账帮助使用最新按钮及演示截图', () => {
  const files = new Set()
  for (const [sections, id, label] of [
    [chatNavigationHelpSections,'chat-icons-restore','管理导航 · 排序与隐藏'],
    [buildModuleHelp('/chat','会话'),'chat-icons-restore','开发笔记'],
    [buildModuleHelp('/resource/talent-overview','人才概览'),'talent-overview-pages','10、20 或 50'],
    [financeWorkflowSections,'incoming-top-candidates','本笔流水']
  ]) {
    const section = sections.find(s => s.id === id)
    assert.ok(section && JSON.stringify(section).includes(label), id)
    for (const {src,alt,caption} of section.images) {
      if (!src.startsWith('/help/20270103/')) continue
      assert.ok(alt && caption)
      assert.equal(readFileSync(new URL('../public'+src,import.meta.url)).subarray(0,8).toString('hex'),'89504e470d0a1a0a')
      files.add(src.split('/').pop())
    }
  }
  assert.equal(files.size,7)
  assert.deepEqual([...files].sort(),readdirSync(new URL('../public/help/20270103/',import.meta.url)).sort())
})
