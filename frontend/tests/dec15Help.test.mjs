import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { bidQualificationHelp, reportMissingHelp, reportReminderHelp, annotationDec15Help, weeklyShiftOrderHelp, catWorkflowHelp, consultationVolumeHelp } from '../src/utils/dec15OperationsHelp.js'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'
import { workReportHelpSections } from '../src/utils/workReportHelp.js'
import { chatNavigationHelpSections } from '../src/utils/chatNavigationHelp.js'

test('今天新增操作帮助接入对应模块和专用帮助入口', () => {
  for (const [path, title, expected] of [
    ['/data-analysis', '数据分析', [consultationVolumeHelp]],
    ['/sales-management', '销售/营销管理', [bidQualificationHelp]],
    ['/workbench', '工作台', [reportMissingHelp, reportReminderHelp]],
    ['/chat', '会话', [reportReminderHelp, weeklyShiftOrderHelp]],
    ['/annotation-details', '标注项目', [annotationDec15Help]],
    ['/translation-projects', '笔译项目', [catWorkflowHelp]],
  ]) {
    const sections = buildModuleHelp(path, title)
    for (const section of expected) assert.ok(sections.some(row => row.id === section.id), section.id)
    assert.equal(new Set(sections.map(row => row.id)).size, sections.length)
  }
  assert.ok(workReportHelpSections.includes(reportMissingHelp))
  assert.ok(workReportHelpSections.includes(reportReminderHelp))
  assert.ok(chatNavigationHelpSections.includes(reportReminderHelp))
  assert.ok(chatNavigationHelpSections.includes(weeklyShiftOrderHelp))
})

test('十七张操作截图真实存在且带有可理解的入口说明', () => {
  const images = [bidQualificationHelp, reportMissingHelp, reportReminderHelp, annotationDec15Help, weeklyShiftOrderHelp, catWorkflowHelp, consultationVolumeHelp].flatMap(row => row.images)
  assert.equal(images.length, 17)
  for (const image of images) {
    assert.ok(image.alt && image.caption)
    const bytes = readFileSync(new URL('../public' + image.src, import.meta.url))
    assert.ok(bytes.length > 1000, image.src)
    assert.deepEqual([...bytes.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10])
  }
  assert.match(reportMissingHelp.steps.join(''), /今日忽略.*恢复提醒/)
  assert.match(reportMissingHelp.steps.join(''), /正文仍沿用原查看权限/)
  assert.match(bidQualificationHelp.steps.join(''), /AI技术/)
  assert.match(annotationDec15Help.steps.join(''), /一条项目卡片/)
  assert.match(catWorkflowHelp.steps.join(''), /源、目标语种可同时留空/)
})
