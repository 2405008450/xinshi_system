import test from 'node:test'
import assert from 'node:assert/strict'
import {filterDocumentRows,canSelectInvoiceRow,flattenDocumentRows,documentClients} from '../src/utils/businessDocumentWorkspace.js'
import {defaultInterpretationStatementStatuses} from '../src/utils/interpretationStatementStatuses.js'
const child={id:'c',order_no:'AP-child',project_name:'语料 校验',client_id:'a',client_name:'简称',client_full_name:'客户完整名称',billing_month:'2026-12',billed_by_parent:true,payload:{settlement:{invoice_required:true,statement_required:true}},invoice:{invoice_status:'issued'}}
const root={...child,id:'p',order_no:'AP-parent',project_name:'母订单',billed_by_parent:false,children:[child],payload:{settlement:{invoice_required:false,statement_required:true}}}
test('按完整客户名、多关键词、月份及发票状态筛选，保留母子上下文而不误选',()=>{const result=filterDocumentRows([root],{client:'完整 客户',keyword:'校验 语料',months:['2026-12'],required:'yes',status:'issued'},{invoice:true});assert.equal(result.length,1);assert.equal(result[0]._documentMatch,false);assert.equal(result[0].children[0]._documentMatch,true);assert.equal(canSelectInvoiceRow(result[0]),false);assert.equal(canSelectInvoiceRow(result[0].children[0]),false)})
test('子客户选择与对账单客户分类保持一致',()=>{const item={...child,id:'x',sub_client_id:'sub',sub_client_name:'分公司',billed_by_parent:false};assert.equal(documentClients([item]).length,2);assert.equal(filterDocumentRows([item],{clients:['sub:sub'],statementMode:'include'}).length,1);assert.equal(filterDocumentRows([item],{statementMode:'exclude'}).length,0);assert.equal(flattenDocumentRows([root]).length,2)})

test('发票项目状态支持五项默认、多选并集、中文历史状态与清空全部',()=>{
 const rows=['deal_pending_execution','in_progress','partially_cancelled','ended','settled','initial_follow_up','cancelled','已结款'].map((project_status,index)=>({...child,id:String(index),project_status,billed_by_parent:false}))
 assert.equal(filterDocumentRows(rows,{projectStatuses:defaultInterpretationStatementStatuses()},{invoice:true,module:'interpretation'}).length,6)
 assert.equal(filterDocumentRows(rows,{projectStatuses:['ended','settled']},{invoice:true,module:'interpretation'}).length,3)
 assert.equal(filterDocumentRows(rows,{projectStatuses:[]},{invoice:true,module:'interpretation'}).length,8)
 assert.equal(filterDocumentRows(rows,{projectStatuses:['settled'],required:'no'},{invoice:true,module:'interpretation'}).length,0)
})
