import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,readdirSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {workReportHelpSections} from '../src/utils/workReportHelp.js'

test('开发项目、财务和会话的帮助入口可用，截图与说明一一对应',()=>{
  const files=new Set()
  for (const [sections,...labels] of [
    [buildModuleHelp('/development-details','开发/AI项目管理'),'新增开发/AI项目','修改原因','保存并记录'],
    [buildModuleHelp('/consultations','新咨询管理'),'关联已有订单'],
    [buildModuleHelp('/finance-management/development','财务管理'),'有无进账流水','小时'],
    [buildModuleHelp('/chat','会话'),'确认转发'],
    [chatNavigationHelpSections,'重试未成功项','进账子会话'],
    [workReportHelpSections,'DP 订单'],
    [financeWorkflowSections,'重新加载记录','有无付款水单','折叠全部状态','固定订单号和客户简称']
  ]) {
    for (const label of labels) assert.ok(JSON.stringify(sections).includes(label),label)
    for(const img of sections.flatMap(s=>s.images||[])){
      if(!img.src?.startsWith('/help/20261229/'))continue
      assert.ok(img.alt && img.caption)
      assert.equal(readFileSync(new URL('../public'+img.src,import.meta.url)).subarray(1,4).toString(),'PNG')
      files.add(img.src.split('/').pop())
    }
  }
  assert.deepEqual([...files].sort(),readdirSync(new URL('../public/help/20261229/',import.meta.url)).sort())
  assert.equal(files.size,20)
})
