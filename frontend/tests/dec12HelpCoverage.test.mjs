import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'
import { chatNavigationHelpSections } from '../src/utils/chatNavigationHelp.js'
import { workReportHelpSections } from '../src/utils/workReportHelp.js'
import { financeWorkflowSections } from '../src/utils/financeWorkflowHelp.js'

function findSection(sections, id) {
  const matches = sections.filter(section => section.id === id)
  assert.equal(matches.length, 1, id)
  return matches[0]
}

function checkImages(sections, files) {
  const images = sections.flatMap(section => section.images || [])
  for (const file of files) {
    const src = '/help/20261212/' + file + '.png'
    const image = images.find(item => item.src === src)
    assert.ok(image?.alt && image?.caption, src)
    const bytes = readFileSync(new URL('../public' + src, import.meta.url))
    assert.equal(bytes.subarray(1, 4).toString(), 'PNG', src)
    assert.ok(bytes.length > 1000, src)
  }
}

test('笔译和新咨询共用路径与统计帮助，已有项目导入只出现在笔译', () => {
  const translation = buildModuleHelp('/translation-details', '笔译项目管理')
  const consultation = buildModuleHelp('/consultations', '新咨询')
  for (const sections of [translation, consultation]) {
    const counts = findSection(sections, 'translation-document-count-options')
    assert.match(counts.steps.join(' '), /计入 Excel 隐藏内容/)
    assert.match(counts.steps.join(' '), /页眉页脚/)
    checkImages([counts], ['consultation-count-single', 'consultation-count-folder', 'translation-small-pages'])
    checkImages([findSection(sections, 'translation-single-source-modes')], ['translation-single-multiple', 'translation-single-pages'])
    checkImages([findSection(sections, 'translation-path-preview-remove-clear')], ['path-preview-local-clear', 'path-preview-unc-delete'])
    const metrics = findSection(sections, 'translation-suborder-cell-metrics')
    assert.match(metrics.steps.join(' '), /多种口径/)
    assert.match(metrics.steps.join(' '), /按已有统计显示/)
    checkImages([metrics], ['suborder-cell-metrics', 'suborder-cell-paste'])
  }
  const batch = findSection(translation, 'translation-existing-folder-import')
  assert.match(batch.steps.join(' '), /查看全部子订单/)
  checkImages([batch], ['suborder-manager-counts', 'suborder-missing-counts'])
  checkImages([batch], ['translation-batch-counts', 'translation-batch-manager', 'translation-supplement-after-import', 'translation-small-entry', 'translation-small-instructions'])
  checkImages([findSection(translation, 'translation-ai-platform')], ['ai-sync-files', 'ai-sync-config', 'ai-sync-progress'])
  for (const sections of [consultation, buildModuleHelp('/finance-management/translation', '财务管理')]) {
    assert.ok(!sections.some(section => [batch.id, 'translation-ai-platform'].includes(section.id)))
  }
})

test('聊天、工作报告与标注项目的帮助能从各自入口查阅并放大演示图', () => {
  for (const sections of [chatNavigationHelpSections, buildModuleHelp('/chat', '会话')]) {
    checkImages([findSection(sections, 'chat-development-subtask')], ['chat-development-subtask-project', 'chat-development-subtask-form'])
    checkImages([findSection(sections, 'chat-ai-platform')], ['chat-ai-platform'])
  }
  checkImages([findSection(workReportHelpSections, 'report-development')], [
    'report-development-mine', 'report-development-all', 'report-development-keep-content', 'report-type-keep-content'
  ])
  const annotation = buildModuleHelp('/annotation-projects', '标注项目')
  checkImages([findSection(annotation, 'annotation-language-evaluation')], ['annotation-evaluation'])
  checkImages([findSection(annotation, 'annotation-transcription-comparison')], ['annotation-transcription-comparison', 'annotation-transcription-chart'])
})

test('工作报告的休息时间、工作时间请假与内容检索含实际步骤和对应示例', () => {
  const entry = findSection(workReportHelpSections, 'report-meal-work-time-leave')
  const search = findSection(workReportHelpSections, 'report-snapshot-content-filter')
  assert.match(entry.steps.join(' '), /最多 20 段/)
  assert.match(entry.steps.join(' '), /休息时间超过 60 分钟/)
  assert.match(search.paragraphs.join(' '), /工作时间请假的起止时间和理由/)
  checkImages([entry], ['report-dinner-work-time-leave', 'report-rest-time'])
  checkImages([search], ['report-full-content-search', 'report-leave-search'])
})

test('四类财务项目的客户经理筛选在六个入口均有对应截图', () => {
  for (const module of ['translation', 'interpretation', 'annotation', 'recruitment']) {
    const sections = buildModuleHelp('/finance-management/' + module, '财务管理')
    const files = ['main', 'quotation', 'statement', 'special', 'invoice', 'audit'].map(view => 'finance-manager-' + module + '-' + view + '-either')
    for (const chapters of [sections, financeWorkflowSections]) {
      findSection(chapters, 'finance-audit-effective-period')
      checkImages(chapters, [...files, 'ledger-bottom-compact-' + module, 'ledger-manager-basis',
        'finance-total-auto-incl', 'finance-total-auto-zero', 'finance-total-default-basis', 'finance-total-view-warning'])
    }
  }
})
