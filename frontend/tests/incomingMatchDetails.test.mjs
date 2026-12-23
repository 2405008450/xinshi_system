import test from 'node:test'
import assert from 'node:assert/strict'
import { automaticAccounts } from '../src/utils/incomingAccounts.js'
import { matchesIncomingEntry } from '../src/utils/incomingEntrySearch.js'
import { incomingBreakdown, incomingPayerSummary, incomingMatchSteps, incomingMatchWarnings } from '../src/utils/incomingMatchDetails.js'

test('历史付款登记提示解释查询范围，只有原核对步骤明确时才判断币种不符', () => {
  const row = {account:'zzf_boc',reason:'未找到赵震锋中行 USD 付款登记'}
  const [warning] = incomingMatchWarnings(row)
  assert.match(warning, /赵震锋中行.*美元（USD）.*同时符合.*价格与付款/)
  assert.ok(matchesIncomingEntry(row, '美元 实收登记'))
  row.match_details = ['客户名：未匹配','付款登记：已找到赵震锋中行，币种均与进账币种 USD 不一致']
  assert.match(incomingMatchWarnings(row)[0], /找到了该付款方式.*不符/)
})

const base = { fingerprint:'demo', payer:'识别到的户名', amount:'358.00', currency:'CNY' }
const reason = '赵震锋中行 CNY 没有同金额的付款登记'

test('核对摘要与六个页签使用相同分组，客户数不能代替候选项目数量',()=>{
  const report={amount:'300.00',currency:'CNY',receivables:5,registrations:24,near:10,payer_count:1,
    project_count:3,rank_counts:{combined_date:0,combined:0,eligible:21,exact:29}}
  const row={...base,account:'alipay',amount_comparison:report}
  const links=(r,data)=>incomingBreakdown(r,'',data).sections.find(s=>s.label==='交叉匹配').items.map(i=>i.text)
  assert.deepEqual(links(row),['客户名＋同额＋日期 0','客户名＋同额 0','同额＋日期 21','同额 8','近似金额 10','客户名候选项目 3'])
  const restricted={report,ranked:[{names:[],rule:'C'},{names:[],rule:null}],projects:[],near:[]}
  assert.deepEqual(links(row,restricted),['客户名＋同额＋日期 0','客户名＋同额 0','同额＋日期 1','同额 1','近似金额 0','客户名候选项目 0'])
  for(const account of ['shop','zzf_icbc']){
    const cross=incomingBreakdown({...row,account}).sections.find(s=>s.label==='交叉匹配')
    assert.deepEqual(cross.items.map(i=>i.disabled),[true,true,false,false,false,true])
    assert.deepEqual(cross.items.filter(i=>!i.disabled).map(i=>i.text),['同额＋日期 21','同额 8','近似金额 10'])
  }
  const manager={...row,comparison_restricted:true}
  assert.ok(links(manager).every(t=>t.endsWith('查看明细')))
  assert.deepEqual(links(manager,restricted),links(row,restricted))
})

test('金额统计独立于自动入账，保留人工确认提醒',()=>{
  const report={amount:'300.00',currency:'CNY',receivables:2,registrations:1,near:3,closest:'298.00',gap:'2.00'}
  for (const account of automaticAccounts) {
    const row={account,amount:'300.00',currency:'CNY',amount_comparison:report,
      reason:'星号户名需人工确认',match_details:['未继续核对应收和付款登记']}
    const {sections}=incomingBreakdown(row)
    const items=sections[0].items
    assert.equal(items.filter(i=>i.matched).length,2)
    assert.ok(items.some(i=>i.near && i.text.includes('298.00，相差 2.00')))
    assert.ok(sections.some(g=>g.items.some(i=>i.warning && i.text.includes('人工确认'))))
    const empty=incomingBreakdown({...row,amount_comparison:{...report,receivables:0,registrations:0,near:0}})
    assert.ok(empty.sections[0].items.some(i=>i.text.includes('已核对，未找到同额应收或付款登记')))
  }
})

test('所有收款渠道显示户名摘要，具体依据、金额、付款登记及未入账原因展开后各显示一次', () => {
  assert.equal(automaticAccounts.length, 13)
  for (const account of automaticAccounts) {
    const payer = '客户名：已匹配'
    const detail = '前 8 个汉字匹配母客户「演示客户」'
    const amount = '未找到同币种同额应收'
    const row = { ...base, account, reason, match_details:[payer, detail, amount, detail, reason, '', null] }
    assert.equal(incomingPayerSummary(row), payer)
    assert.deepEqual(incomingMatchSteps(row), [detail, amount])
    assert.deepEqual(incomingMatchWarnings(row), [reason])
    assert.ok(matchesIncomingEntry(row, '358 前8个汉字 已匹配 演示客户 付款登记'))
    assert.ok(matchesIncomingEntry(row, '需人工核对 客户名:已匹配 358', {resultLabel:'需人工核对'}))
    assert.equal(matchesIncomingEntry(row, '358 未匹配'), false)
  }
})

test('同一中行付款登记失败原因可对应不同的户名结果，不能反推已匹配', () => {
  const row = { ...base, account:'zzf_boc', reason }
  for (const summary of ['客户名：已匹配','客户名：未匹配','客户名：需人工核实']) {
    const data = { ...row, match_details:[summary] }
    assert.equal(incomingPayerSummary(data), summary)
    assert.deepEqual(incomingMatchWarnings(data), [reason])
  }
  assert.equal(incomingPayerSummary(row), '客户名：无核对记录')
})

test('旧流水中仅金额匹配、人工选单、付款关联和撤销不等于客户名匹配', () => {
  const row = { ...base, matched_client:true, target:{clientName:'结算单元客户'} }
  for (const data of [{reviewer:'演示人员'}, {match_origin:'manual'}, {registered_link:{amount:'358.00'}},
      {removed_target:row.target, target:null}]) {
    assert.equal(incomingPayerSummary({...row, ...data}), '客户名：无核对记录')
  }
  assert.equal(incomingPayerSummary({...row, amount_only:true}), '客户名：未匹配')
  assert.equal(incomingPayerSummary({...row, account:'shop', payer:''}), '客户名：未提供')
  assert.equal(incomingPayerSummary({...row, account:'zzf_icbc', payer:''}), '客户名：未提供')
  assert.equal(incomingPayerSummary({...row, account:'zzf_boc', registered_link:{}, match_details:['客户名：未匹配']}), '客户名：未匹配')
  assert.equal(incomingPayerSummary({...row, target:null, sub_client_review:true}), '客户名：二级子客户待核实')
  assert.equal(incomingPayerSummary({...row, target:null, reason:'系统中有同名客户，无法唯一确定'}), '客户名：同名待核实')
  assert.equal(incomingPayerSummary({...row, target:null, mask_priority:true}), '客户名：星号遮挡待核实')
  assert.equal(incomingPayerSummary({...row, target:null, matched_client:false}), '客户名：未匹配')
})

test('同时存在识别提示与差额说明时均保留，旧的存疑状态不重复显示为提示', () => {
  const data = { ...base, fingerprint:null, recognition_issue:'收支列不明', reason:'收支列不明', difference_reason:'存在差额' }
  assert.deepEqual(incomingMatchWarnings(data), ['收支列不明','存在差额'])
  assert.deepEqual(incomingMatchWarnings({...base, reason:'已系统自动匹配但存疑'}), [])
})


test('各账户各结果保留三项，旧记录无凭据不推断日期或户名成功',()=>{
  for(const account of automaticAccounts){
    for(const extra of [{},{target:{},reviewer:'行政'},{excluded:true},{registered_link:{}},{duplicate_payment:{}}]){
      const report=incomingBreakdown({...base,account,at:'2026-12-01',...extra})
      assert.deepEqual(report.sections.slice(0,3).map(g=>g.label),['金额','客户名','日期'])
      assert.ok(report.sections.every(g=>g.items.length))
      assert.ok(report.sections.slice(0,3).every(g=>g.other.length))
      assert.equal(report.sections[2].items[0].text,'已识别交易日期，这条记录未保存日期比对明细')
    }
  }
})

test('星号户名仍显示同额日期统计，无同额时不误报日期异常',()=>{
  for(const account of automaticAccounts){
    const dates={cutoff:'2026-12-10',eligible:1,missing_unit:0,same_day:1,in_range:1,outside_range:1}
    const row={account,payer:'**春',at:'2026-12-09T12:04:45+08:00',amount:'300.00',currency:'CNY',
      reason:'星号户名需人工确认',match_details:['未继续核对应收和付款登记'],
      amount_comparison:{dates,amount:'300.00',currency:'CNY',receivables:2,registrations:3,near:0}}
    const items=incomingBreakdown(row,'2026/12/09 12:04:45').sections[2].items
    assert.equal(items[0].text,'2026/12/09 12:04:45')
    assert.ok(items.some(i=>i.text.includes('2026-12-10')))
    assert.ok(items.some(i=>i.text.includes('同日 1 条')))
    assert.ok(items.some(i=>i.warning && i.text.includes('不在登记的付款区间内')))
    row.amount_comparison.receivables=row.amount_comparison.registrations=0
    assert.match(incomingBreakdown(row).sections[2].items[0].text,/没有可比对的日期/)
  }
})

test('支付宝同额、未匹配客户和日期异常分别展示，保留红色提示',()=>{
  const reason='原登记付款日期缺失或无效，请对照流水核实'
  const {sections}=incomingBreakdown({...base,account:'alipay',reason,
    match_details:['客户名：未匹配','中英文全称及户名前缀均未命中','户名未能确定客户，未核对应收金额',
    '付款登记：公司（赵震锋）支付宝 CNY 共 49 条，其中同额 1 条',reason]})
  assert.ok(sections[0].items.some(i=>i.text==='付款登记同额 1 条'))
  assert.equal(sections[1].items[0].text,'未匹配')
  assert.deepEqual(sections[2].items,[{text:reason,warning:true}])
  assert.ok(sections[3].items[0].text.includes('49 条'))
  assert.ok(sections[1].other.some(r=>r.includes('星号')))
  assert.ok(!sections[0].other.some(r=>r.includes('美元')))
})

test('账户规则隔离，当前已说明的日期规则不重复列入折叠区',()=>{
  const rules=account=>incomingBreakdown({...base,account,match_details:['客户名：已匹配','交易日在付款区间内']}).sections.flatMap(g=>g.other).join(' ')
  assert.match(rules('zzf_cmb'),/折算人民币/)
  assert.match(rules('ljq_boc'),/LUU中行.*不跨币种/)
  assert.doesNotMatch(rules('shop'),/全称|折算|交易日在登记付款区间内/)
  assert.match(rules('shop'),/不足 1 元/)
  assert.match(rules('gz_gf'),/收入列/)
  assert.match(rules('sz_pa_mobile'),/尾号/)
})


test('英文全称命中仅收起同组其他分支，同时保留金额和日期各自的选项',()=>{
  const {sections}=incomingBreakdown({...base,account:'ljq_boc',match_details:[
    '客户名：已匹配','英文全称匹配一级子客户「Demo」','金额：CNY 358.00 匹配有效对账单最终金额',
    '交易时间：3 个未结清的 CNY 单元中，2 个符合时间条件']})
  const [money,name,date]=sections
  assert.ok(name.items.some(i=>i.text.includes('英文全称')))
  assert.ok(!name.other.some(t=>/英文全称|一级子客户/.test(t)))
  assert.ok(name.other.includes('客户全称完全一致'))
  assert.ok(name.other.some(t=>t.includes('前 8 个汉字')))
  assert.ok(!money.other.some(t=>t.includes('有效对账单最终金额')))
  assert.ok(money.other.some(t=>t.includes('LUU中行')))
  assert.ok(date.items.some(i=>i.text.includes('2 个符合时间条件')))
  assert.ok(date.other.some(t=>t.includes('付款区间')))
})
