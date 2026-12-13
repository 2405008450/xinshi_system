import test from 'node:test'
import assert from 'node:assert/strict'
import {customerAverage} from '../src/utils/revenueCustomerAverage.js'

test('按客户汇总后分组，分开统计税价币种，保留零金额和部分金额',()=>{
  const orders=[
    {client_id:'a',amounts_incl_tax:{CNY:'0.10',USD:'3'},amounts_excl_tax:{CNY:'9'}},
    {client_id:'a',amounts_incl_tax:{CNY:'0.20'},amount_complete_incl_tax:false},
    {client_id:'b',amounts_incl_tax:{CNY:'0'}},
    {client_id:'c',amounts_incl_tax:{CNY:'0.60'}},
    {client_id:null,amounts_incl_tax:{CNY:'250'}},
    {client_id:'d',amounts_incl_tax:{}},
  ]
  const result=customerAverage(orders,'incl_tax','CNY')
  assert.equal(result.size,3)
  assert.equal(result.average,0.3)
  assert.deepEqual(result.counts.equal.orders,orders.slice(0,2))
  assert.equal(result.counts.equal.count,1)
  assert.equal(result.counts.below.count,1)
  assert.equal(result.counts.above.count,1)
  assert.equal(customerAverage(orders,'excl_tax','CNY').average,9)
  assert.equal(customerAverage(orders,'incl_tax','USD').average,3)
  assert.equal(customerAverage(orders,'incl_tax','EUR').average,null)
})
