import {pricingScopeHelp,annotationPreliminaryScopeHelp,recruitmentSubtypeHelp,projectSubtypeSelectionHelp,chatHeadingIdentityHelp} from '../src/utils/dec08PricingScopeHelp.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {existsSync,readFileSync} from 'node:fs'
import {dec08FinanceHelp,recruitmentSourceHelp,recruitmentLinkedSalaryHelp} from '../src/utils/dec08FinanceHelp.js'
import {dec08TranslationHelp} from '../src/utils/dec08TranslationHelp.js'
test('新增帮助的截图全部可访问且标明演示数据',()=>{
 const sections=[pricingScopeHelp,annotationPreliminaryScopeHelp,recruitmentSubtypeHelp,projectSubtypeSelectionHelp,chatHeadingIdentityHelp,...dec08FinanceHelp,recruitmentSourceHelp,recruitmentLinkedSalaryHelp,...dec08TranslationHelp]
 const ids=sections.map(section=>section.id)
 assert.equal(new Set(ids).size,ids.length)
 const images=sections.flatMap(section=>section.images||[])
 assert.ok(images.length>=30)
 for(const image of images){
  assert.ok(image.alt&&image.caption.includes('演示数据'),image.src)
  const file=new URL('../public'+image.src,import.meta.url)
  assert.ok(existsSync(file),image.src)
  assert.ok(readFileSync(file).length>2000,image.src)
 }
})
test('四类项目均有发票入口和互斥菜单图片，招聘帮助说明仅入职及单人单口径',()=>{
 const entries=dec08FinanceHelp.find(section=>section.id==='statement-customer-project-invoice')
 const menus=dec08FinanceHelp.find(section=>section.id==='finance-mode-exclusive-actions')
 for(const module of ['translation','interpretation','annotation','recruitment']){
  assert.ok(entries.images.some(image=>image.src.includes('entry-'+module)))
  assert.ok(menus.images.some(image=>image.src.includes(module+'-special')))
 }
 const text=recruitmentLinkedSalaryHelp.steps.join(' ')
 assert.match(text,/实际入职日期/);assert.match(text,/每人只计费一次/);assert.match(text,/保存薪资/)
})
