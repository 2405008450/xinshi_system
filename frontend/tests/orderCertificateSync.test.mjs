import test from 'node:test'
import assert from 'node:assert/strict'
import {certificateDraft, notifyOrderCertificateSaved, readCertificateRows} from '../src/utils/orderCertificateSync.js'
import {withCertificateDetails, translationSubOrderDetailItems} from '../src/utils/translationProjectDetail.js'

test('详情区分证件分类和文本类型，凯琛中译英使用全称', () => {
  const fields = withCertificateDetails(translationSubOrderDetailItems)
  const row = {certificate:{category:'发票'},fileTypeSecondary:'文本类型'}
  assert.equal(fields.find(item=>item.key==='certificate').valueGetter(row),'发票')
  assert.equal(fields.find(item=>item.key==='languagePair').formatter('中-英'),'中文（简体）→英语（美国）')
})

test('加载中的财务树按 ID 应用最终分类，清空不回退，不改其他订单和单价', async () => {
  const result = await readCertificateRows(async () => {
    notifyOrderCertificateSaved({id:'first',certificate:{category:'发票'}})
    notifyOrderCertificateSaved({id:'first',certificate:null})
    notifyOrderCertificateSaved({id:'second',certificate:{category:'成绩单',review:true}})
    return {items:[{id:'root',children:[
      {id:'first',certificateCategory:'身份证',prices:[{amount:18}]},
      {id:'second',certificate:null},{id:'third',certificateCategory:'户口簿'},
    ]}]}
  })
  const [first, second, third] = result.items[0].children
  assert.equal(first.certificateCategory,null)
  assert.equal(first.certificate,null)
  assert.equal(first.prices[0].amount,18)
  assert.deepEqual(second.certificate,{category:'成绩单',review:true})
  assert.equal(third.certificateCategory,'户口簿')
})

test('编辑窗口保留未提交修改，保存其它字段时不带入过期分类', () => {
  const draft = certificateDraft()
  const form = {id:'a',certificate:{category:'发票'}}
  draft.reset(form)
  draft.receive(form,{id:'a',certificate:{category:'身份证'}})
  const payload = {...form}
  draft.omitUnchanged(payload)
  assert.equal(form.certificate.category,'身份证')
  assert.equal('certificate' in payload,false)
  form.certificate = null
  draft.receive(form,{id:'a',certificate:{category:'成绩单'}})
  assert.equal(form.certificate,null)
  draft.omitUnchanged(form)
  assert.equal(form.certificate,null)
})

test('银行流水版本单独变更也参与保存，其他类别不携带版本',async()=>{
  const form = {id:'a',certificate:{category:'银行流水',review:false,variant:'下载版'}}
  const draft = certificateDraft()
  draft.reset(form)
  form.certificate.variant='柜台打印版'
  draft.omitUnchanged(form)
  assert.equal(form.certificate.variant,'柜台打印版')
  const [a,b] = await readCertificateRows(async()=>{
    notifyOrderCertificateSaved(form)
    notifyOrderCertificateSaved({id:'b',certificate:{category:'发票',variant:'下载版'}})
    return [{id:'a'},{id:'b'}]
  })
  assert.deepEqual(a.certificate,form.certificate)
  assert.deepEqual(b.certificate,{category:'发票',review:false})
})
