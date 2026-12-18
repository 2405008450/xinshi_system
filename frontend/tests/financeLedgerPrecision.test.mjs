import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {computed,ref} from 'vue'
import {financeClientId,financeSummaryModule,formatFinanceMoney,saveClientAmountSettings,saveFinanceAmountSettings} from '../src/utils/financeAmountDisplay.js'
import {auditMoneyRows,auditOutstanding} from '../src/utils/financeAuditRows.js'
import {formatFinanceGap,formatFinanceGapMoney} from '../src/utils/financeGap.js'

function useSettings(t){
  const values=new Map([['user_id',t.name]])
  globalThis.localStorage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)}
  t.after(()=>{delete globalThis.localStorage})
  saveFinanceAmountSettings({translation:{subtotal:6},annotation:{subtotal:0},recruitment:{subtotal:3}})
  saveClientAmountSettings('A',{total:0,subtotal:1})
}

test('查账与追账小计先合并金额，再应用唯一母客户设置或所涉类型最高位数',t=>{
  useSettings(t)
  const rows=[
    {module:'annotation',customerId:'A',amounts:{CNY:'357.75'},received:{CNY:'357.74'},difference:{CNY:'-0.01'}},
    {module:'recruitment',customerId:'A',amounts:{CNY:'0.25'},received:{CNY:'0.25'},difference:{CNY:'0.00'}},
  ]
  const summaries=auditMoneyRows(rows)
  const shown=({amounts,kind,gap})=>(gap?formatFinanceGapMoney:formatFinanceMoney)(
    amounts,financeSummaryModule(rows),'-',financeClientId(rows),kind)
  assert.deepEqual(summaries.map(shown),['CNY 358.0','CNY 358.0','CNY 0.0（实际差额 -0.01）'])
  rows[1].customerId='B'
  assert.deepEqual(summaries.map(shown),['CNY 358.000','CNY 357.990','CNY -0.010'])
})

test('待收按币种抵扣，不显示浮点尾数、不把正数尾差显示为已收齐',t=>{
  useSettings(t)
  const pending=auditOutstanding({amounts:{CNY:'358',USD:'0.30',EUR:2,JPY:null},received:{CNY:'357.75',USD:'0.10',EUR:3}})
  assert.deepEqual(pending,{CNY:'0.25',USD:'0.20',EUR:'0.00'})
  assert.equal(formatFinanceGapMoney(pending,'translation','待补','A','total','实际待收'),
    'CNY 0（实际待收 0.25） / USD 0（实际待收 0.20） / EUR 0')
})

test('登记全款仅对同币种差额提示原值，修改显示位数不改付款记录',t=>{
  useSettings(t)
  const source=readFileSync(new URL('../src/components/common/FullPaymentMatchFields.vue',import.meta.url),'utf8')
  const script=source.slice(source.indexOf('const paymentGap='),source.indexOf('watch([status,reference]'))
  const reference=ref({amount:'357.75',currency:'CNY'}), status=ref('mismatch')
  const value=ref({fullPaymentAmount:'358.00',fullPaymentCurrency:'CNY'})
  const gap=runInNewContext(script+'\npaymentGap',{reference,value,status,computed,props:{clientId:'A',module:'translation'},formatFinanceGap})
  assert.equal(gap.value,'0（实际差额 0.25）')
  saveClientAmountSettings('A',{total:2})
  assert.equal(gap.value,'0.25')
  assert.equal(value.value.fullPaymentAmount,'358.00')
  reference.value.currency='USD'
  assert.equal(gap.value,'')
  reference.value.currency='CNY'
  status.value='matched'
  assert.equal(gap.value,'')
})
