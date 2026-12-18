import assert from 'node:assert/strict'
import test from 'node:test'
import {financeSummaryModule,formatFinanceMoney,saveClientAmountSettings,saveFinanceAmountSettings} from '../src/utils/financeAmountDisplay.js'
import {combinedInvoiceTotal,invoiceRows} from '../src/utils/multiInvoice.js'
import {statisticsAmountScope,statisticsMoneyText} from '../src/utils/statisticsMoney.js'
import {statisticsCnySummary} from '../src/utils/statisticsCurrencyConversion.js'

function precision(t){
  const original=globalThis.localStorage
  const store=new Map()
  globalThis.localStorage={getItem:key=>store.get(key)??null,setItem:(key,value)=>store.set(key,value)}
  t.after(()=>{if(original)globalThis.localStorage=original;else delete globalThis.localStorage})
  saveFinanceAmountSettings({
    translation:{total:0,subtotal:1,unit_price:3},interpretation:{total:3},annotation:{total:1},recruitment:{total:5},
  })
}

test('多类发票列表、发送预览和开票通知的合计按参与类型选位数，母客户覆盖不同子客户',t=>{
  precision(t)
  const projects=['translation','annotation'].map((module,index)=>({
    id:module,module,client_id:'invoice-parent',totals:{CNY:'357.75'},ledger_amounts:{CNY:'357.75'},
    audit_projects:[{id:module,client_id:'invoice-parent',sub_client_id:'child-'+index}],
  }))
  const rows=invoiceRows(projects,'multi')
  const total=items=>formatFinanceMoney(combinedInvoiceTotal(items),financeSummaryModule(items),'-',items)
  const preview=()=>formatFinanceMoney({CNY:'715.50'},financeSummaryModule(projects),'-',projects)
  assert.equal(total(rows.filter(row=>row.module==='translation')),'CNY 358')
  assert.equal(total(rows),'CNY 715.5')
  assert.equal(preview(),total(rows))
  saveClientAmountSettings('invoice-parent',{total:4})
  assert.equal(total(rows),'CNY 715.5000')
  assert.equal(preview(),total(rows))
})

test('营收排名、饼图明细、统计表和单价只采用本次实际金额的类型与客户',t=>{
  precision(t)
  const rank={client_id:'rank-a',amount_modules:['translation'],orders:[{module:'recruitment'}]}
  const other={client_id:'rank-b',amount_modules:['annotation']}
  assert.equal(statisticsMoneyText('357.75',rank),'358')
  assert.equal(statisticsMoneyText('357.75',statisticsAmountScope([rank])),'358')
  assert.equal(statisticsMoneyText('357.75',statisticsAmountScope([rank,other])),'357.8')
  assert.equal(statisticsMoneyText('1.12345',null,'translation','unit_price'),'1.123')
  assert.equal(statisticsMoneyText('357.75',null,'translation'),'358')
  assert.equal(statisticsMoneyText('357.75',null,'all'),'357.75000')
  saveClientAmountSettings('rank-a',{total:4})
  assert.equal(statisticsMoneyText('357.75',rank),'357.7500')
  assert.equal(statisticsMoneyText('357.75',statisticsAmountScope([rank,other])),'357.8')
  assert.equal(statisticsMoneyText('357.75',statisticsAmountScope([
    {client_id:'rank-a',module:'translation'}, {client_id:'rank-a',module:'recruitment'},
  ])),'357.7500')
})

test('人民币小计、总价、差额分别沿用设置，差额显示实际值且只舍入一次',t=>{
  precision(t)
  const summary=row=>statisticsCnySummary({amounts:{CNY:'0.25'},...row},{USD:{rate:'7.4999999'}},'translation','summary-a')
  assert.equal(summary({}).amount,'0')
  assert.equal(summary({kind:'subtotal'}).amount,'0.3')
  assert.equal(summary({gap:true}).amount,'0（实际差额 0.25）')
  assert.equal(summary({gap:true,amounts:{USD:'1'}}).amount,'7（实际差额 7.4999999）')
  saveClientAmountSettings('summary-a',{subtotal:3,total:2})
  assert.equal(summary({gap:true}).amount,'0.25')
  assert.equal(summary({gap:true,kind:'subtotal'}).amount,'0.250')
  assert.deepEqual(summary({gap:true,amounts:{EUR:'1'}}).missing,['EUR'])
})
