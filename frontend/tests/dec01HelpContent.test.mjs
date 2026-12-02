import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {consultationTranslationHelp,translationMotherHelp,statementMaterialsHelp,statementPendingHelp,linkedClockCorrectionHelp,dec01ModuleHelp} from '../src/utils/dec01HelpContent.js'
import {invoiceTaxHelpSection} from '../src/utils/nov30HelpContent.js'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'

test('今日帮助按入口分配，财务不会误入笔译建项说明',()=>{
 assert.ok(dec01ModuleHelp('/consultations').some(s=>s.id===consultationTranslationHelp.id))
 assert.ok(dec01ModuleHelp('/translation-details').some(s=>s.id===translationMotherHelp.id))
 const financeSections=dec01ModuleHelp('/finance-management/translation')
 assert.ok(financeSections.some(s=>s.id===statementMaterialsHelp.id))
 assert.ok(financeSections.some(s=>s.id===statementPendingHelp.id))
 assert.ok(!financeSections.some(s=>s.id===translationMotherHelp.id))
 assert.ok(dec01ModuleHelp('/workbench').some(s=>s.id===linkedClockCorrectionHelp.id))
 assert.ok(dec01ModuleHelp('/hr-management/attendance').some(s=>s.id===linkedClockCorrectionHelp.id))
 for(const path of ['/consultations','/translation-details','/finance-management/translation']){
  const sections=buildModuleHelp(path,'')
  assert.equal(sections.length,new Set(sections.map(s=>s.id)).size)
  assert.ok(sections.some(s=>dec01ModuleHelp(path).some(newSection=>newSection.id===s.id)))
 }
})

test('界面帮助的本批截图可读取，保留标题和放大说明',()=>{
 const sections=[consultationTranslationHelp,translationMotherHelp,statementMaterialsHelp,statementPendingHelp,linkedClockCorrectionHelp,invoiceTaxHelpSection]
 const images=sections.flatMap(s=>s.images).filter(i=>i.src.startsWith('/help/20261201/'))
 assert.equal(new Set(images.map(i=>i.src)).size,12)
 for(const image of images){
  const bytes=readFileSync(new URL('../public'+image.src,import.meta.url))
  assert.ok(bytes.length>1000,image.src)
  assert.equal(bytes.subarray(1,4).toString(),'PNG')
  assert.ok(image.alt&&image.caption)
 }
})

test('对账单帮助区分主体资料更新与金额重算',()=>{
 const text=statementMaterialsHelp.steps.join(' ')
 assert.match(text,/不是重新计算订单价格/)
 assert.match(text,/单据沿用生成时|对账单沿用生成时/)
 assert.match(consultationTranslationHelp.steps.join(' '),/保存草稿不等于发送/)
})
