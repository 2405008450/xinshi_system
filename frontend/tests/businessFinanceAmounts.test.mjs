import test from 'node:test'
import assert from 'node:assert/strict'
import {businessAmounts,flattenFinance} from '../src/utils/businessFinanceAmounts.js'
test('双税价独立、总价优先、零与缺失分别保留',()=>{
 const model={rates:[{currency:'CNY',quantity:3,taxPrices:{unitPriceExclTax:10.005,unitPriceInclTax:12,totalInclTax:0}}]}
 assert.deepEqual(businessAmounts(model,'excl_tax'),{CNY:'30.02'})
 assert.deepEqual(businessAmounts(model,'incl_tax'),{CNY:'0.00'})
 assert.deepEqual(businessAmounts(model,'legacy'),{})
 model.rates.push({currency:'CNY',quantity:1,taxPrices:{unitPriceInclTax:5}})
 assert.deepEqual(businessAmounts(model,'excl_tax'),{})
 assert.deepEqual(businessAmounts(model,'incl_tax'),{CNY:'5.00'})
})
test('母单按子单汇总及手动调整，保留独立子单',()=>{
 const child={id:'c',payload:{rates:[{currency:'CNY'}]},totals_incl_tax:{CNY:'66.00'}}
 const model={rates:[{currency:'CNY',quantity:1,amount:999}],settlement_adjustments:[{currency:'CNY',incl_amount:0}]}
 assert.deepEqual(businessAmounts(model,'incl_tax',[child],false),{CNY:'66.00'})
 assert.deepEqual(businessAmounts(model,'incl_tax',[child]),{CNY:'0.00'})
 assert.deepEqual(flattenFinance([{id:'p',children:[child]}]).map(r=>r.id),['p','c'])
})

import {statementTaxLabel} from '../src/utils/statementFormatting.js'
test('标注招聘账单税口径以实际行金额口径为准',()=>{for(const module of ['annotation','recruitment']){assert.equal(statementTaxLabel({module,tax_included:false,rows:[{unit_label:'含税'}]}),'含税');assert.equal(statementTaxLabel({module,rows:[{unit_label:'税口径未确认'}]}),'税口径未确认')}})
