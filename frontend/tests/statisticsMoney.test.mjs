import test from 'node:test'
import assert from 'node:assert/strict'
import {statisticsTaxBases,statisticsAmounts,statisticsOrderAmounts,statisticsAmountCount} from '../src/utils/statisticsMoney.js'

test('默认含税与不含税分开展示，零金额保留，不用另一税价填补缺失',()=>{
  assert.deepEqual(statisticsTaxBases(),['incl_tax','excl_tax'])
  assert.deepEqual(statisticsTaxBases('both'),['incl_tax','excl_tax'])
  const row={amounts:[{currency:'CNY',total_amount:'999'}],amounts_incl_tax:[{currency:'CNY',total_amount:'0'}],amounts_excl_tax:[]}
  assert.equal(statisticsAmounts(row,'incl_tax')[0].total_amount,'0')
  assert.deepEqual(statisticsAmounts(row,'excl_tax'),[])
  assert.deepEqual(statisticsOrderAmounts({amounts_incl_tax:{CNY:'0'},amounts_excl_tax:{}},'excl_tax'),{})
  assert.equal(statisticsAmountCount({missing_amount_orders_excl_tax:3,missing_amount_orders_incl_tax:0},'missing_amount_orders','incl_tax'),0)
  assert.deepEqual(statisticsTaxBases('incl_tax'),['incl_tax'])
})
