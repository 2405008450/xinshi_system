import {createEmptyWordCountMatrix,normalizeWordCountMatrix} from './wordCountMatrix.js'
import {pendingChildRows} from './translationChildSubmission.js'
import {translationFileNameError} from './translationFileName.js'
export const temporaryTranslationNumber=code=>code?'EQ/TP-'+code.replace(/^EQ-/,''):'咨询编号生成后显示'
export function mapDraftKeys(value,camel=false){
  if(Array.isArray(value))return value.map(item=>mapDraftKeys(item,camel))
  if(!value||typeof value!=='object')return value
  return Object.fromEntries(Object.entries(value).map(([key,item])=>[camel?key.replace(/_([a-z])/g,(_,letter)=>letter.toUpperCase()):key.replace(/[A-Z]/g,letter=>'_'+letter.toLowerCase()),mapDraftKeys(item,camel)]))
}
export const emptyTranslationDraft=()=>({version:1,mode:'single',source_path:'',source_file_name:'',extracted:false,folder_import:null,sub_order_details:{},customer_type:null,statement_required:true,statement_explicit:false,quotation_draft:null,remarks:'',conversion:null})
export function draftToForm(draft={},context={}){
  const data={...emptyTranslationDraft(),...draft}
  return {id:'',orderNo:temporaryTranslationNumber(context.code),mode:data.mode,extracted:data.extracted,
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
  return {version:1,mode:form.mode,source_path:form.originalStoragePath||'',source_file_name:form.sourceFileName||'',extracted:!!form.extracted,
    folder_import:mapDraftKeys(folder),sub_order_details:mapDraftKeys(form.pendingSubOrderDetails||{}),
    customer_type:form.customerType||null,statement_required:form.statementRequired!==false,statement_explicit:!!form.statementExplicit,
    quotation_draft:form.quotationDraft||null,remarks:form.remarks||'',conversion:form.conversion||null}
}
export function consultationTranslationReady(intake={}){
  const data=intake.translation_draft
  if(data?.conversion)return ''
  const message='请先在新咨询新增/编辑窗口填写原文路径，提取文件名和工作量；核对结果并人工补齐后，再确认建项。'
  if(!data?.source_path?.trim()||!data?.source_file_name?.trim()||!data.extracted||(data.mode==='folder'&&!data.folder_import))return message
  if(data.mode==='single'){const error=translationFileNameError(data.source_file_name);if(error)return error}
  if(data.folder_import&&(data.folder_import.root_path.replace(/[\\/]$/,'')!==data.source_path.replace(/[\\/]$/,'')||data.source_path.replaceAll('/','\\').replace(/\\$/,'').split('\\').at(-1)!==data.source_file_name))return '原文路径与已提取的根文件夹不一致，请重新读取路径'
  if(!data.customer_type)return '请先在新咨询新增/编辑窗口选择客户类型'
  const form=draftToForm(data,{languagePair:intake.language_pair,matrix:intake.word_count_matrix})
  const rows=pendingChildRows(form),parents=new Set(rows.map(row=>row.subOrderNo.slice(0,row.subOrderNo.lastIndexOf('.'))))
  const matrices=rows.length?rows.filter(row=>!parents.has(row.subOrderNo)).map(row=>row.wordCountMatrix):[form.wordCountMatrix]
  if(!matrices.length||matrices.some(matrix=>!Object.values(matrix||{}).some(values=>Object.values(values||{}).some(value=>value!==null&&value!==undefined&&value!==''))))return '请先补齐各文件工作量；未能自动提取的内容可在新咨询窗口人工填写'
  return ''
}
