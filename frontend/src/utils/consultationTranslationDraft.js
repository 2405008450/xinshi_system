import {createEmptyWordCountMatrix,normalizeWordCountMatrix} from './wordCountMatrix.js'
import {pendingChildRows,initialChildDetails,inheritPendingField,reindexDirectionDetails,isDirectionOnlySplit} from './translationChildSubmission.js'
export const temporaryTranslationNumber=code=>code?'EQ/TP-'+code.replace(/^EQ-/,''):'咨询编号生成后显示'
// 接口对象和本地草稿键顺序可能不同；相同内容不重复回写响应式表单。
export function translationDraftSignature(value){
  // 旧咨询没有提取模式字段时等同于默认 A，回显不能因此被误标为未保存修改。
  if(value?.version===1&&['single','folder'].includes(value.mode))value={...value,extraction_mode:value.extraction_mode||'full'}
  return JSON.stringify(value,(_key,item)=>item&&typeof item==='object'&&!Array.isArray(item)
    ?Object.fromEntries(Object.keys(item).sort().filter(key=>item[key]!==undefined).map(key=>[key,item[key]])):item)
}
export function syncTranslationDraftForm(target,source){
  // 空方向表示继承上级，与确认建项时的后端规则一致。
  source.pendingSubOrderDetails = Object.fromEntries(Object.entries(source.pendingSubOrderDetails || {}).map(([key, value]) => {
    const detail = { ...value }
    if (!detail.languagePair?.trim()) delete detail.languagePair
    return [key, detail]
  }))
  if (target.languagePair !== source.languagePair && target.orderNo === source.orderNo && !source.conversion) {
    const previousForm = { ...source, languagePair: target.languagePair }
    const rows = pendingChildRows(previousForm)
    const previousPairs = new Map(rows.map(row => [row.id, row.languagePair]))
    inheritPendingField(rows, source.orderNo, 'languagePair', target.languagePair, source.languagePair)
    const details = initialChildDetails(rows, source)
    for (const row of rows) {
      if (!row.folderInfo && previousPairs.get(row.id) !== row.languagePair) {
        reindexDirectionDetails(details, row.id, previousPairs.get(row.id), row.languagePair)
      }
    }
    if (isDirectionOnlySplit(previousForm)) {
      reindexDirectionDetails(details, '', target.languagePair, source.languagePair)
    }
    source.pendingSubOrderDetails = details
  }
  for(const [key,value] of Object.entries(source)){
    if(translationDraftSignature(target[key])!==translationDraftSignature(value))target[key]=value
  }
}
export function mapDraftKeys(value,camel=false){
  if(Array.isArray(value))return value.map(item=>mapDraftKeys(item,camel))
  if(!value||typeof value!=='object')return value
  return Object.fromEntries(Object.entries(value).map(([key,item])=>[camel?key.replace(/_([a-z])/g,(_,letter)=>letter.toUpperCase()):key.replace(/[A-Z]/g,letter=>'_'+letter.toLowerCase()),mapDraftKeys(item,camel)]))
}
export const emptyTranslationDraft=()=>({version:1,mode:'single',extraction_mode:'full',source_path:'',source_file_name:'',extracted:false,folder_import:null,sub_order_details:{},customer_type:null,statement_required:true,statement_explicit:false,quotation_draft:null,remarks:'',conversion:null})
export function draftToForm(draft={},context={}){
  const data={...emptyTranslationDraft(),...draft}
  return {id:'',orderNo:temporaryTranslationNumber(context.code),mode:data.mode,extracted:data.extracted,fileExtractionMode:data.extraction_mode||'full',
    originalStoragePath:data.source_path,sourceFileName:data.source_file_name,projectName:data.source_file_name,
    pendingFolderImport:mapDraftKeys(data.folder_import,true),pendingSubOrderDetails:mapDraftKeys(data.sub_order_details,true),
    initialSubOrderNamesText:'',pendingSubOrderDefaults:{},createWithSubOrders:false,
    customerType:data.customer_type,statementRequired:data.statement_required,statementExplicit:data.statement_explicit,
    quotationDraft:data.quotation_draft,remarks:data.remarks,conversion:data.conversion,
    wordCountMatrix:normalizeWordCountMatrix(context.matrix||createEmptyWordCountMatrix()),
    wordCountMatrixSource:data.mode==='folder'?'suborder_aggregate':'project',
    clientName:context.clientName,languagePair:context.languagePair,serviceContent:context.serviceContent,
    customerDeadlineTime:context.deadline,customerRequirementProfessional:context.professional,
    customerRequirementSpecial:context.special,projectStatus:'confirmed'}
}
export function formToDraft(form){
  const folder=form.pendingFolderImport?{...form.pendingFolderImport}:null
  if(folder)delete folder.selectedRootPath
  return {version:1,mode:form.mode,extraction_mode:form.fileExtractionMode||'full',source_path:form.originalStoragePath||'',source_file_name:form.sourceFileName||'',extracted:!!form.extracted,
    folder_import:mapDraftKeys(folder),sub_order_details:mapDraftKeys(form.pendingSubOrderDetails||{}),
    customer_type:form.customerType||null,statement_required:form.statementRequired!==false,statement_explicit:!!form.statementExplicit,
    quotation_draft:form.quotationDraft||null,remarks:form.remarks||'',conversion:form.conversion||null}
}
export function temporaryFolderChildCount(intake){
  const draft=intake?.translation_draft
  if(draft?.mode!=='folder'||draft.conversion||consultationTranslationReady(intake))return 0
  return pendingChildRows(draftToForm(draft,{languagePair:intake.language_pair})).length
}
export function consultationTranslationReady(intake={}){
  const data=intake.translation_draft
  if(data?.conversion)return ''
  if(data?.mode!=='folder')return data?.source_file_name?.trim()?'':'请在“新增（临时）母订单”中填写项目名称，或提取文件名后再确认建项'
  if(!data.source_path?.trim())return '请填写原文路径，并读取文件夹提取至少两个文件名后再确认建项'
  const entries=data.folder_import?.entries||[]
  const count=entries.reduce((total,entry)=>total+(entry.files?.length||0),0)
  if(!data.extracted||count<2)return '请读取文件夹并提取至少两个文件名；只有一个文件时，请切换到“新增（临时）母订单”'
  if(data.folder_import.root_path.replace(/[\\/]$/,'')!==data.source_path.replace(/[\\/]$/,'')||data.source_path.replaceAll('/','\\').replace(/\\$/,'').split('\\').at(-1)!==data.source_file_name)return '原文路径与已提取的根文件夹不一致，请重新读取路径'
  return ''
}
