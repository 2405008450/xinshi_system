import test from 'node:test'
import assert from 'node:assert/strict'
import {buildFinanceAuditRows,arrangeFinanceAuditRows,financeAuditDefaultKeys,financeAuditCounts,arrangeCollectionRows} from '../src/utils/financeAuditRows.js'

const project=(id,child,method='individual',required=false,month='2026-11')=>({id,order_no:'TP-261101-'+id,project_name:'项目'+id,client_id:'c1',client_short_name:'客户甲',sub_client_id:child,sub_client_short_name:child?'子客户'+child:null,payment_method:method,pricing_mode:'metric',statement_required:required,first_billing_period:{month,number:1},billing_totals:{CNY:'100'}})
const unit=(id,projects,kind='project')=>({id,client_id:'c1',ledger_kind:kind,ledger_label:kind==='statement'?'对账单 TB-001':'项目'+id,ledger_months:['2026-11'],ledger_amounts:{CNY:'100'},audit_projects:projects})

test('所有类型结算单元按第二账期优先筛选，不能由对账单月份扩大或排除项目',()=>{
 const moved={...project('moved',null,'individual',false,'2026-10'),second_billing_period:{month:'2026-12',number:2}}
 const original=project('original',null,'individual',false,'2026-10')
 for(const kind of ['project','merged','statement']){
  const input=[unit('moved',[moved],kind),unit('original',[original],kind)]
  assert.equal(buildFinanceAuditRows(input,{months:['2026-11']}).length,0)
  assert.deepEqual(buildFinanceAuditRows(input,{months:['2026-10']}).flatMap(row=>row.projects.map(p=>p.id)),['original'])
  assert.deepEqual(buildFinanceAuditRows(input,{months:['2026-12']}).flatMap(row=>row.projects.map(p=>p.id)),['moved'])
  assert.equal(buildFinanceAuditRows(input,{months:['2026-10','2026-12']}).length,2)
 }
})

test('同客户所有结算模式并列，跨子客户有效单只显示一次',()=>{
 const rows=buildFinanceAuditRows([
  unit('board',[project('b1','A'),project('b2','B')],'statement'),
  unit('sub',[project('s1','A','sub_client'),project('s2','A','sub_client')],'merged'),
  unit('monthly',[project('m1','B','monthly')],'merged'),
  unit('single',[project('i1','B')]),
  ...[1,2,3].map(id=>unit('missing'+id,[project('x'+id,'A','individual',true)])),
  unit('special',[project('special','B','special')]),
  unit('old',[project('old','C','individual',false,'2026-10')]),
 ],{months:['2026-11']})
 assert.equal(rows.filter(row=>row.type==='statement').length,1)
 assert.deepEqual(rows.find(row=>row.type==='statement').subClients.map(row=>row.id),['A','B'])
 assert.equal(rows.find(row=>row.type==='statement').amounts.CNY,'100')
 assert.equal(rows.find(row=>row.type==='unbilled'&&row.subKey==='A').projects.length,3)
 assert.equal(rows.find(row=>row.type==='unbilled'&&row.subKey==='A').amounts.CNY,'300.00')
 assert.equal(rows.find(row=>row.type==='unbilled'&&row.subKey==='B').projects[0].paymentMethod,'special')
 assert.equal(rows.some(row=>row.subKey==='C'),false)
 assert.equal(rows[0].customerSpan,rows.length)
 assert.equal(financeAuditDefaultKeys.includes('period'),false)
 assert.equal(financeAuditDefaultKeys.includes('filled'),false)
})
test('字段筛选和排序后重建客户及子客户合并行，空白与金额排序有效',()=>{
 const rows=buildFinanceAuditRows([unit('a',[project('a','A')]),{...unit('b',[project('b',null)]),ledger_amounts:{CNY:'20'}}])
 const matched=arrangeFinanceAuditRows(rows,{subClient:{op:'is_empty'}})
 assert.equal(matched.length,1);assert.equal(matched[0].projects[0].id,'b');assert.equal(matched[0].customerSpan,1)
 const sorted=arrangeFinanceAuditRows(rows,{}, {prop:'amount',order:'ascending'})
 assert.equal(sorted[0].projects[0].id,'b');assert.equal(sorted[0].customerSpan,2)
 assert.equal(arrangeFinanceAuditRows(rows,{pricing:'逐笔 工作量'}).length,2)
})


test('付款统计以原始结算单元去重，部分付款与全款有差额分别计数',()=>{
 const rows=buildFinanceAuditRows([
 {...unit('a',[project('p1','A'),project('p2','B')],'statement'),ledger_payment_label:'已付全款',ledger_payment_difference:{CNY:'10',USD:'-10'}},
 {...unit('b',[project('p3','A','individual',true)]),ledger_payment_label:'部分已付款'},
 {...unit('c',[project('p4','A','individual',true)]),ledger_payment_label:'未付款'},
 ])
 const counts=financeAuditCounts(rows)
 assert.deepEqual(counts.total,{clientCount:1,projectCount:4,unitCount:3})
 assert.deepEqual(counts.paid,{clientCount:1,projectCount:3,unitCount:2})
 assert.deepEqual(counts.partial,{clientCount:1,projectCount:1,unitCount:1})
 assert.deepEqual(counts.fullDifference,{clientCount:1,projectCount:2,unitCount:1})
 assert.deepEqual(counts.unpaid,{clientCount:1,projectCount:1,unitCount:1})
})


test('待入对账单的项目合并展示时汇总付款状态，跟进次数按数值筛选排序',()=>{
 const rows=buildFinanceAuditRows([
 {...unit('full',[project('full','A','individual',true)]),payment_status:'full',ledger_payment_label:'已付全款',ledger_received_totals:{CNY:'100'},ledger_payment_difference:{CNY:'0'}},
 {...unit('unpaid',[project('unpaid','A','individual',true)]),payment_status:'unpaid',ledger_payment_label:'未付款',ledger_payment_difference:{CNY:'-100'}},
 ])
 assert.equal(rows.length,1)
 assert.equal(rows[0].statusLabel,'部分已付款')
 assert.equal(rows[0].statusRow.payment_status,'deposit')
 assert.equal(rows[0].statusRow.payment_difference.CNY,'-100.00')
 const data=[{...rows[0],customerId:'a',followupKnown:true,followup:{count:12,people:[{person_name:'张三',count:12}]}},{...rows[0],id:'b',customerId:'b',followupKnown:true,followup:{count:2,people:[{person_name:'李四',count:2}]}}]
 assert.equal(arrangeFinanceAuditRows(data,{}, {prop:'followupCount',order:'ascending'})[0].customerId,'b')
 assert.equal(arrangeFinanceAuditRows(data,{followupPeople:'张三 12'}).length,1)
})


test('追账付款状态支持多选或组合与全款差额筛选',()=>{
 const rows=buildFinanceAuditRows([
 {...unit('full',[project('full','A')]),payment_status:'full',ledger_payment_label:'已付全款',ledger_payment_difference:{CNY:'10'}},
 {...unit('partial',[project('partial','B')]),payment_status:'deposit',ledger_payment_label:'部分已付款',ledger_payment_difference:{CNY:'-50'}},
 {...unit('unpaid',[project('unpaid','C')]),payment_status:'unpaid',ledger_payment_label:'未付款',ledger_payment_difference:{CNY:'-100'}},
 ])
 assert.equal(arrangeCollectionRows(rows).length,2)
 assert.deepEqual(arrangeCollectionRows(rows,{paymentStatus:['full_mismatch']}).map(row=>row.id),['full'])
 assert.equal(arrangeCollectionRows(rows,{paymentStatus:['unpaid','partial']}).length,2)
 assert.equal(arrangeCollectionRows(rows,{paymentStatus:['paid']}).length,2)
})


test('客户简称仅按客户ID合并，分页从分组中间开始仍显示，空客户不误合并',async()=>{
  const {auditCustomerSpans}=await import('../src/utils/financeAuditRows.js')
  const rows=[{customerId:'a'},{customerId:'a'},{customerId:'b'},{customerId:'b'},{customerId:null},{customerId:null}]
  assert.deepEqual(auditCustomerSpans(rows),[2,0,2,0,1,1])
  assert.deepEqual(auditCustomerSpans(rows.slice(1)),[1,2,0,1,1])
  assert.deepEqual(auditCustomerSpans([{customerId:'a'},{customerId:'b'},{customerId:'a'}]),[1,1,1])
})


test('子客户合并只依据当前可见连续行，筛选分页和交错排序不沿用旧跨度',async()=>{
 const {auditSubClientSpans}=await import('../src/utils/financeAuditRows.js')
 const rows=[{customerId:'a',subKey:'x',subClientSpan:4},{customerId:'a',subKey:'x',subClientSpan:0},{customerId:'a',subKey:'y',subClientSpan:0},{customerId:'a',subKey:'x',subClientSpan:0},{customerId:'b',subKey:'x',subClientSpan:0}]
 assert.deepEqual(auditSubClientSpans(rows),[2,0,1,1,1])
 assert.deepEqual(auditSubClientSpans(rows.slice(1)),[1,1,1,1])
 assert.deepEqual(auditSubClientSpans([rows[0],rows[2],rows[1]]),[1,1,1])
 assert.deepEqual(auditSubClientSpans([rows[1],rows[3]]),[2,0])
})
