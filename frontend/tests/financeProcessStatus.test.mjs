import test from 'node:test'
import assert from 'node:assert/strict'
import {financeProcessCompletion as completion} from '../src/utils/financeProcessStatus.js'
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
