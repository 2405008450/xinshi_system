import test from 'node:test'
import assert from 'node:assert/strict'
import {serviceFeesForm,additionalFeeLines,additionalFeeRates} from '../src/utils/additionalServiceFees.js'
import {businessAmounts} from '../src/utils/businessFinanceAmounts.js'
import {interpretationFinanceTotals} from '../src/utils/interpretationCustomerFinance.js'
import {calculateTaxOrderPriceTree} from '../src/utils/translationQuantityBasis.js'
const fees={sorting:{amount:2,unit:'pages',currency:'CNY',tax_basis:'excl_tax',tax_prices:{unit_price_incl_tax:3}}}

test('人工计费数量独立保存，零有效；留空待补，切回自动后取最新工作量',()=>{
 const manual={sorting:{...fees.sorting,quantity_mode:'manual',quantity_override:5}}
 assert.equal(serviceFeesForm().sorting.quantity_mode,'auto')
 assert.equal(additionalFeeLines(manual,{counts:{pages:3}})[0].total,'10.00')
 assert.equal(additionalFeeLines(manual,{counts:{pages:9}})[0].quantitySource,'人工调整')
 assert.equal(additionalFeeLines({sorting:{...manual.sorting,quantity_override:0}})[0].total,'0.00')
 assert.equal(additionalFeeLines({sorting:{...manual.sorting,quantity_override:null}},{counts:{pages:3}})[0].total,null)
 assert.equal(additionalFeeLines({sorting:{...manual.sorting,quantity_mode:'auto'}},{counts:{pages:9}})[0].total,'18.00')
 const model={rates:[],additional_fees:manual,workload_counts:{pages:3},settlement:{pricing_mode:'time',tax_basis:'excl_tax'},settlement_adjustments:[],fixed_totals:[],adjusted_totals:[]}
 assert.deepEqual(businessAmounts(model,'excl_tax'),{CNY:'10.00'})
 assert.deepEqual(interpretationFinanceTotals(model,'incl_tax'),{CNY:'15.00'})
 const translated=calculateTaxOrderPriceTree({prices:[],wordCountMatrix:{customer:{pages:3}},additionalFees:manual})
 assert.deepEqual(translated.excl.totals,{CNY:'10.00'})
 assert.deepEqual(translated.incl.totals,{CNY:'15.00'})
})
test('默认页及CNY；取量客户优先，0有效，未填数量不算零',()=>{
 assert.equal(serviceFeesForm().sorting.unit,'pages');assert.equal(serviceFeesForm().layout.currency,'CNY')
 assert.equal(additionalFeeLines(fees,{matrix:{customer:{pages:0},company:{pages:100}}})[0].total,'0.00')
 assert.equal(additionalFeeLines(fees,{matrix:{company:{pages:3}}})[0].total,'6.00')
 assert.equal(additionalFeeLines(fees)[0].total,null)
 assert.deepEqual(additionalFeeRates({additional_fees:fees,workload_counts:{pages:3}})[0].taxPrices,{unitPriceExclTax:2,unitPriceInclTax:3})
})
test('标注招聘总价按币种加费用；薪资倍数不替换整理单价，折扣适用合计',()=>{
 const model={rates:[{amount:10,quantity:2,currency:'CNY',taxPrices:{unitPriceExclTax:10}}],additional_fees:fees,workload_counts:{pages:3},settlement_adjustments:[]}
 assert.deepEqual(businessAmounts(model,'excl_tax'),{CNY:'26.00'})
 assert.deepEqual(businessAmounts({...model,salary_pricing:true,salary_basis:10,salary_multiplier:2},'legacy'),{CNY:'46.00'})
 assert.deepEqual(businessAmounts({...model,settlement_adjustments:[{currency:'CNY',excl_discount:50}]},'excl_tax'),{CNY:'13.00'})
 assert.deepEqual(businessAmounts({...model,workload_counts:{}},'excl_tax'),{})
})
test('口译固定服务费之外加整理费；各税口径独立',()=>{
 const model={rates:[],additional_fees:fees,workload_counts:{pages:3},settlement:{pricing_mode:'fixed',tax_basis:'excl_tax'},fixed_totals:[{currency:'CNY',amount:100,taxPrices:{totalExclTax:100,totalInclTax:106}}],settlement_adjustments:[]}
 assert.deepEqual(interpretationFinanceTotals(model,'excl_tax'),{CNY:'106.00'})
 assert.deepEqual(interpretationFinanceTotals(model,'incl_tax'),{CNY:'115.00'})
})
test('笔译母子订单预览按页数自动追加不同税价，不重复计算',()=>{
 const child={wordCountMatrix:{company:{words:100,pages:3}},prices:[{languagePair:'英中',metric:'company_words',currency:'CNY',unitSize:1,taxPrices:{unitPriceExclTax:1,unitPriceInclTax:2}}],additionalFees:fees}
 const result=calculateTaxOrderPriceTree({children:[child],prices:[]})
 assert.deepEqual(result.excl.totals,{CNY:'106.00'});assert.deepEqual(result.incl.totals,{CNY:'209.00'})
})

test('笔译多级费用按币种计入项目，保留回显的人工工作量',()=>{
 const fees=serviceFeesForm({
  sorting:{amount:10,quantityMode:'manual',quantityOverride:'2',discount:50},
  layout:{amount:5,quantity_mode:'manual',quantity_override:2},
  courier:{amount:12,taxPrices:{unitPriceInclTax:'14'}},
  custom:[{name:'装订',unit:'本',amount:5,quantityOverride:'2',excl:8},
          {name:'加急',unit:'小时',currency:'USD',amount:20,discount:80}],
  groups:{'services:CNY':{discount:90},'total:CNY':{discount:50}}
 })
 assert.equal(fees.courier.quantity_override,1)
 assert.equal(fees.courier.unit,'次')
 const result=calculateTaxOrderPriceTree({prices:[],additionalFees:fees})
 assert.deepEqual(result.excl.totals,{CNY:'19.00',USD:'16.00'})
 assert.deepEqual(result.incl.totals,{})
})
