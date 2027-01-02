import test from 'node:test'
import assert from 'node:assert/strict'
import {topComparisonCandidates,confirmedCandidate,confirmedComparisons} from '../src/utils/incomingComparisonGroups.js'

test('已核对按付款去重，保留水单详情和同项目不同笔付款',()=>{
  const first={key:'a',payment_id:'p1',review_status:'系统已成功核对'}
  const proof={...first,proof:{mode:'A'}}
  const second={key:'a',payment_id:'p2',review_status:'人工已核对'}
  const project={key:'b',review_status:'人工已核对、系统已成功核对'}
  assert.deepEqual(confirmedComparisons({proof_clock:[proof],payments:[first,second],
    projects:[{key:'a',review_status:first.review_status},project]}),[proof,second,project])
})

test('已核对的付款不能再次关联，混合登记仅保留待核对项',()=>{
  const done={review_status:'系统已成功核对'}
  const pending={review_status:'已人工登记付款（待流水进账核对）'}
  assert.equal(confirmedCandidate({registrations:[done,done]}),true)
  assert.equal(confirmedCandidate({...done,registrations:[done,pending]}),false)
  assert.deepEqual([done,pending].filter(i=>!confirmedCandidate(i)),[pending])
  assert.equal(confirmedCandidate({review_status:'已系统自动匹配但存疑'}),false)
  assert.equal(confirmedCandidate({}),false)
})

test('前三推荐按页签顺序取不同结算单元，重复命中优先保留首个付款依据',()=>{
  const groups={
    proof_exact:[{key:'a',payment_id:'p1'},{key:'a',payment_id:'p2'}],
    proof_direct:[{key:'a'},{key:'b'}],
    proof_review:[{key:'c'}],combined_date:[{key:'d'}]
  }
  assert.deepEqual(topComparisonCandidates(groups,'alipay').map(({item,tab})=>[tab,item.payment_id||item.key]),
    [['proof_exact','p1'],['proof_direct','b'],['proof_review','c']])
  assert.deepEqual(topComparisonCandidates(groups,'shop').map(r=>r.item.key),['c'])
})

test('前三推荐合排同额时间和待核实，保留来源和原页签顺序',()=>{
  const cross={key:'TP-261229-018',proof:{mode:'A',kind:'late',gap:86272},proof_rank:[4,1,0,0,86272]}
  const same={key:'TP-261228-025',proof:{group:'proof_review'},proof_rank:[2,0,0,0,0]}
  const groups={proof_clock:[cross],proof_review:[same],proof_direct:[{key:'direct'}]}
  assert.deepEqual(topComparisonCandidates(groups).map(r=>[r.tab,r.item.key]),
    [['proof_direct','direct'],['proof_review',same.key],['proof_clock',cross.key]])
  assert.deepEqual(groups.proof_clock,[cross])
  assert.deepEqual(groups.proof_review,[same])
})

test('前三推荐复用水单分组和时差排序，不受折叠和分页影响',()=>{
  const groups={proof_clock:[
    {key:'a',proof:{mode:'B',kind:'match',gap:1}},
    {key:'b',proof:{mode:'A',kind:'round',gap:20}},
    {key:'c',proof:{mode:'A',kind:'match',gap:100}},
    {key:'d',proof:{mode:'A',kind:'match',gap:60}}
  ]}
  assert.deepEqual(topComparisonCandidates(groups).map(r=>r.item.key),['d','c','b'])
  assert.deepEqual(topComparisonCandidates({}),[])
  assert.deepEqual(topComparisonCandidates({combined:[{key:'a'}],exact:[{key:'a'},{key:'b'}],near:[{key:'c'}]}).map(r=>r.item.key),['a','b','c'])
})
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

test('待核实优先使用水单日期，缺失时按登记日或区间排序，缺时间不生成时差',()=>{
  const make=(id,start_date,day,gap)=>({id,start_date,proof:{group:'proof_review',day,gap}})
  const payments=[make('unknown'),make('far','2026-12-29','2027-01-01'),
    make('near','2026-12-28'),make('same','2026-12-29'),make('clock',null,'2026-12-29',70),
    {...make('range','2026-12-25'),is_range:true,end_date:'2026-12-30'}]
  const rows=rankedComparisonGroups({ranked:[],payments},'2026-12-28T17:00:00Z').proof_review
  assert.deepEqual(rows.map(r=>r.id),['clock','same','range','near','far','unknown'])
  assert.match(rows[1].reviewDateHint,/登记付款日期.*同日/)
  assert.equal(rows[1].proof.gap,undefined)
  assert.match(rows[4].reviewDateHint,/水单日期.*相差 3 天/)
})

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
  assert.deepEqual(keys(data.exact),[])
  assert.deepEqual(data.near.map(i=>i.gap),['2','10'])
})

test('系统已核对仅供复查，跨页签按最早命中去重，计数与前三一致',()=>{
  const done={key:'done',review_status:'系统已成功核对'}
  const proof={key:'a',payment_id:'a1',proof:{group:'proof_direct'}}
  const data={payments:[proof],ranked:[done,{key:'a',names:['甲'],rule:'A'},{key:'b'}],
    near:[done,{key:'a'},{key:'b'},{key:'c'}],projects:[done,{key:'c'}]}
  const groups=rankedComparisonGroups(data)
  assert.deepEqual(topComparisonCandidates(groups).map(i=>i.item.key),['a','b','c'])
  assert.deepEqual(Object.values(comparisonTabCounts({},data)),[0,1,0,0,0,0,0,1,1,0])
  assert.deepEqual(confirmedComparisons(data),[done])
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

import {currentMatchLocation} from '../src/utils/incomingComparisonGroups.js'

test('本笔定位只还原本笔付款，按真实分组显示名次且不改变候选状态',()=>{
  const row={target:{key:'k'},registered_link:{payment_id:'p'},account:'lulu'}
  const clock=(key,id,gap)=>({key,payment_id:id,proof:{mode:'A',kind:'late',gap}})
  const current={...clock('k','p',600),review_status:'人工已核对',review_links:[{same:true}]}
  const other={...clock('k','q',350),review_status:'系统已成功核对',review_links:[{same:false}]}
  const data={ranked:[],payments:[],proof_clock:[current,other,clock('second','b',400)]}
  const result=currentMatchLocation(data,row)
  assert.equal(result.item.payment_id,'p')
  assert.equal(result.rank,2)
  assert.equal(result.position,2)
  assert.equal(result.tabNumber,3)
  assert.equal(result.tab,'proof_clock')
  assert.match(result.group,/超过 5 分钟/)
  assert.equal(current.review_status,'人工已核对')
  assert.equal(currentMatchLocation({...data,proof_clock:[other]},row),null)
})

test('未进入前三时仍定位选项卡，未命中时不按相同金额猜测',()=>{
  const data={ranked:[],near:['a','b','c','d'].map((key,i)=>({key,gap:i,amount:150}))}
  const result=currentMatchLocation(data,{target:{key:'d'}})
  assert.equal(result.rank,0)
  assert.equal(result.position,4)
  assert.equal(result.tabNumber,5)
  assert.equal(result.tab,'near')
  assert.equal(currentMatchLocation(data,{target:{key:'z',amount:150}}),null)
  assert.equal(currentMatchLocation(data,{}),null)
})
