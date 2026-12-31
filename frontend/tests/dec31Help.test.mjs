import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'
import { chatNavigationHelpSections } from '../src/utils/chatNavigationHelp.js'
import { financeWorkflowSections } from '../src/utils/financeWorkflowHelp.js'
import { meetingWorkbenchHelpSections } from '../src/utils/meetingWorkbenchHelp.js'
import { workReportHelpSections } from '../src/utils/workReportHelp.js'

test('建项、进账、会议和日报帮助覆盖当前按钮，截图可读取', () => {
  const dir = new URL('../public/help/20261231/', import.meta.url)
  const files = new Set()
  for (const [sections, ...labels] of [
    [buildModuleHelp('/consultations', '新咨询管理'), '确认建项', '确认并关联所选项目'],
    [buildModuleHelp('/development-details', '开发/AI项目'), '任务承担人均可多选'],
    [chatNavigationHelpSections, '有未读提及', '查看会议及回执'],
    [financeWorkflowSections, '关联与匹配明细', '加载候选', '导入截图文件'],
    [meetingWorkbenchHelpSections, '开始会议', '清除格式', '应用给本议程所有人'],
    [workReportHelpSections, '查看超时报告', '返回全部报告']
  ]) {
    const text = JSON.stringify(sections)
    for (const label of labels) assert.ok(text.includes(label), label)
    assert.doesNotMatch(text, /确认咨询不会自动创建开发|客户支付截图和信实收款截图分别填写/)
    for (const img of sections.flatMap(s => s.images || [])) {
      if (!img.src?.startsWith('/help/20261231/')) continue
      const name = img.src.split('/').pop()
      assert.ok(img.caption && img.alt)
      assert.equal(readFileSync(new URL(name, dir)).subarray(1, 4).toString(), 'PNG')
      files.add(name)
    }
  }
  assert.deepEqual([...files].sort(), readdirSync(dir).sort())
  assert.equal(files.size, 14)
})
