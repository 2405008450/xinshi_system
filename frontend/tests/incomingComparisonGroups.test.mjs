import test from 'node:test'
import assert from 'node:assert/strict'
import {clockSections,rankedComparisonTabs,comparisonTabCounts,proofGapLabel,hasProofTabs,proofTabs,comparisonTitles} from '../src/utils/incomingComparisonGroups.js'

test('仅相关登记有水单时显示独立四项，未识别的截图也可核实',()=>{
  assert.deepEqual(proofTabs.map(key=>comparisonTitles[key]),[
    '水单：客户名＋同额＋日期＋时间','水单：户名＋同额＋日期＋时间','水单：同额＋日期＋时间','水单：待核实'])
  assert.deepEqual(rankedComparisonTabs.slice(0,4),proofTabs)
  assert.equal(hasProofTabs({ranked:[],payments:[{}],proof_clock:[]}),false)
  assert.equal(hasProofTabs({ranked:[],payments:[{proof:{group:'proof_review'}}]}),true)
  assert.equal(hasProofTabs({ranked:[],proof_clock:[{proof:{mode:'A'}}]}),true)
})

test('跨日与同日超时按实际时长共同排序',()=>{
  const rows=[172800,181,169200,120].map(gap=>({proof:{mode:'A',kind:'late',gap}}))
  assert.deepEqual(clockSections(rows,'A')[2].list.map(i=>i.proof.gap),[120,181,169200,172800])
  assert.equal(proofGapLabel(169200),'1 天 23 小时 0 分 0 秒')
  assert.equal(proofGapLabel(181),'3 分 1 秒')
})
import {reviewDisplayStatus,recommendedPending,selectionPending} from '../src/utils/incomingReviewKinds.js'

test('水单日期时间金额单独统计，按时差或登记金额差排序，推荐不等于关联',()=>{
  const entry=(mode,kind,gap,delta=0)=>({proof:{mode,kind,gap,delta}})
  const data={ranked:[],proof_clock:[entry('A','late',501),entry('A','late',181),
    entry('A','amount',30,'11.00'),entry('A','amount',170,'2.00'),entry('B','round',10)]}
  assert.equal(rankedComparisonTabs.length,10)
  assert.equal(comparisonTabCounts({},data).proof_clock,5)
  const rows=rankedComparisonGroups(data).proof_clock
  const [,round,late,amount]=clockSections(rows,'A')
  assert.equal(round.list.length,0)
  assert.deepEqual(late.list.map(i=>i.proof.gap),[181,501])
  assert.deepEqual(amount.list.map(i=>i.proof.delta),['2.00','11.00'])
  assert.equal(clockSections(rows,'B')[1].list.length,1)
  assert.equal(reviewDisplayStatus({proof_recommended:true},'需人工核对'),recommendedPending)
  assert.equal(reviewDisplayStatus({},'需人工核对'),selectionPending)
})
import {candidateBasis,ownerHeading,customerTip,comparisonMatchTarget,matchesComparison,rankedComparisonGroups,firstComparisonTab} from '../src/utils/incomingComparisonGroups.js'

test('人工进账核对入口优先打开非空结果，户名待核实仍展示同额和日期候选',()=>{
  const data={ranked:[],near:[{}],projects:[]}
  assert.equal(firstComparisonTab(data,'alipay'),'near')
  data.projects.push({})
  assert.equal(firstComparisonTab(data,'alipay'),'projects')
  data.ranked.push({names:[]})
  assert.equal(firstComparisonTab(data,'alipay'),'exact')
  data.ranked.push({names:[],rule:'C'})
  assert.equal(firstComparisonTab(data,'alipay'),'eligible')
  data.ranked.push({names:['甲'],rule:'C'})
  assert.equal(firstComparisonTab(data,'alipay'),'combined_date')
})

test('各收款账户按支付方式、规则和距离排序，交叉匹配互斥，实际待收同额成组',()=>{
  const item=(key,rule,method_same,distance,net_exact=false,names=['甲'])=>
    ({key,rule,method_same,distance,created_gap:distance,net_exact,names})
  const ranked=[item(1,'A',false,0),item(2,'C',true,1),item(3,'A',true,4),
    item(4,'B',true,0),item(5,'A',true,1),item(6,null,true,4),item(7,null,true,2),
    item(8,'E',false,10,true,[]),item(9,'D',true,1,true,[]),item(10,null,false,1)]
  const data=rankedComparisonGroups({ranked,near:[{gap:'10'},{gap:'2'}],projects:[]})
  const keys=items=>items.map(i=>i.key)
  assert.deepEqual(keys(data.combined_date),[5,3,4,2,1])
  assert.deepEqual(keys(data.combined),[7,6,10])
  assert.deepEqual(keys(data.eligible),[9,8])
  assert.deepEqual(keys(data.exact),[5,3,4,2,7,6,1,10])
  assert.deepEqual(data.near.map(i=>i.gap),['2','10'])
})

test('折叠订单的名称、编号、来稿日期与客户名可以跨字段组合搜索',()=>{
  const row={module:'translation',client:'a',clientName:'客户甲',orders:['TP-01','TP-02']}
  const orders={translation:{a:{'TP-02':{name:'合同',date:'2026-12-05'}}}}
  assert.ok(matchesComparison(row,orders,'合同 tp-02 2026/12/05 客户甲'))
  assert.ok(!matchesComparison(row,orders,'合同 客户乙'))
})

test('右侧匹配区分未收项目和已有付款，存在多笔同额登记时不默认选中第一笔',()=>{
  const p={payment_id:'p1',date_status:'missing'}
  const item={...p,registration_only:true,registrations:[p]}
  assert.deepEqual(comparisonMatchTarget({key:'unit',registrations:[p]}),{payment:false,paymentId:''})
  assert.deepEqual(comparisonMatchTarget(item),{payment:true,paymentId:'p1'})
  assert.deepEqual(comparisonMatchTarget({...item,registrations:[p,{payment_id:'p2'}]}),{payment:true,paymentId:''})
  assert.deepEqual(comparisonMatchTarget(p),{payment:true,paymentId:'p1'})
})

test('星号位置不显示百分比，兼容旧快照和暂存户名',()=>{
  const row={ocr_payer_text:'＊ * 星',customer_hint:{kind:'masked',count:1}}
  assert.equal(candidateBasis(row,{name_basis:'户名待核实，星号位置匹配',name_score:1}),'户名待核实，星号位置匹配 · 共3个字符，已知1个，隐藏2个')
  assert.equal(ownerHeading(row),'星号匹配 · 1个候选客户')
  assert.equal(customerTip(row),'')
  assert.equal(ownerHeading({...row,bound_client:'a',assigned_client:'一番星'}),'已绑定 · 一番星')
})

test('近似提示显示新候选数，不用旧分派名单推断归属',()=>{
  const row={customer_hint:{kind:'similar',count:2,best:{name:'甲乙丙丁',percent:75}}}
  assert.equal(ownerHeading(row),'近似匹配 · 2个候选客户')
  assert.match(customerTip(row),/甲乙丙丁（75%）等 2 家/)
  assert.equal(customerTip({...row,target:{}}),'')
})

test('水单按登记分组，四项符合优先，保留每笔的付款编号',()=>{
  const payments=['proof_time','proof_exact','proof_review','proof_exact'].map((group,i)=>({
    payment_id:'p'+i,proof:{group,gap:90-i},date_status:'missing'
  }))
  const data={ranked:[],payments}
  const groups=rankedComparisonGroups(data)
  assert.equal(firstComparisonTab(data,'alipay'),'proof_exact')
  assert.deepEqual(groups.proof_exact.map(i=>i.payment_id),['p3','p1'])
  assert.equal(groups.proof_time,undefined)
  assert.equal(groups.proof_review.length,2)
  const current=rankedComparisonGroups({...data,proof_clock:[{payment_id:'p0',proof:{mode:'A'}}]})
  assert.equal(current.proof_review.length,1)
  assert.equal(current.proof_clock.length,1)
  assert.deepEqual(comparisonMatchTarget(groups.proof_exact[0]),{payment:true,paymentId:'p3'})
})

test('水单交易日与项目日期分别计算，点选水单按实付编号关联',()=>{
  const proof={group:'proof_direct',day:'2026-12-17'}
  const data={ranked:[{names:['客户甲'],rule:'C'}],payments:[{payment_id:'posted',proof}]}
  const groups=rankedComparisonGroups(data)
  assert.equal(firstComparisonTab(data,'alipay'),'proof_direct')
  assert.equal(groups.proof_direct.length,1)
  assert.equal(groups.combined_date.length,1)
  assert.equal(groups.proof_exact.length,0)
  assert.deepEqual(comparisonMatchTarget(groups.proof_direct[0]),{payment:true,paymentId:'posted'})
})
