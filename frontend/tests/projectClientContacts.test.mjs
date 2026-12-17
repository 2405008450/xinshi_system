import test from 'node:test'
import assert from 'node:assert/strict'
import {contactIdentity, editContactField, emptyProjectContactDetails, projectContactPayload, translationContactPayload} from '../src/utils/projectClientContacts.js'

test('未完成客户资料加载时不提交空联系方式覆盖历史数据',()=>{
  assert.deepEqual(projectContactPayload(emptyProjectContactDetails()),{})
})
test('受限用户可提交联系人职务等资料，授权用户才能提交联系方式',()=>{
  const form={...emptyProjectContactDetails(),clientContactMethod:'phone',clientContactDescription:'采购负责人',clientContactVersion:'v1',clientContactJobTitle:'主管',clientContactDepartment:'采购部',clientContactCompany:'甲公司'}
  assert.deepEqual(projectContactPayload(form),{clientContactDescription:'采购负责人',clientContactVersion:'v1',clientContactJobTitle:'主管',clientContactDepartment:'采购部',clientContactCompany:'甲公司'})
  assert.equal(projectContactPayload({...form,clientContactsVisible:true}).clientContactMethod,'phone')
})

const project = {clientId:'customer',contactName:'联系人甲',remarks:'修改项目备注'}
const identity = contactIdentity(project.clientId, undefined, project.contactName)
const person = {version:'v1', department:'业务部', contact_method:'旧联系方式'}

test('笔译只选姓名或恢复旧草稿时不写回名录，保留项目字段', () => {
  for (const clientContactVersion of ['new', 'stale', undefined]) {
    const form = {...project, ...emptyProjectContactDetails(), clientContactVersion,
      clientContactsVisible:true, clientContactMethod:'旧联系方式', clientContactCompany:'旧公司'}
    assert.deepEqual(translationContactPayload(form), project)
    assert.equal(form.clientContactCompany, '旧公司')
  }
})

test('笔译只提交实际变动字段，支持清空，复原全部变动后无需校验联系人版本', () => {
  let edits = editContactField(null,identity,person,'clientContactDepartment','')
  edits = editContactField(edits,identity,person,'clientContactJobTitle','经理')
  const save = () => translationContactPayload({...project,clientContactEdits:edits,clientContactVersion:'unrelated'})
  assert.deepEqual(save(),{...project,clientContactVersion:'v1',clientContactDepartment:'',clientContactJobTitle:'经理'})
  edits = editContactField(edits,identity,person,'clientContactDepartment','业务部')
  edits = editContactField(edits,identity,person,'clientContactJobTitle','')
  assert.deepEqual(save(),project)
})

test('笔译复原有变动的草稿保留旧版校验，权限收回后不发联系方式', () => {
  let edits = editContactField(null,identity,person,'clientContactMethod','新联系方式')
  const save = (visible) => translationContactPayload({...project,clientContactEdits:edits,clientContactsVisible:visible})
  assert.deepEqual(save(false),project)
  assert.deepEqual(save(true),{...project,clientContactMethod:'新联系方式',clientContactVersion:'v1'})
  edits = editContactField(edits,identity,{version:'v2'},'clientContactDescription','说明')
  assert.deepEqual(save(false),{...project,clientContactVersion:'v1',clientContactDescription:'说明'})
})

test('笔译切换客户、子客户或姓名不会串写，新增联系人仍能登记详情', () => {
  const clientContactEdits = editContactField(null,identity,null,'clientContactCompany','甲公司')
  assert.deepEqual(translationContactPayload({...project,clientContactEdits}),{...project,clientContactCompany:'甲公司',clientContactVersion:'new'})
  for(const change of [{clientId:'second'},{subClientId:'child'},{secondSubClientId:'grandchild'},{contactName:'联系人乙'}]){
    assert.deepEqual(translationContactPayload({...project,...change,clientContactEdits}),{...project,...change})
  }
})
