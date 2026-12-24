import test from 'node:test'
import assert from 'node:assert/strict'
import {readdirSync, readFileSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {invoiceLifecycleHelp} from '../src/utils/invoiceLifecycleHelp.js'
import {customerPrimaryManagerHelp} from '../src/utils/customerPrimaryManagerHelp.js'

test('12月21日操作入口及演示截图可从对应帮助访问', () => {
  const pages = [
    [buildModuleHelp('/recruitment-details','招聘项目'), '指定月份生成子订单', '调整子订单月份'],
    [buildModuleHelp('/interpretation-details','口译项目'), '确认调整'],
    [chatNavigationHelpSections, '@部门', '项目计费金额', '仅本会话成员'],
    [customerPrimaryManagerHelp, '新咨询带入', '历史姓名'],
    [financeWorkflowSections, '查已有付款登记', '代为匹配', '查看排队截图', '客户名最接近', '再加载 10 条', '客户经理支付截图及备注', '已人工登记付款（待流水进账核对）'],
    [invoiceLifecycleHelp, '需求收到回执', '确认已红冲']
  ]
  for (const [page,...buttons] of pages) {
    for (const button of buttons) assert.ok(JSON.stringify(page).includes(button), button)
  }
  const root = new URL('../public/help/20261221/',import.meta.url)
  const files = new Set([...JSON.stringify(pages).matchAll(/\/help\/20261221\/([a-z-]+\.png)/g)].map(m=>m[1]))
  assert.deepEqual([...files].sort(), readdirSync(root).sort())
  for (const file of files) assert.equal(readFileSync(new URL(file,root)).subarray(0,8).toString('hex'),'89504e470d0a1a0a')
})
