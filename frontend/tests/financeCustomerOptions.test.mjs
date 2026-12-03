import test from 'node:test'
import assert from 'node:assert/strict'
import {financeCustomerOptions,customerOptionLabel,matchesFinanceCustomers,matchesFinancePeriod} from '../src/utils/financeCustomerOptions.js'

test('候选去重并保留全称、简称及子客户编号',()=>{
 const row={client_id:'c1',client_full_name:'广州完整客户',client_short_name:'简称',sub_client_id:'s1',sub_client_full_name:'完整分部',sub_client_code:'S001'}
 const options=financeCustomerOptions([row,row,{client_id:'c2',client_name:'第二客户'}])
 assert.equal(options.clients.length,2);assert.equal(options.subClients.length,1)
 assert.equal(customerOptionLabel(options.clients.find(option=>option.id==='c1')).includes('广州完整客户'),true)
 assert.equal(customerOptionLabel(options.subClients[0]),'完整分部 / S001')
})
test('同字段多选为或，客户与子客户为且，清空恢复全部',()=>{
 const row={client_id:'c1',sub_client_id:'s1'}
 assert.equal(matchesFinanceCustomers(row,['c1','c2'],['s1','s2']),true)
 assert.equal(matchesFinanceCustomers(row,['c2'],['s1']),false)
 assert.equal(matchesFinanceCustomers(row,['c1'],['s2']),false)
 assert.equal(matchesFinanceCustomers(row,[],[]),true)
})
test('月份、编号账期、未分账期与清空互相独立',()=>{
 const row={billing_month:'2026-11',payload:{settlement:{period_number:2}}}
 assert.equal(matchesFinancePeriod(row,'2026-11',undefined),true)
 assert.equal(matchesFinancePeriod(row,'2026-10',undefined),false)
 assert.equal(matchesFinancePeriod(row,'',2),true)
 assert.equal(matchesFinancePeriod(row,'',1),false)
 assert.equal(matchesFinancePeriod(row,'','unassigned'),false)
 assert.equal(matchesFinancePeriod({billing_month:'2026-11',payload:{}},'2026-11','unassigned'),true)
 const child={billing_month:'2026-11',billed_by_parent:true,effective_period_number:null,payload:{settlement:{period_number:2}}}
 assert.equal(matchesFinancePeriod(child,'2026-11','unassigned'),true)
 assert.equal(matchesFinancePeriod(child,'2026-11',2),false)
})
