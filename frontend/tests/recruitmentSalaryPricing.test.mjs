import test from 'node:test'
import assert from 'node:assert/strict'
import {initializeSalaryGroups,salaryUnit,salaryDescription,salaryQuote} from '../src/utils/recruitmentSalaryPricing.js'
import {businessAmounts} from '../src/utils/businessFinanceAmounts.js'

test('旧项目设置带入每组，新组独立月薪年薪金额倍数',()=>{
 const model={salary_pricing:true,salary_period:'monthly',salary_basis:2000,salary_multiplier:0.5,rates:[{currency:'CNY',quantity:2}],settlement:{tax_basis:'incl_tax'}}
 initializeSalaryGroups(model)
 model.rates.push({salary_group:true,salary_period:'annual',salary_basis:100000,salary_multiplier:0.1,currency:'USD',quantity:1})
 assert.equal(salaryUnit(model.rates[0],model),1000)
 assert.equal(salaryDescription(model.rates[1],model),'年薪 100000 × 0.1倍')
 assert.deepEqual(businessAmounts(model,'incl_tax'),{CNY:'2000.00',USD:'10000.00'})
 assert.deepEqual(businessAmounts(model,'excl_tax'),{})
 model.rates[0].salary_multiplier=0.25
 assert.deepEqual(businessAmounts(model,'incl_tax'),{CNY:'1000.00',USD:'10000.00'})
})
test('未填组合不回退为项目倍数，零、固定收费及不同税价独立',()=>{
 const model={salary_pricing:true,salary_basis:99999,salary_multiplier:99,settlement:{tax_basis:'excl_tax'},rates:[{salary_group:true,salary_period:'monthly',salary_basis:null,salary_multiplier:0,currency:'CNY',quantity:1,taxPrices:{unitPriceExclTax:999}}]}
 assert.deepEqual(businessAmounts(model,'excl_tax'),{})
 model.rates[0].salary_basis=2000
 assert.deepEqual(businessAmounts(model,'excl_tax'),{CNY:'0.00'})
 model.salary_pricing=false
 assert.deepEqual(businessAmounts(model,'excl_tax'),{CNY:'999.00'})
})


test('尚无计费候选人时仍展示已保存的月薪年薪倍数，零倍数有效',()=>{
 assert.equal(salaryQuote({salary_pricing:true,salary_period:'annual',salary_multiplier:0.5,rates:[]}),'年薪 待填 × 0.5倍')
 assert.equal(salaryQuote({salary_pricing:true,salary_period:'monthly',salary_multiplier:0,rates:[]}),'月薪 待填 × 0倍')
 assert.equal(salaryQuote({salary_pricing:true,rates:[]}),'未填写')
})
