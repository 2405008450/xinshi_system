import test from 'node:test'
import assert from 'node:assert/strict'
import {pendingFileOrderTab,prepareMotherOrderCreation} from '../src/utils/translationMotherOrderCreation.js'
import {pendingChildRows} from '../src/utils/translationChildSubmission.js'

test('单方向母订单清除旧开关及孤立预填资料，不生成文件子单',()=>{
  const form={sourceFileName:'原文.pdf',languagePair:'中文→韩语',createWithSubOrders:true,folderRoot:true,
    initialSubOrderNamesText:'',wordCountSubOrderCount:1,wordCountMatrixSource:'suborder_aggregate',pendingSubOrderDetails:{'001':{languagePair:'中文→英语'}},
    initialSubOrderNames:['旧文件.pdf'],initialFolderImport:{},initialSubOrderDetails:{'001':{}},
    wordCountMatrix:{company:{words:100}}}
  assert.equal(prepareMotherOrderCreation(form),true)
  assert.deepEqual(pendingChildRows(form),[])
  assert.equal(form.createWithSubOrders,false)
  assert.equal(form.folderRoot,false)
  assert.equal(form.wordCountSubOrderCount,0)
  assert.equal(form.wordCountMatrixSource,'project')
  for(const key of ['initialSubOrderNames','initialFolderImport','initialSubOrderDetails'])assert.equal(key in form,false)
  assert.equal(form.wordCountMatrix.company.words,100)
})

test('多方向母订单只生成所选方向，保留各方向统计，过滤旧文件及嵌套明细',()=>{
  const form={sourceFileName:'原文.pdf',languagePair:'中文→韩语；中文→法语',wordCountMatrix:{company:{words:100}},
    pendingSubOrderDetails:{'001':{languagePair:'中文→英语；中文→日语',subProjectName:'旧文件.pdf',folderInfo:{},wordCountMatrix:{company:{words:80}}},'001.001':{languagePair:'中文→英语'},'003':{}}}
  assert.equal(prepareMotherOrderCreation(form),true)
  const rows=pendingChildRows(form)
  assert.deepEqual(rows.map(row=>row.id),['001','002'])
  assert.deepEqual(rows.map(row=>row.languagePair),['中文→韩语','中文→法语'])
  assert.ok(rows.every(row=>row.subProjectName==='原文.pdf'&&!row.folderInfo))
  assert.deepEqual(rows.map(row=>row.wordCountMatrix.company.words),[80,100])
})

test('实际待建文件、文件夹与编辑态不清空，不改变其他入口保存资料',()=>{
  for(const [form,tab] of [
    [{initialSubOrderNamesText:'a.pdf',pendingSubOrderDetails:{'001':{remarks:'已填内容'}}},'suborders'],
    [{pendingFolderImport:{rootPath:'D:\\项目',entries:[]}},'parentchildren'],
    [{id:'saved',initialSubOrderNamesText:'a.pdf'},''],
  ]){
    const original=structuredClone(form)
    assert.equal(pendingFileOrderTab(form),tab)
    assert.equal(prepareMotherOrderCreation(form),false)
    assert.deepEqual(form,original)
  }
})
