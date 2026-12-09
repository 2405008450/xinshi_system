import test from 'node:test'
import assert from 'node:assert/strict'
import {businessDocumentPayload} from '../src/utils/businessDocumentRequirements.js'

test('单据编辑保留单价、人数、折扣、薪资和版本，不改原始快照',()=>{
 const payload={rates:[{quantity:'2',amount:'100',salary_multiplier:'0.5'}],settlement:{tax_basis:'incl_tax',quotation_required:false,statement_required:true,invoice_required:true,document_notes:{invoice:'原说明'}},settlement_adjustments:[{currency:'CNY',incl_amount:'180'}],salary_pricing:true,salary_period:'monthly',salary_multiplier:'0.5',additional_fees:{},workload_counts:{},payment_registration:{paid_full:true}}
 const row={revision:3,aggregate_version:'version',payload};const before=JSON.stringify(row)
 const next=businessDocumentPayload(row,'quotation_required',true)
 assert.equal(next.revision,3);assert.equal(next.aggregate_version,'version');assert.equal(next.settlement.quotation_required,true)
 for(const key of ['rates','settlement_adjustments','salary_pricing','salary_period','salary_multiplier','additional_fees','workload_counts'])assert.deepEqual(next[key],payload[key])
 assert.deepEqual(next.settlement.document_notes,payload.settlement.document_notes);assert.equal('payment_registration' in next,false);assert.equal(JSON.stringify(row),before)
 assert.equal(businessDocumentPayload(row,'invoice_requirement_override',false).settlement.invoice_required,false)
 assert.equal(businessDocumentPayload(row,'invoice_requirement_override',null).settlement.invoice_required,true)
 assert.equal(businessDocumentPayload({...row,payload:{...payload,settlement:{tax_basis:'excl_tax'}}},'invoice_requirement_override',null).settlement.invoice_required,false)
})
