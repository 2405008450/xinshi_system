import test from 'node:test'
import assert from 'node:assert/strict'
import {statisticsMoneyText,statisticsTaxBases,statisticsAmounts,statisticsOrderAmounts,statisticsAmountCount} from '../src/utils/statisticsMoney.js'
import {saveClientAmountSettings} from '../src/utils/financeAmountDisplay.js'

test('客户统计按所属客户显示，未配置财务设置时混合或未关联的金额默认两位',t=>{
  const original=globalThis.localStorage
  const store=new Map()
  globalThis.localStorage={getItem:key=>store.get(key)??null,setItem:(key,value)=>store.set(key,value)}
  t.after(()=>{if(original)globalThis.localStorage=original;else delete globalThis.localStorage})
  const a={client_id:'stats-client-a'},b={client_id:'stats-client-b'}
  saveClientAmountSettings(a,{total:0,unit_price:5})
  saveClientAmountSettings(b,{total:4})
  assert.equal(statisticsMoneyText('12345.67891',a,'interpretation','unit_price'),'12,345.67891')
  assert.equal(statisticsMoneyText('12345.56',[a,a],'annotation'),'12,346')
  assert.equal(statisticsMoneyText('12345.56',b,'recruitment','total',false),'12345.5600')
  assert.equal(statisticsMoneyText('12345.56',[a,b]),'12,345.56')
  assert.equal(statisticsMoneyText('12345.56',{id:a.client_id}),'12,345.56')
  assert.equal(statisticsMoneyText(null,a),'—')
})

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
