import test from 'node:test'
import assert from 'node:assert/strict'
import { preservePendingMotherFile } from '../src/utils/translationSmallCreate.js'
import { pendingChildRows } from '../src/utils/translationChildSubmission.js'
import { isFolderSummaryOrder } from '../src/utils/translationFileCounts.js'

test('凯琛新增子单时 .001 保留原文件分类、复核标记和银行流水选版，汇总母单不再显示分类', () => {
  const form = {clientShortName:'凯琛留学教育', sourceFileName:'文件.pdf', fileTypeSecondary:'普通文本',
    filePathDraft:{file_type:'证件类', file_type_secondary:'银行流水', bank_variant:'下载版'}}
  assert.equal(preservePendingMotherFile(form, {category:'银行流水',review:true}), true)
  const [file] = pendingChildRows(form)
  assert.deepEqual(file.certificate,{category:'银行流水',review:true,variant:'下载版'})
  assert.equal(file.fileTypeSecondary,'普通文本')
  assert.equal(isFolderSummaryOrder(form, true), true)
  assert.equal(isFolderSummaryOrder(file, true), false)
})

test('仅无扩展名的有下级汇总行和真实目录隐藏二级类型，独立文件及多语向源文件保留', () => {
  for(const children of [{children:[{}]}, {subOrders:[{}]}, {wordCountMatrixSource:'suborder_aggregate'},
    {childCount:2}, {subOrderCount:1}, {wordCountSubOrderCount:2}]) {
    assert.equal(isFolderSummaryOrder({projectName:'1. 原文',...children}), true)
    assert.equal(isFolderSummaryOrder({projectName:'1. 原文',sourceFileName:'成绩单.PDF',...children}), false)
  }
  assert.equal(isFolderSummaryOrder({projectName:'1. 原文'}), false)
  assert.equal(isFolderSummaryOrder({folderInfo:{},subProjectName:'文件夹'}), true)
})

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
