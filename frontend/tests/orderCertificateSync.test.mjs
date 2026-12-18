import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {certificateDraft, notifyOrderCertificateSaved, readCertificateRows} from '../src/utils/orderCertificateSync.js'
import {withCertificateDetails, translationSubOrderDetailItems} from '../src/utils/translationProjectDetail.js'
import {certificateChange, certificateSelection, changeCertificateCategory, confirmCertificateReview, savedCertificate} from '../src/utils/translationCertificate.js'
import {initialChildDetails, pendingChildRows} from '../src/utils/translationChildSubmission.js'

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

test('显式核实带原有原因与一次性标识，保存后同步不重复提交核实动作',async()=>{
  const value={category:'成绩单',review:true,reviewReasons:[' 页数不明 ','页数不明','']}
  const previous={category:'成绩单',review:false}
  const pending=confirmCertificateReview(value)
  assert.deepEqual(pending.review_reasons,['页数不明'])
  assert.equal(pending.review,false)
  assert.equal(pending.review_confirmed,true)
  if(globalThis.crypto?.randomUUID)assert.match(pending.review_confirmation_id,/^[0-9a-f-]{36}$/)
  assert.deepEqual(certificateChange(previous,pending).certificate,pending)
  assert.deepEqual(certificateChange(previous,pending).expected_review_reasons,[])
  const old={category:'成绩单',review:true,reviewReasons:['共 2 页']}
  assert.deepEqual(certificateChange(old,pending).expected_review_reasons,['共 2 页'])
  assert.equal('expected_review_reasons' in certificateChange(old,value),false)
  assert.deepEqual(certificateSelection({...pending,variant:null}),pending)
  assert.deepEqual(savedCertificate(pending),previous)
  assert.deepEqual(confirmCertificateReview(previous),previous)
  const [awaiting,saved]=await readCertificateRows(async()=>{
    notifyOrderCertificateSaved({id:'waiting',certificate:value})
    notifyOrderCertificateSaved({id:'saved',certificate:pending})
    return [{id:'waiting'},{id:'saved'}]
  })
  assert.deepEqual(awaiting.certificate,{category:'成绩单',review:true,review_reasons:['页数不明']})
  assert.deepEqual(saved.certificate,previous)
  assert.equal(pending.review_confirmed,true)
})

test('编辑子单及新建子单草稿保留待提交核实，旧标记不臆造原因',()=>{
  const value={category:'成绩单',review:true}
  const draft=certificateDraft()
  draft.reset({certificate:{category:'成绩单',review:false}})
  const payload={certificate:confirmCertificateReview(value)}
  draft.omitUnchanged(payload)
  assert.equal(payload.certificate.review_confirmed,true)
  assert.equal('review_reasons' in payload.certificate,false)
  const form={orderNo:'T',initialSubOrderNamesText:'成绩单.pdf'}
  const rows=pendingChildRows(form)
  rows[0].certificate=payload.certificate
  const details=initialChildDetails(rows,form)
  assert.deepEqual(details['001'].certificate,payload.certificate)
  assert.deepEqual(pendingChildRows({...form,pendingSubOrderDetails:details})[0].certificate,payload.certificate)
  const manual=certificateSelection({category:'银行流水',variant:'下载版'})
  assert.deepEqual(manual,{category:'银行流水',review:false,variant:'下载版'})
})

test('待保存核实重选原类型不丢动作，改为其他类型恢复待核实和原因',()=>{
  const original={category:'成绩单',review:true,reviewReasons:['文件名含“成绩”']}
  const confirmed=confirmCertificateReview(original)
  assert.deepEqual(changeCertificateCategory(confirmed,'成绩单'),confirmed)
  const modified=changeCertificateCategory(confirmed,'获奖证书')
  assert.deepEqual(modified,{category:'获奖证书',review:true,review_reasons:original.reviewReasons})
  const next=confirmCertificateReview(modified)
  assert.equal(next.review_confirmed,true)
  assert.deepEqual(next.review_reasons,original.reviewReasons)
  if(confirmed.review_confirmation_id)assert.notEqual(next.review_confirmation_id,confirmed.review_confirmation_id)
  assert.deepEqual(changeCertificateCategory(original,'身份证'),{category:'身份证',review:false})
  assert.equal(changeCertificateCategory(confirmed,null),null)
})

test('子单新增和修改保留核实字段，保存成功后重试财务不再提交核实',async()=>{
  const source=(await readFile(new URL('../src/api/subOrders.js',import.meta.url),'utf8'))
    .replace("import api from './index'","export const api = {}")
    .replace(/'@\/utils\/(\w+)'/g,(_,name)=>"'"+new URL('../src/utils/'+name+'.js',import.meta.url).href+"'")
  const {api,getSubOrder,updateSubOrder,createSubOrder}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))
  const original={category:'成绩单',review:true,review_reasons:['共 2 页']}
  const requests=[]
  api.get=async()=>({id:'s1',certificate:original})
  api.put=api.post=async(path,data)=>{
    requests.push(data)
    return {id:'s1',certificate:{category:'成绩单',review:false}}
  }
  const form=await getSubOrder('s1')
  assert.deepEqual(form.certificate.reviewReasons,original.review_reasons)
  const draft=certificateDraft()
  draft.reset(form)
  form.certificate=confirmCertificateReview(form.certificate)
  const payload={certificate:form.certificate}
  draft.omitUnchanged(payload)
  const saved=await updateSubOrder(form.id,payload)
  await createSubOrder({...payload,subProjectName:'成绩单.pdf'})
  for(const request of requests){
    assert.deepEqual(request.certificate,payload.certificate)
    assert.deepEqual(request.certificate.review_reasons,original.review_reasons)
    assert.equal(request.certificate.review_confirmed,true)
  }
  draft.acceptSaved(form,payload,saved)
  assert.deepEqual(form.certificate,{category:'成绩单',review:false})
  const retry={...form}
  draft.omitUnchanged(retry)
  assert.equal('certificate' in retry,false)
  form.certificate={category:'发票',review:false}
  draft.acceptSaved(form,payload,saved)
  assert.equal(form.certificate.category,'发票')
})
