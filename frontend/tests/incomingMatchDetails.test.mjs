import test from 'node:test'
import assert from 'node:assert/strict'
import { automaticAccounts } from '../src/utils/incomingAccounts.js'
import { matchesIncomingEntry } from '../src/utils/incomingEntrySearch.js'
import { incomingPayerSummary, incomingMatchSteps, incomingMatchWarnings } from '../src/utils/incomingMatchDetails.js'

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
