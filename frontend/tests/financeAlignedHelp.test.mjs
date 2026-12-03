import test from 'node:test'
import assert from 'node:assert/strict'
import {existsSync,readFileSync} from 'node:fs'
import {financeAlignedHelp,alignedModuleHelp,attendanceGroupingHelp} from '../src/utils/financeAlignedHelp.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'

test('财务完整帮助和各业务帮助均可访问新窗口操作',()=>{
 for(const section of financeAlignedHelp){
  assert.ok(financeWorkflowSections.some(row=>row.id===section.id))
  for(const module of ['interpretation','annotation','recruitment']){
   assert.ok(alignedModuleHelp(`/finance-management/${module}`,'财务').some(row=>row.id===section.id))
  }
 }
 assert.ok(buildModuleHelp('/workbench','工作台').some(row=>row.id===attendanceGroupingHelp.id))
})

test('帮助所引用的按钮操作截图均存在，财务帮助保留章节图片',()=>{
 const sections=[...financeAlignedHelp,attendanceGroupingHelp]
 const images=sections.flatMap(row=>row.images||[])
 assert.ok(images.length>=16)
 for(const image of images){
  assert.ok(existsSync(new URL(`../public${image.src}`,import.meta.url)),image.src)
  assert.ok(image.caption.includes('演示数据'))
 }
 const template=readFileSync(new URL('../src/components/common/FinanceWorkflowHelp.vue',import.meta.url),'utf8')
 assert.ok(template.includes('...(section.images||[])'))
})
