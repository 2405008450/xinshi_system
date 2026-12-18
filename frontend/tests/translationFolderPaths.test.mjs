import test from 'node:test'
import assert from 'node:assert/strict'
import {applyFolderRootPath,restoreFolderRootPath,syncDraftFolderPath,inheritedSourcePath} from '../src/utils/translationFolderPaths.js'
import {pendingFolderRows} from '../src/utils/translationChildSubmission.js'

test('多级方向子单沿用最近的原文文件，保留继承标记',()=>{
  const file={subOrderNo:'TP-001.001',networkFilePath:'D:\\文件.pdf'}
  const copy={subOrderNo:'TP-001.001.001',networkFilePath:'同上一级订单'}
  const nested={subOrderNo:'TP-001.001.001.001',networkFilePath:'同上一级订单'}
  assert.equal(inheritedSourcePath(nested,[file,copy],'D:\\母单'),file.networkFilePath)
  assert.equal(inheritedSourcePath(copy,[],'D:\\母单'),'D:\\母单')
  assert.equal(inheritedSourcePath({},[file,copy],'D:\\母单'),'')
  assert.equal(nested.networkFilePath,'同上一级订单')
})

test('修改未登记目录后，重新提取与提交都使用新根，保留独立路径和共用标记',()=>{
  const form = {
    originalStoragePath:'\\\\server\\share\\资料',
    pendingFolderImport:{rootPath:'D:\\资料', sourceKind:'local', entries:[{relativePath:'资料',files:['a.pdf','b.pdf','c.pdf','d.pdf']}]},
    pendingSubOrderDetails:{
      '002':{networkFilePath:'d:/资料/图/b.pdf',wordCountMatrix:{company:{pages:2}}},
      '003':{networkFilePath:'D:\\资料副本\\c.pdf'},'004':{networkFilePath:'同上一级订单'}
    }
  }
  syncDraftFolderPath(form)
  const rows = pendingFolderRows(form)
  assert.deepEqual(rows.map(row=>row.networkFilePath),['\\\\server\\share\\资料\\a.pdf','\\\\server\\share\\资料\\图\\b.pdf','D:\\资料副本\\c.pdf','同上一级订单'])
  assert.equal(rows[1].wordCountMatrix.company.pages,2)
  assert.equal(form.pendingFolderImport.sourceKind,'unc')
  assert.equal(form.networkFilePath,form.originalStoragePath)
  form.originalStoragePath='E:\\输入中'
  syncDraftFolderPath(form)
  assert.equal(form.pendingFolderImport.rootPath,'\\\\server\\share\\资料')
})

test('选定本地目录同步母单、隐藏字段和项目文件草稿，保留其他资料',()=>{
  const form={originalStoragePath:'\\\\server\\old',networkFilePath:'\\\\server\\old',filePathDraft:{storage_path:'\\\\server\\old',reference_path:'保留参考路径'},pendingSubOrderDetails:{'001':{languagePair:'中文→英语'}}}
  applyFolderRootPath(form,'D:\\实际项目')
  assert.equal(form.originalStoragePath,'D:\\实际项目')
  assert.equal(form.networkFilePath,'D:\\实际项目')
  assert.deepEqual(form.filePathDraft,{storage_path:'D:\\实际项目',reference_path:'保留参考路径'})
  assert.equal(form.pendingSubOrderDetails['001'].languagePair,'中文→英语')
})

test('旧格式草稿修复一次，随后保留主动修改',()=>{
  const form={pendingFolderImport:{rootPath:'D:\\实际项目'},filePathDraft:{storage_path:'\\\\server\\old'}}
  restoreFolderRootPath(form)
  assert.equal(form.filePathDraft.storage_path,'D:\\实际项目')
  form.originalStoragePath='E:\\人工修改'
  restoreFolderRootPath(form)
  assert.equal(form.originalStoragePath,'E:\\人工修改')
  const plain={originalStoragePath:'保留'}
  restoreFolderRootPath(plain)
  assert.deepEqual(plain,{originalStoragePath:'保留'})
})
