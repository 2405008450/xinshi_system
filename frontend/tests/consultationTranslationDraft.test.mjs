import test from 'node:test'
import assert from 'node:assert/strict'
import {emptyTranslationDraft,temporaryTranslationNumber,draftToForm,formToDraft,consultationTranslationReady} from '../src/utils/consultationTranslationDraft.js'
import {pendingChildRows} from '../src/utils/translationChildSubmission.js'

test('临时编号由咨询编号派生，保留层级且不使用正式项目ID',()=>{
  assert.equal(temporaryTranslationNumber('EQ-261201-001'),'EQ/TP-261201-001')
  const form=draftToForm({...emptyTranslationDraft(),source_file_name:'a.pdf'},{code:'EQ-261201-001',languagePair:'中文→英语；中文→法语',matrix:{company:{words:100}}})
  assert.equal(form.id,'')
  assert.deepEqual(pendingChildRows(form).map(row=>row.subOrderNo),['EQ/TP-261201-001.001','EQ/TP-261201-001.002'])
})
test('目录与人工明细往返保存不丢失，临时与正式预览用相同后缀',()=>{
  const data={...emptyTranslationDraft(),mode:'folder',source_path:'D:\\资料',source_file_name:'资料',extracted:true,customer_type:'企业客户',folder_import:{root_path:'D:\\资料',source_kind:'local',entries:[{relative_path:'资料',files:['a.pdf']}]},sub_order_details:{'001':{word_count_matrix:{company:{pages:0}},customer_requirement_special:'人工补充'}}}
  const form=draftToForm(data,{code:'EQ-261201-001',languagePair:'中文→英语'})
  const row=pendingChildRows(form)[0]
  assert.equal(row.wordCountMatrix.company.pages,0)
  assert.equal(row.customerRequirementSpecial,'人工补充')
  assert.deepEqual(formToDraft(form),data)
  assert.equal(consultationTranslationReady({translation_draft:data,language_pair:'中文→英语'}),'')
  form.originalStoragePath='D:\\其他'
  assert.match(consultationTranslationReady({translation_draft:formToDraft(form)}),/不一致/)
})
test('咨询允许未提取的草稿，但建项必须有提取信息、类型和统计；零统计有效',()=>{
  const intake={translation_draft:emptyTranslationDraft(),word_count_matrix:{company:{pages:0}}}
  assert.match(consultationTranslationReady(intake),/提取文件名/)
  Object.assign(intake.translation_draft,{source_path:'D:\\a.pdf',source_file_name:'a.pdf',extracted:true})
  assert.match(consultationTranslationReady(intake),/客户类型/)
  intake.translation_draft.customer_type='个人客户'
  assert.equal(consultationTranslationReady(intake),'')
  intake.word_count_matrix={}
  assert.match(consultationTranslationReady(intake),/工作量/)
  intake.translation_draft.conversion={order_no:'TP-261201-001'}
  assert.equal(consultationTranslationReady(intake),'')
})
