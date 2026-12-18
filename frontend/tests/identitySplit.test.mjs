import assert from 'node:assert/strict'
import test from 'node:test'
import {
  certificateChange, certificateSelection, changeCertificateCategory, confirmCertificateReview,
  extractedCertificate, identitySplit, savedCertificate, withoutIdentitySplit,
} from '../src/utils/translationCertificate.js'
import { initialChildDetails, pendingCertificateCounts, pendingChildRows } from '../src/utils/translationChildSubmission.js'
import { preservePendingMotherFile } from '../src/utils/translationSmallCreate.js'
import { folderExtractionValues } from '../src/utils/folderExtraction.js'

const split = {
  job_id: 'abc', file_index: 0, file_name: '资料.pdf',
  groups: [{ category:'银行流水', pages:[2, 4] }, { category:'成绩单', pages:[3] }],
}
const id = { category:'身份证', review:false }
const file = { name:'资料.pdf', status:'counted', certificate:{ ...id, documents:2, identity_split:split } }

test('提取单个身份证混合文件后，原分类相同仍需提交拆页；保存后不重放拆页凭据', () => {
  const value = extractedCertificate([file], id)
  assert.deepEqual(certificateChange(id, value), {certificate:{ ...id, identity_split:split },expected_category:'身份证',expected_variant:null})
  assert.deepEqual(savedCertificate(value), id)
  assert.equal(certificateChange(id, savedCertificate(value)), null)
  const camel = { ...id, identitySplit: { jobId:'abc',fileIndex:0,fileName:'资料.pdf',groups:split.groups } }
  assert.deepEqual(certificateSelection(camel), value)
  assert.deepEqual(withoutIdentitySplit(camel), id)
})

test('人工核实保留凭据，切换证件或汇总多文件时不自动拆页', () => {
  const value = extractedCertificate([file])
  const approved = confirmCertificateReview({ ...value, review:true, review_reasons:['第 1 页缺少号码'] })
  assert.deepEqual(identitySplit(approved), split)
  assert.equal(approved.review_confirmed, true)
  assert.deepEqual(savedCertificate(approved), id)
  assert.deepEqual(changeCertificateCategory(value, '成绩单'), {category:'成绩单', review:false})
  assert.equal(identitySplit(extractedCertificate([{...file, status:'needs_ocr'}])),null)
  assert.deepEqual(extractedCertificate([file,file]),id)
})

test('各类混合证件按实际提取的份数提交，手动切换主类型会取消旧分组', () => {
  const categories = ['身份证', '毕业证/学位证', '成绩单', '营业执照', '结婚证/离婚证', '出生证', '发票']
  for (const category of categories) {
    const groups = [{category:'获奖证书', pages:[3]}]
    const certificate = { ...file.certificate, category, identity_split:{...split,groups} }
    const result = {...file,certificate,pages:3,words:180}
    const selected = extractedCertificate([result])
    assert.equal(selected.category, category)
    assert.deepEqual(identitySplit(selected), certificate.identity_split)
    assert.equal(folderExtractionValues(result,'full').documents, 2)
    for (const alternative of categories.filter(value => value !== category)) {
      const changed = changeCertificateCategory(selected,alternative)
      assert.equal(identitySplit(changed),null)
      assert.equal(identitySplit(changeCertificateCategory(changed,category)),null)
    }
  }
})

test('母子单目录预览、普通保存和紧急预告均仅将拆页凭据关联到对应文件', () => {
  const form = {
    orderNo:'TP-TEST', languagePair:'中文→英语', pendingSubOrderDetails:{'001':{certificate:extractedCertificate([file])}},
    pendingFolderImport:{rootPath:'D:/资料',sourceKind:'local',entries:[{relativePath:'资料',files:['资料.pdf','图片.pdf']}]},
  }
  const details = initialChildDetails(pendingChildRows(form),form)
  for (const payload of [details,pendingCertificateCounts(form)]) {
    assert.deepEqual(payload['001'].certificate.identity_split, split)
    assert.equal(payload['002']?.certificate?.identity_split, undefined)
  }
})

test('小量新增前把原母单保留为 001，混合文件凭据转入原文件子单', () => {
  const form = { clientShortName:'凯琛留学教育',sourceFileName:file.name,filePathDraft:{file_type:'证件类',file_type_secondary:'身份证'} }
  assert.equal(preservePendingMotherFile(form, extractedCertificate([file])), true)
  assert.deepEqual(identitySplit(form.pendingSubOrderDetails['001'].certificate), split)
})
