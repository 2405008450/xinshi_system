import test from 'node:test'
import assert from 'node:assert/strict'
import {emptyTranslationDraft,temporaryTranslationNumber,draftToForm,formToDraft,consultationTranslationReady,translationDraftSignature,syncTranslationDraftForm} from '../src/utils/consultationTranslationDraft.js'
import {pendingChildRows} from '../src/utils/translationChildSubmission.js'
import {temporaryFolderChildCount} from '../src/utils/consultationTranslationDraft.js'
import {translationFileNameError} from '../src/utils/translationFileName.js'

test('确认建项时仅已提取的临时母子订单允许用根目录名',()=>{
  const name='1. 原文', path='D:/1. 原文'
  const files=['001.docx','002.docx']
  const draft={mode:'folder',source_path:path,source_file_name:name,extracted:true,
    folder_import:{root_path:path,entries:[{relative_path:name,files}]}}
  const count=()=>temporaryFolderChildCount({translation_draft:draft,language_pair:'中文→英语'})
  assert.equal(count(),2)
  assert.equal(translationFileNameError(name,{allowMissingExtension:!!count()}),'')
  files.pop()
  assert.equal(count(),0)
  draft.mode='single'
  assert.ok(translationFileNameError(name,{allowMissingExtension:!!count()}))
})

test('临时母子订单提取模式往返保留，旧草稿默认完整提取',()=>{
  assert.equal(draftToForm({mode:'folder'}).fileExtractionMode,'full')
  const form=draftToForm({...emptyTranslationDraft(),mode:'folder',extraction_mode:'pages_only',
    sub_order_details:{'001':{word_count_matrix:{company:{pages:3}}}}})
  assert.equal(form.fileExtractionMode,'pages_only')
  const saved=formToDraft(form)
  assert.equal(saved.extraction_mode,'pages_only')
  assert.equal(saved.sub_order_details['001'].word_count_matrix.company.pages,3)
  assert.equal(saved.sub_order_details['001'].word_count_matrix.company.words,undefined)
  assert.equal(draftToForm(saved).fileExtractionMode,'pages_only')
  const legacy={version:1,mode:'folder',source_file_name:'资料'}
  assert.equal(translationDraftSignature(legacy),translationDraftSignature({...legacy,extraction_mode:'full'}))
  assert.notEqual(translationDraftSignature(legacy),translationDraftSignature({...legacy,extraction_mode:'pages_only'}))
})

test('临时编号由咨询编号派生，保留层级且不使用正式项目ID',()=>{
  assert.equal(temporaryTranslationNumber('EQ-261201-001'),'EQ/TP-261201-001')
  const form=draftToForm({...emptyTranslationDraft(),source_file_name:'a.pdf'},{code:'EQ-261201-001',languagePair:'中文→英语；中文→法语',matrix:{company:{words:100}}})
  assert.equal(form.id,'')
  assert.deepEqual(pendingChildRows(form).map(row=>row.subOrderNo),['EQ/TP-261201-001.001','EQ/TP-261201-001.002'])
})
test('目录与人工明细往返保存不丢失，临时与正式预览用相同后缀',()=>{
  const data={...emptyTranslationDraft(),mode:'folder',source_path:'D:\\资料',source_file_name:'资料',extracted:true,customer_type:'企业客户',folder_import:{root_path:'D:\\资料',source_kind:'local',entries:[{relative_path:'资料',files:['a.pdf','b.pdf']}]},sub_order_details:{'001':{word_count_matrix:{company:{pages:0}},customer_requirement_special:'人工补充'}}}
  const form=draftToForm(data,{code:'EQ-261201-001',languagePair:'中文→英语'})
  const row=pendingChildRows(form)[0]
  assert.equal(row.wordCountMatrix.company.pages,0)
  assert.equal(row.customerRequirementSpecial,'人工补充')
  assert.deepEqual(formToDraft(form),data)
  assert.equal(consultationTranslationReady({translation_draft:data,language_pair:'中文→英语'}),'')
  form.originalStoragePath='D:\\其他'
  assert.match(consultationTranslationReady({translation_draft:formToDraft(form)}),/不一致/)
})
test('建项仅检查单文件名称或目录路径与至少两个文件，统计和客户类型可空',()=>{
 const intake={translation_draft:emptyTranslationDraft()}
 assert.match(consultationTranslationReady(intake),/项目名称/)
 intake.translation_draft.source_file_name='人工项目名称'
 assert.equal(consultationTranslationReady(intake),'')
 Object.assign(intake.translation_draft,{mode:'folder',source_path:'D:\\资料',source_file_name:'资料',extracted:true,folder_import:{root_path:'D:\\资料',entries:[{relative_path:'资料',files:['a.pdf']}]}})
 assert.match(consultationTranslationReady(intake),/至少两个/)
 intake.translation_draft.folder_import.entries[0].files.push('b.pdf')
 assert.equal(consultationTranslationReady(intake),'')
})


test('接口字段换序和等值草稿回显不反复替换目录、统计及明细引用',()=>{
 const target=draftToForm({...emptyTranslationDraft(),mode:'folder',folder_import:{root_path:'D:\\目录',source_kind:'local',entries:[{relative_path:'目录',files:['a.pdf','b.pdf']}]},sub_order_details:{'001':{word_count_matrix:{company:{words:100}}}}},{matrix:{company:{words:100}}})
 const entries=target.pendingFolderImport,details=target.pendingSubOrderDetails,matrix=target.wordCountMatrix
 const reorder=value=>Array.isArray(value)?value.map(reorder):value&&typeof value==='object'?Object.fromEntries(Object.entries(value).reverse().map(([key,item])=>[key,reorder(item)])):value
 const source=reorder(structuredClone(target))
 for(let index=0;index<100;index++)syncTranslationDraftForm(target,source)
 assert.equal(target.pendingFolderImport,entries)
 assert.equal(target.pendingSubOrderDetails,details)
 assert.equal(target.wordCountMatrix,matrix)
 assert.equal(translationDraftSignature(target),translationDraftSignature(source))
 syncTranslationDraftForm(target,{sourceFileName:'新项目.pdf'})
 assert.equal(target.sourceFileName,'新项目.pdf')
})

test('母单后填方向时，历史空方向文件继承并自动拆出方向子单', () => {
 const draft={...emptyTranslationDraft(),mode:'folder',source_path:'D:\\资料',source_file_name:'资料',folder_import:{root_path:'D:\\资料',entries:[{relative_path:'资料',files:['a.pdf','b.pdf']}]},sub_order_details:{'001':{language_pair:'',word_count_matrix:{company:{words:100}}}}}
 const form=draftToForm(draft,{code:'EQ-261202-001',languagePair:''})
 syncTranslationDraftForm(form,draftToForm(draft,{code:'EQ-261202-001',languagePair:'中文→英语；中文→法语'}))
 const rows=pendingChildRows(form)
 assert.deepEqual(rows.map(row=>row.id),['001','002','001.001','001.002','002.001','002.002'])
 assert.equal(rows[0].languagePair,'中文→英语；中文→法语')
 assert.equal(rows.find(row=>row.id==='001.001').wordCountMatrix.company.words,100)
 assert.equal(rows.find(row=>row.id==='001.002').languagePair,'中文→法语')
 assert.equal(pendingChildRows(draftToForm(formToDraft(form),{code:'EQ-261202-001',languagePair:form.languagePair})).length,6)
})

test('调整母单方向顺序时，人工统计跟随方向且不会重复拆分', () => {
 const draft={...emptyTranslationDraft(),source_file_name:'a.pdf',sub_order_details:{'002':{word_count_matrix:{company:{words:42}}}}}
 const form=draftToForm(draft,{code:'EQ-261202-001',languagePair:'中文→英语；中文→法语'})
 syncTranslationDraftForm(form,draftToForm(draft,{code:'EQ-261202-001',languagePair:'中文→法语；中文→英语'}))
 const rows=pendingChildRows(form)
 assert.equal(rows.length,2)
 assert.equal(rows[0].languagePair,'中文→法语')
 assert.equal(rows[0].wordCountMatrix.company.words,42)
})
