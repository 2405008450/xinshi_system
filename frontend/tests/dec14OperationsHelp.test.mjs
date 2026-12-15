import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { salesOperationsHelp, reportStatisticsHelp, annotationProgressLayoutHelp, subClientInvoiceTitlesHelp } from '../src/utils/dec14OperationsHelp.js'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'
import { workReportHelpSections } from '../src/utils/workReportHelp.js'
import { customerManagementHelpSections } from '../src/utils/customerManagementHelp.js'
import { hiddenNavigationHelp } from '../src/utils/hiddenNavigationHelp.js'

test('各业务帮助入口接入对应专题，财务不会出现招投标操作', () => {
  for (const [path, title, section] of [
    ['/sales-management', '销售/营销管理', salesOperationsHelp],
    ['/workbench', '工作台', reportStatisticsHelp],
    ['/annotation-details', '标注项目', annotationProgressLayoutHelp],
    ['/clients', '客户管理', subClientInvoiceTitlesHelp],
  ]) assert.ok(buildModuleHelp(path, title).some(row => row.id === section.id), path)
  assert.ok(workReportHelpSections.includes(reportStatisticsHelp))
  assert.ok(customerManagementHelpSections.includes(subClientInvoiceTitlesHelp))
  assert.ok(!buildModuleHelp('/finance-management', '财务').some(row => row.id === salesOperationsHelp.id))
})

test('操作帮助图片存在并说明入口、口径和保存步骤', () => {
  const sections = [salesOperationsHelp, reportStatisticsHelp, annotationProgressLayoutHelp, subClientInvoiceTitlesHelp, hiddenNavigationHelp]
  const images = sections.flatMap(section => section.images).filter(image => image.src.startsWith('/help/20261214/'))
  assert.equal(images.length, 13)
  for (const image of images) {
    assert.ok(image.alt && image.caption)
    const bytes = readFileSync(new URL('../public' + image.src, import.meta.url))
    assert.ok(bytes.length > 1000, image.src)
    assert.deepEqual([...bytes.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10])
  }
  assert.match(reportStatisticsHelp.steps.join(''), /未填不计入分母/)
  assert.match(reportStatisticsHelp.steps.join(''), /刷新统计/)
  assert.match(salesOperationsHelp.steps.join(''), /保存说明/)
  assert.match(subClientInvoiceTitlesHelp.steps.join(''), /保存开票信息/)
})
