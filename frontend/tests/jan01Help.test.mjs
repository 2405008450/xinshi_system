import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { financeWorkflowSections } from '../src/utils/financeWorkflowHelp.js'
import { workReportHelpSections } from '../src/utils/workReportHelp.js'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'

test('费用、实收、水单和报告的按钮说明与截图可从帮助入口读取', () => {
  const files = new Set()
  for (const [sections, ...labels] of [
    [financeWorkflowSections, '分多笔登记全款', '新增一笔实收', '预览同步', '恢复自动汇总', '部分中转截图缺失', '查看本次提取过程', '子会话首批通知对象'],
    [buildModuleHelp('/finance-management/translation', '笔译财务'), '分多笔登记全款', '保留母单调整'],
    [workReportHelpSections, '全部展开', '全部收起', '展开详情']
  ]) {
    for (const label of labels) assert.ok(JSON.stringify(sections).includes(label), label)
    for (const img of sections.flatMap(section => section.images || [])) {
      if (!img.src?.startsWith('/help/20270101/')) continue
      assert.ok(img.alt && img.caption)
      const bytes = readFileSync(new URL('../public' + img.src, import.meta.url))
      assert.equal(bytes.subarray(0,8).toString('hex'), '89504e470d0a1a0a')
      files.add(img.src.split('/').pop())
    }
  }
  assert.deepEqual([...files].sort(), readdirSync(new URL('../public/help/20270101/', import.meta.url)).sort())
  assert.equal(files.size, 18)
})
