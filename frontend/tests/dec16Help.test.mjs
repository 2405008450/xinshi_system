import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {dispatchFlowHelp,chatDec16Help,financeDec16Help,reportDec16Help,projectContextDec16Help,paymentDec16Help} from '../src/utils/dec16OperationsHelp.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {workReportHelpSections} from '../src/utils/workReportHelp.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {customerManagementHelpSections} from '../src/utils/customerManagementHelp.js'
import {customerPrimaryManagerHelp} from '../src/utils/customerPrimaryManagerHelp.js'

test('12月16日补充帮助可从各业务入口访问且无重复章节',()=>{
  for(const [path,title,expected] of [
    ['/translation-details','笔译项目',[dispatchFlowHelp,paymentDec16Help]],
    ['/finance-management/translation','笔译财务',[financeDec16Help,paymentDec16Help]],
    ['/chat','会话',[chatDec16Help,projectContextDec16Help]],
    ['/workbench','工作台',[reportDec16Help,dispatchFlowHelp]],
    ['/annotation-details','标注项目',[projectContextDec16Help,paymentDec16Help]],
  ]){
    const sections=buildModuleHelp(path,title)
    for(const section of expected)assert.ok(sections.some(row=>row.id===section.id),section.id)
    assert.equal(new Set(sections.map(row=>row.id)).size,sections.length)
  }
  assert.ok(chatNavigationHelpSections.includes(chatDec16Help))
  assert.ok(workReportHelpSections.includes(reportDec16Help))
  assert.ok(financeWorkflowSections.includes(financeDec16Help))
  assert.ok(financeWorkflowSections.includes(paymentDec16Help))
})

test('本期帮助截图存在且指向真实PNG，关键新流程可查阅',()=>{
  const sections=[dispatchFlowHelp,chatDec16Help,financeDec16Help,reportDec16Help,paymentDec16Help,...customerManagementHelpSections,customerPrimaryManagerHelp]
  const images=new Map(sections.flatMap(row=>row.images||[]).filter(row=>row.src.startsWith('/help/20261216/')).map(row=>[row.src,row]))
  assert.ok(images.size>=30)
  for(const image of images.values()){
    assert.ok(image.alt&&image.caption)
    const bytes=readFileSync(new URL('../public'+image.src,import.meta.url))
    assert.ok(bytes.length>1000,image.src)
    assert.deepEqual([...bytes.subarray(0,8)],[137,80,78,71,13,10,26,10])
  }
  assert.match(dispatchFlowHelp.steps.join(''),/原项目日期.*隔天/)
  assert.match(paymentDec16Help.steps.join(''),/在客户支付截图下方展开并启用“中转后支付”，两处付款信息都须完整/)
  assert.match(reportDec16Help.steps.join(''),/07:00.*只保存草稿不算提交/)
})
