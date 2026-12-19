import assert from 'node:assert/strict'
import test from 'node:test'
import {recentExtractions,extractionKey,incomingAccountBreakdown,incomingHistoryView,latestIncomingRows,recognitionIssue,sourceAmount} from '../src/utils/incomingHistory.js'

const before = Object.freeze({
  payer:'测试股份有限公司', amount:'358.00', at:'2026-12-17T01:00:00+08:00',
  extracted_at:'2026-12-18T16:47:48+08:00', account:'gz_gf', line:2, image:'A'
})
const after = Object.freeze({...before, amount:'+¥358.000', at:'2026-12-17T15:59:59Z',
  extracted_at:'2026-12-18T17:23:12+08:00', image:'B'})

test('同日同户名同金额也保留独立冲突对比入口',()=>{
  const conflict={...before,recheck_conflict:true}
  const result=incomingHistoryView([conflict,after])
  assert.equal(result.rows.length,2)
  assert.ok(result.rows.includes(conflict))
})

test('提取选择按银行、截图和原时间去重，分次载入历史覆盖批次',()=>{
  const rows=[1,4,2,3].map(i=>({...before,receipt:'r',extracted_at:'2026-12-17T14:00:00.00000'+i+'+08:00'}))
  rows[0].archived_override=true
  rows.push({...rows[1],line:3},{...after,account:'sh_gf'},{...after,extracted_at:null})
  const first=recentExtractions(rows,['gz_gf'],3)
  assert.equal(first.more,true)
  assert.deepEqual(first.items.map(i=>i.key),[rows[1],rows[3],rows[2]].map(extractionKey))
  const next=recentExtractions(rows,['gz_gf'],6)
  assert.equal(next.more,false)
  assert.equal(next.items.length,4)
  assert.equal(next.items[3].row.archived_override,true)
  assert.equal(recentExtractions(rows,['gz_gf','sh_gf'],3).items[0].row.account,'sh_gf')
  assert.equal(recentExtractions(rows,['gz_gf','sh_gf'],3,'sh_gf/B').items.length,1)
  assert.deepEqual(recentExtractions(rows,[],3),{items:[],more:false})
})

test('同名同额同日跨渠道分别汇总，覆盖版本仅增加提取次数',()=>{
  const entries=[before,{...after,image:'A'},{...before,account:'sh_gf'},{...after,account:'other'}]
  const rows=latestIncomingRows(entries)
  assert.equal(rows.length,3)
  assert.deepEqual(incomingAccountBreakdown(['sz_pa_mobile','gz_gf','sh_gf'],entries,rows),[
    {key:'sz_pa_mobile',images:0,batches:0,count:0},
    {key:'gz_gf',images:1,batches:2,count:1},
    {key:'sh_gf',images:1,batches:1,count:1},
  ])
})

test('同一交易日只保留最新提取，旧记录按提取时间逆序归入历史，不改变原流水',()=>{
  const archive = {...before,archived_override:true,extracted_at:'2026-12-18T08:47:47Z'}
  for (const list of [[before,after,archive],[archive,after,before]]) {
    const rows = latestIncomingRows(list)
    assert.equal(rows.length,1)
    assert.equal(rows[0].image,'B')
    assert.deepEqual(rows[0].previousExtractions,[before,archive])
    assert.equal(before.previousExtractions,undefined)
  }
})
test('原图金额可用于归组，无金额、无名或无日期的行保留，收支未核实不转正',()=>{
  for(const field of ['unverified_amount','possible_income']){
    const [current] = latestIncomingRows([before,{...after,amount:null,[field]:'358'}])
    assert.deepEqual(current.previousExtractions,[before])
    assert.equal(current.amount,null)
  }
  for(const key of ['at','payer','amount']){
    const missing = {...before,[key]:''}
    assert.equal(latestIncomingRows([missing,{...missing}]).length,2)
  }
})
test('按交易日和币种精确归组，不跨日期、不模糊匹配户名和金额',()=>{
  const entries = [before,{...before,payer:before.payer+'分公司'},{...before,currency:'USD'},
    {...before,at:'2026-12-17T16:00:00Z'},{...before,amount:'358.01'}]
  assert.deepEqual(latestIncomingRows(entries),entries)
  assert.equal(latestIncomingRows([{...before,amount:'2,345.10'},{...after,amount:'2345.1'}]).length,1)
})
test('提取时间相同优先当前版本，保留此前已入账记录及其操作历史',()=>{
  const archived = {...before,archived_override:true, target:{key:'A'},history:[{stage:'mid'}]}
  const [row] = latestIncomingRows([archived,before])
  assert.equal(row.archived_override,undefined)
  assert.equal(row.previousExtractions[0].target.key,'A')
  assert.equal(row.previousExtractions[0].history[0].stage,'mid')
})

const normal=Object.freeze({...before,counterparty:'00123',fingerprint:'f',at:'2026-12-17T19:29:24+08:00'})
const conflict=Object.freeze({...normal,image:'B',amount:null,fingerprint:null,ocr_income:'358.00',
  reason:'请核实收支列及金额',recognition_issue:'收入 358.00 元、支出 1.00 元同时有值，请核实收支列',
  extracted_at:'2026-12-18T17:23:12+08:00'})
test('三次提取，中间一次收支冲突归入历史，保留原值与异常原因，不重复计入金额',()=>{
  const latest={...normal,image:'C',at:'2026-12-17T11:29:24Z',extracted_at:'2026-12-18T21:19:11+08:00'}
  for (const list of [[normal,conflict,latest],[latest,normal,conflict]]) {
    const rows=latestIncomingRows(list)
    assert.equal(rows.length,1)
    assert.equal(rows[0].image,'C')
    assert.deepEqual(rows[0].previousExtractions,[conflict,normal])
    assert.equal(sourceAmount(conflict),'358.00')
    assert.match(recognitionIssue(conflict),/支出 1.00 元/)
    assert.equal(conflict.amount,null)
    assert.equal(conflict.fingerprint,null)
  }
  assert.deepEqual(latestIncomingRows([conflict]),[conflict])
  assert.equal(latestIncomingRows([normal,conflict])[0].image,'A')
})
test('异常原表收入只按同账户、同户名、同账号、完整交易时刻和同币金额归档',()=>{
  for (const patch of [{account:'sh_gf'},{payer:'另一户名'},{counterparty:'000123'},{counterparty:''},
    {at:'2026-12-17T19:29:25+08:00'},{date_only:true},{at:null},{ocr_income:''},{ocr_income:'357.75'},{currency:'USD'}]){
    const rows=[{...conflict,...patch},normal]
    assert.deepEqual(latestIncomingRows(rows),rows,JSON.stringify(patch))
  }
  assert.equal(recognitionIssue({...conflict,manual_input:true}),'')
  assert.equal(recognitionIssue({...conflict,target:{}}),'')
})

const registered = Object.freeze({
  ...normal, receipt:'receipt-A', line:-1, source_event:0, source_line:2,
  target:{label:'模拟结算单',period:'2026-12',mid_no:2}, stage:'mid', reviewer:'模拟核对人',
  history:[{resolution:'人工核对'}],
})
const repeated = Object.freeze({
  ...normal, receipt:'receipt-B', image:'B', line:4, extracted_at:after.extracted_at,
  duplicate_of:{receipt:registered.receipt,image:registered.image,line:registered.line},
  duplicate_payment:{label:'模拟结算单',period:'2026-12',stage:'mid',mid_no:2,amount:'358.00'},
})

test('同一付款跨截图重复提取且复读户名不同，按原登记行归档，保留所有版本和人工核对历史',()=>{
  const corrected = {...repeated, payer:'广州'+repeated.payer, fingerprint:'new', ocr_fingerprint:'f',
    extracted_at:'2026-12-18T17:23:12.000001+08:00',source_event:1}
  const archive = {...registered,archived_override:true,source_event:2,extracted_at:'2026-12-18T18:30:00+08:00'}
  const unconfirmed = {...after,line:5,extracted_at:'2026-12-18T18:20:00+08:00',amount:null,possible_income:'358.00'}
  const entries = [corrected,archive,unconfirmed,registered,repeated]
  for (const input of [entries,[...entries].reverse()]) {
    const {rows,detached,duplicateCount} = incomingHistoryView(input)
    assert.equal(duplicateCount,2)
    assert.deepEqual(detached,[])
    assert.equal(rows.length,1)
    assert.deepEqual(rows[0],{...registered,previousExtractions:[archive,unconfirmed,corrected,repeated]})
  }
  assert.equal(registered.previousExtractions,undefined)
})

test('按提取日或截图只查到重复流水时仅供备查，不能借用同组已覆盖、已撤销或其他原付款',()=>{
  const newest = {...repeated, image:'C', extracted_at:'2026-12-18T18:00:01+08:00'}
  assert.deepEqual(incomingHistoryView([repeated,newest]),{rows:[],detached:[newest,repeated],duplicateCount:2})
  for(const patch of [{archived_override:true},{excluded:true},{receipt:'other'},{line:2},
    {resolution:'已取消核对',target:null},{account:'sh_gf'}]) {
    const inactive = {...registered,...patch}
    const result = incomingHistoryView([inactive,repeated])
    assert.deepEqual(result,{rows:[inactive],detached:[repeated],duplicateCount:1})
  }
  const wrongAccount = {...registered,account:'sh_gf'}
  const unrelated = {...registered,receipt:'other'}
  assert.deepEqual(incomingHistoryView([wrongAccount,unrelated,repeated]).detached,[repeated])
})

test('旧版重复提示无来源指针时仅关联唯一可核实的同账户原付款',()=>{
  const legacy = {...repeated,duplicate_of:undefined,amount:null}
  assert.deepEqual(incomingHistoryView([legacy,registered]),{
    rows:[{...registered,previousExtractions:[legacy]}],detached:[],duplicateCount:1,
  })
  assert.equal(sourceAmount(legacy),'358.00')
  const other = {...registered,receipt:'other'}
  for (const entries of [[other,registered],[{...other,account:'sh_gf'}],
    [{...other,target:{...other.target,mid_no:3}}],[{...other,archived_override:true}]]) {
    assert.deepEqual(incomingHistoryView([...entries,legacy]).detached,[legacy])
  }
})
