import test from 'node:test'
import assert from 'node:assert/strict'
import { preservePendingMotherFile } from '../src/utils/translationSmallCreate.js'
import { pendingChildRows } from '../src/utils/translationChildSubmission.js'

test('草稿原文件为001，新增文件为002，原资料和统计独立保留', () => {
  const form = {sourceFileName:'原文件.wps',projectName:'原文件.wps',orderNo:'TP-TEST',languagePair:'中文→英语',projectStatus:'confirmed',serviceContent:'原服务',wordCountMatrix:{company:{words:100}},originalStoragePath:'D:\\原文件.wps'}
  assert.equal(preservePendingMotherFile(form), true)
  form.initialSubOrderNamesText += '\n新文件.et'
  form.pendingSubOrderDetails['002'] = {wordCountMatrix:{company:{words:20}}}
  const rows = pendingChildRows(form)
  assert.deepEqual(rows.map(row=>row.subOrderNo), ['TP-TEST.001','TP-TEST.002'])
  assert.equal(rows[0].wordCountMatrix.company.words, 100)
  assert.equal(rows[1].wordCountMatrix.company.words, 20)
  assert.equal(rows[0].networkFilePath, 'D:\\原文件.wps')
  form.wordCountMatrix.company.words = 999
  assert.equal(rows[0].wordCountMatrix.company.words, 100)
  assert.equal(form.sourceFileName, '原文件')
  assert.equal(form.pendingOriginalFileSplit, '原文件.wps')
  assert.equal(preservePendingMotherFile(form), false)
})

test('已保存、已有子订单、目录导入和无后缀名称均不重复复制', () => {
  for (const values of [{id:'saved'}, {initialSubOrderNamesText:'已有.pdf'}, {pendingFolderImport:{}}, {sourceFileName:'汇总名称'}]) {
    const form = {sourceFileName:'原文件.docx', ...values}
    assert.equal(preservePendingMotherFile(form), false)
  }
})
