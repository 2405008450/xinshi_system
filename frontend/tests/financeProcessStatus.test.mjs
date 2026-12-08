import test from 'node:test'
import assert from 'node:assert/strict'
import {financeProcessCompletion as completion,normalizeFinanceProcessRows,financeWorkloadMatch} from '../src/utils/financeProcessStatus.js'
test('零工作量及零单价属于已填写；空值不算填写',()=>{
 assert.deepEqual(completion({payload:{rates:[{quantity:0,amount:0}]}},'annotation'),{workload:true,price:true})
 assert.deepEqual(completion({payload:{rates:[{quantity:null,amount:''}]}},'annotation'),{workload:false,price:false})
})
test('固定收费无工作量要求，金额可为零；汇总要求全部子项完整',()=>{
 assert.deepEqual(completion({payload:{settlement:{pricing_mode:'fixed'},fixed_totals:[{amount:0}]}},'interpretation'),{workload:true,price:true})
 assert.deepEqual(completion({price_aggregate:true,children:[{payload:{rates:[{quantity:3,amount:5}]}},{payload:{rates:[{quantity:2,amount:null}]}}]},'annotation'),{workload:true,price:false})
})
test('招聘薪资计费必须有薪资及倍数；笔译沿用后端核对结果',()=>{
 assert.equal(completion({payload:{salary_pricing:true,salary_basis:5000,salary_multiplier:null,rates:[{quantity:2,amount:1}]}},'recruitment').price,false)
 assert.deepEqual(completion({ledgerWordCountFilled:true,ledgerUnitPriceFilled:false},'translation'),{workload:true,price:false})
})


const leaf=(id,metrics=['words'],selected=metrics)=>({id,orderNo:'TP-TEST.'+id,projectName:'子订单'+id,languagePair:'英语→中文',wordCountMatrix:{company:Object.fromEntries(metrics.map(metric=>[metric,0]))},prices:selected.map(metric=>({metric,amount:0})),quotationRequired:false,statementRequired:false,billingTaxMode:'excl_tax'})
test('子订单递归补全字段，母订单显示缺填数；后台语种缺填提示优先',()=>{
 const root={id:'root',orderNo:'TP-TEST',projectName:'母订单',clientShortName:'客户简称',clientManager:'客户经理',priceAggregate:true,children:[leaf('a'),{...leaf('b'),wordCountMatrix:{},prices:[{metric:'words',amount:null}]}],missingChildOrders:{languagePair:['TP-TEST.b']}}
 const row=normalizeFinanceProcessRows([root],'translation')[0]
 assert.equal(row.children[1].order_no,'TP-TEST.b');assert.equal(row.children[1].project_name,'子订单b')
 assert.equal(row.children[1].client_short_name,'客户简称');assert.equal(row.children[1].manager_name,'客户经理');assert.equal(row.children[1].rootId,'root')
 assert.equal(row.completion.workload,false);assert.equal(row.completion.price,false)
 assert.deepEqual(row.missingChildren.workload.map(row=>row.id),['b'])
 assert.deepEqual(row.missingChildren.price.map(row=>row.id),['b'])
 assert.equal(row.directionFilled,false);assert.equal(row.children[1].directionFilled,false)
})
test('同级口径分别识别完全不符、部分相符和全部相符；不同数量不影响一致性',()=>{
 const normalized=children=>normalizeFinanceProcessRows([{id:'root',priceAggregate:true,children}],'translation')[0]
 const none=normalized([leaf('a',['words']),leaf('b',['characters_no_spaces'])])
 assert.equal(financeWorkloadMatch(none,'units','none'),true);assert.equal(financeWorkloadMatch(none,'statistics','none'),true)
 const partial=normalized([leaf('a',['words','characters_no_spaces']),leaf('b',['words'])])
 assert.equal(financeWorkloadMatch(partial,'units','partial'),true);assert.equal(financeWorkloadMatch(partial,'statistics','partial'),true)
 const same=normalized([leaf('a'),{...leaf('b'),wordCountMatrix:{company:{words:300}}}])
 assert.equal(same.workloadIssues.length,0)
 const unknown=normalized([leaf('a'),{id:'b',prices:[],wordCountMatrix:{}}])
 assert.equal(unknown.workloadIssues.length,0)
})
test('分别比较相同父级下的子订单；无统一共同项时完全不符',()=>{
 const root={id:'root',children:[{...leaf('branch1'),children:[leaf('a',['words']),leaf('b',['words'])]},{...leaf('branch2'),children:[leaf('c',['pages']),leaf('d',['pages'])]}]}
 const row=normalizeFinanceProcessRows([root],'translation')[0]
 assert.equal(row.workloadIssues.length,0)
 const crossed=normalizeFinanceProcessRows([{id:'root',children:[leaf('a',['words','pages']),leaf('b',['words','characters_no_spaces']),leaf('c',['pages','characters_no_spaces'])]}],'translation')[0]
 assert.equal(financeWorkloadMatch(crossed,'units','none'),true)
})
test('无需报价单及无需对账单属于已填写；税口径默认推算不冒充明确填写',()=>{
 const rows=normalizeFinanceProcessRows([{id:'a',quotationRequired:false,statementRequired:false,billingTaxMode:null,effectiveBillingTaxMode:'incl_tax'},{id:'b',quotationRequired:true,statementRequired:true,billingTaxMode:'excl_tax'}],'translation')
 assert.deepEqual(rows[0].requirements,{quotation:true,statementRequirement:true,tax:false})
 assert.equal(rows[1].requirements.tax,true)
})

import {financeProcessTaxPriceCompletion,financeProcessPriceMatch} from '../src/utils/financeProcessStatus.js'
test('四类项目按税价筛选，零值已填，两种已填可分别命中',()=>{
 for(const module of ['translation','interpretation','annotation','recruitment']){
  const price={tax_prices:{unit_price_incl_tax:0,unit_price_excl_tax:12}}
  const row=module==='translation'?{prices:[price]}:{payload:{rates:[price]}}
  for(const state of ['incl_tax','excl_tax','both'])assert.equal(financeProcessPriceMatch(row,module,state),true,module+state)
  assert.equal(financeProcessPriceMatch(row,module,'missing'),false)
  price.tax_prices.unit_price_excl_tax=null
  assert.equal(financeProcessPriceMatch(row,module,'incl_tax'),true)
  assert.equal(financeProcessPriceMatch(row,module,'both'),false)
  assert.equal(financeProcessPriceMatch(row,module,'excl_tax'),false)
 }
})
test('对应税价要求全部收费行填写，汇总订单递归核对',()=>{
 const a={prices:[{taxPrices:{unitPriceInclTax:2,unitPriceExclTax:1}}]}
 const b={prices:[{taxPrices:{unitPriceInclTax:3}}]}
 const root={priceAggregate:true,children:[a,b]}
 assert.deepEqual(financeProcessTaxPriceCompletion(root,'translation'),{incl_tax:true,excl_tax:false})
 assert.equal(financeProcessPriceMatch(root,'translation','both'),false)
 b.prices.push({taxPrices:{unitPriceExclTax:4}})
 assert.equal(financeProcessPriceMatch(root,'translation','missing'),true)
})
test('固定收费与薪资倍数使用对应税口径，不把旧单价视为两种税价',()=>{
 assert.equal(financeProcessPriceMatch({pricingMode:'fixed',adjustedTotal:0,adjustedTotalInclTax:1},'translation','both'),true)
 assert.equal(financeProcessPriceMatch({payload:{settlement:{pricing_mode:'fixed'},fixed_totals:[{tax_prices:{total_incl_tax:0}}]}},'interpretation','incl_tax'),true)
 const row={payload:{salary_pricing:true,salary_basis:5000,salary_multiplier:0,settlement:{tax_basis:'excl_tax'},rates:[{}]}}
 assert.deepEqual(financeProcessTaxPriceCompletion(row,'recruitment'),{incl_tax:false,excl_tax:true})
 row.payload.salary_multiplier=null
 assert.equal(financeProcessPriceMatch(row,'recruitment','missing'),true)
})
