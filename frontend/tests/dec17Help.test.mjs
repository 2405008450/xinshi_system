import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {incomingPaymentsHelp,incomingMatchingHelp,settlementAmountsHelp,statementInvoiceEntryHelp,chatDec17Help,projectContactSaveHelp} from '../src/utils/dec17OperationsHelp.js'

test('12月17日帮助接入对应业务与专用入口，章节去重',()=>{
  for(const [path,title,expected] of [
    ['/finance-management/translation','笔译财务',[incomingPaymentsHelp,incomingMatchingHelp,settlementAmountsHelp,statementInvoiceEntryHelp]],
    ['/finance-management/interpretation','口译财务',[incomingPaymentsHelp,settlementAmountsHelp]],
    ['/chat','会话',[chatDec17Help]],
    ['/translation-details','笔译项目',[projectContactSaveHelp,settlementAmountsHelp]],
    ['/annotation-details','标注项目',[settlementAmountsHelp]],
  ]){
    const sections=buildModuleHelp(path,title)
    for(const section of expected)assert.ok(sections.some(row=>row.id===section.id),section.id)
    assert.equal(new Set(sections.map(row=>row.id)).size,sections.length)
  }
  assert.ok(chatNavigationHelpSections.includes(chatDec17Help))
  assert.ok(financeWorkflowSections.includes(incomingPaymentsHelp))
  assert.ok(financeWorkflowSections.includes(statementInvoiceEntryHelp))
})

test('21张操作图有效，明确自动匹配边界及实际结算金额',()=>{
  const sections=[incomingPaymentsHelp,incomingMatchingHelp,settlementAmountsHelp,statementInvoiceEntryHelp,chatDec17Help,projectContactSaveHelp]
  const images=sections.flatMap(row=>row.images||[])
  assert.equal(images.length,21)
  assert.equal(new Set(images.map(row=>row.src)).size,images.length)
  for(const image of images){
    assert.ok(image.alt&&image.caption)
    const bytes=readFileSync(new URL('../public'+image.src,import.meta.url))
    assert.ok(bytes.length>1000,image.src)
    assert.deepEqual([...bytes.subarray(0,8)],[137,80,78,71,13,10,26,10])
  }
  assert.match(incomingPaymentsHelp.steps.join(''),/其余10个账户目前走人工匹配/)
  assert.match(incomingMatchingHelp.steps.join(''),/取消不写入/)
  assert.match(settlementAmountsHelp.paragraphs.join(''),/差额＝实际结算金额−原项目计费金额合计/)
  assert.match(chatDec17Help.paragraphs.join(''),/最新一条消息已读.*仍标红/)
})
