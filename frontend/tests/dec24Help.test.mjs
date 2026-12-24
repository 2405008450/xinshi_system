import test from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { chatNavigationHelpSections } from '../src/utils/chatNavigationHelp.js'
import { financeWorkflowSections } from '../src/utils/financeWorkflowHelp.js'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'

test('排班、未读提及、付款、对账和进账核对的按钮演示均可访问', () => {
  const finance = JSON.stringify(financeWorkflowSections)
  const chat = JSON.stringify(chatNavigationHelpSections)
  for (const label of ['显示有子订单的母订单单价', '中转付款时间', '同额付款登记', '核对说明', '新规则比对', '提交说明', '打开内部财务群', '待流水进账核对']) {
    assert.ok(finance.includes(label), label)
  }
  for (const label of ['正在切换子会话', '打开内部财务群', '新规则比对', '全部已读', '展开其余 N 人', '全部标为已读（含子订单）', '提及我', '按班次', '按部门']) {
    assert.ok(chat.includes(label), label)
  }
  assert.ok(buildModuleHelp('/finance','财务管理').some(row => row.id === 'dec24-incoming'))
  const root = new URL('../public/help/20261224/', import.meta.url)
  const images = [...financeWorkflowSections, ...chatNavigationHelpSections]
    .flatMap(row => row.images || []).filter(image => image.src.startsWith('/help/20261224/'))
  const names = [...new Set(images.map(image => image.src.split('/').pop()))]
  assert.deepEqual(names.sort(), readdirSync(root).sort())
  assert.equal(names.length, 29)
  for (const image of images) {
    assert.ok(image.alt && image.caption)
    const bytes = readFileSync(new URL('../public' + image.src, import.meta.url))
    assert.equal(bytes.subarray(1, 4).toString(), 'PNG')
  }
})
