import test from 'node:test'
import assert from 'node:assert/strict'
import {breakdown,salaryForm} from '../src/utils/dispatchSalary.js'
import {businessAmounts} from '../src/utils/businessFinanceAmounts.js'

test('客户计价按人选汇总，加班调整价替代小计，未填薪资不得当作零',()=>{
  const weeks=salaryForm({mode:'weekly',rate:'2000',quantity:'4',overtime:{mode:'rates',lines:[
    {rate:'100',quantity:'1.5'},{rate:'100',quantity:'2',adjusted:'150'}
  ]}})
  const days={mode:'daily',rate:300,quantity:20,overtime:{mode:'total',total:200}}
  assert.deepEqual(breakdown(weeks),{base:8000,overtime:300,total:8300})
  const model={dispatchPricing:true,settlement:{tax_basis:'incl_tax'},rates:[weeks,days].map(dispatch_salary=>({currency:'CNY',quantity:1,dispatch_salary}))}
  assert.deepEqual(businessAmounts(model,'incl_tax'),{CNY:'14500.00'})
  assert.deepEqual(businessAmounts(model,'excl_tax'),{})
  days.quantity=undefined
  assert.deepEqual(businessAmounts(model,'incl_tax'),{})
})
test('人选固定月薪加基准倍数加班费，精确到分',()=>{
  assert.equal(breakdown({mode:'monthly',rate:5000,overtime:{mode:'multiplier',base:10.01,multiplier:1.5,quantity:1}}).total,5015.02)
})
