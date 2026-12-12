import test from 'node:test'
import assert from 'node:assert/strict'
import {applyAnnotationQuickDirection} from '../src/utils/annotationQuickDirections.js'
test('首次确认直接填写目标ID，保留原方向ID及地区信息',()=>{
  const row={id:'existing',mode:'direction',sourceLanguageId:'zh',targetLanguageId:'',regions:[{country:'CN'}]}
  const result=applyAnnotationQuickDirection([row],row,'zh','en')
  assert.equal(result.length,1)
  assert.deepEqual(result[0],{...row,targetLanguageId:'en'})
  assert.equal(row.targetLanguageId,'')
})
test('母订单多个目标逐项生成行，重复确认不重复添加',()=>{
  let rows=[{mode:'direction',sourceLanguageId:'zh',targetLanguageId:''}]
  rows=applyAnnotationQuickDirection(rows,rows[0],'zh','en')
  rows=applyAnnotationQuickDirection(rows,rows[0],'zh','fr')
  rows=applyAnnotationQuickDirection(rows,rows[0],'zh','fr')
  assert.deepEqual(rows.map(row=>row.targetLanguageId),['en','fr'])
  assert.ok(rows.every(row=>row.sourceLanguageId==='zh'&&!row.targetLanguageId.includes('→')))
})
test('子订单替换右侧目标，不追加方向，不混入其他行',()=>{
  const row={id:'child',mode:'direction',sourceLanguageId:'zh',targetLanguageId:'en'}
  const result=applyAnnotationQuickDirection([row],row,'zh','fr',true)
  assert.equal(result.length,1)
  assert.equal(result[0].id,'child')
  assert.equal(result[0].targetLanguageId,'fr')
})
test('空值、相同语种或过期上下文不写入方向',()=>{
  const row={mode:'direction',sourceLanguageId:'zh',targetLanguageId:''}
  assert.throws(()=>applyAnnotationQuickDirection([row],row,'zh','zh'))
  assert.throws(()=>applyAnnotationQuickDirection([row],row,'zh',''))
  assert.throws(()=>applyAnnotationQuickDirection([],row,'zh','en'))
  assert.throws(()=>applyAnnotationQuickDirection([row],row,'fr','en'))
})
