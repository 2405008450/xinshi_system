import test from 'node:test'
import assert from 'node:assert/strict'
import {computed,ref} from 'vue'
import {financeFormatter,financeClientId,financeSummaryModule,readClientAmountSettings,saveClientAmountSettings,statementPrecisionParams,formatFinanceMoney} from '../src/utils/financeAmountDisplay.js'
import {formatAmountDecimals,formatFinanceAmount,formatFinanceUnitPrice,formatFinanceSubtotal,financePrecisionParams,readFinanceAmountSettings,saveFinanceAmountSettings} from '../src/utils/financeAmountDisplay.js'

test('金额显示精确四舍五入，补零且不将未填金额变成0',()=>{
 assert.equal(formatAmountDecimals('9007199254740993.125',2),'9007199254740993.13')
 assert.equal(formatAmountDecimals('-1.235',2),'-1.24')
 assert.equal(formatAmountDecimals('-0.001',2),'0.00')
 assert.equal(formatAmountDecimals('1.999',0),'2')
 assert.equal(formatAmountDecimals('10',4),'10.0000')
 assert.equal(formatAmountDecimals('5.5',0),'6')
 assert.equal(formatAmountDecimals('-5.5',0),'-6')
 assert.equal(formatAmountDecimals('0.1234567',6),'0.123457')
 assert.equal(formatAmountDecimals('1.2345649999996e0',5),'1.23456')
 assert.equal(formatAmountDecimals('5e-7',6),'0.000001')
 assert.equal(formatAmountDecimals('.125',2),'0.13')
 assert.equal(formatAmountDecimals(null,2),'-')
 assert.equal(formatAmountDecimals('',2),'-')
 assert.equal(formatAmountDecimals('invalid',2),'-')
})

function useStorage(t,owner){
 const storage=new Map([['user_id',owner]])
 globalThis.localStorage={getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)}
 t.after(()=>{delete globalThis.localStorage})
 return storage
}

test('一个客户统一四类项目、同表不同客户和多客户汇总的位数互不覆盖',t=>{
 const storage=useStorage(t,'mixedRows')
 const a={id:1,client_id:42,sub_client_id:'sub'},b={id:42,clientId:'B'}
 const selected=ref(a)
 const view=financeFormatter(()=>selected.value)
 const amount=computed(()=>view.formatFinanceAmount('12.505'))
 assert.equal(amount.value,'12.51')
 saveClientAmountSettings(42,{unit_price:0,subtotal:6,total:1})
 assert.equal(amount.value,'12.5')
 for(const module of ['translation','interpretation','annotation','recruitment']){
  assert.equal(view.formatFinanceUnitPrice('7.5',module),'8')
  assert.equal(view.formatFinanceSubtotal('7.5',module),'7.500000')
  assert.equal(view.formatFinanceMoney({CNY:'12.567'},module),'CNY 12.6')
  assert.equal(formatFinanceMoney({USD:1},module,'-',[a,{clientId:'42'}],'subtotal'),'USD 1.000000')
  assert.equal(formatFinanceMoney({USD:1},module,'-',[b,a]),'USD 1.00')
  assert.deepEqual(statementPrecisionParams(module,{amountDigits:{total:0}},a),{
   unit_price_decimals:0,subtotal_decimals:6,total_decimals:1,amount_decimals:1,
  })
 }
 selected.value=b
 assert.equal(amount.value,'12.51')
 assert.equal(financeClientId({id:42,sub_client_id:42}),'')
 assert.equal(financeClientId([a,{id:42}]),'')
 assert.equal(financeClientId([{customerId:42},a]),'42')
 storage.set('user_id','otherAccount')
 assert.equal(formatFinanceUnitPrice('7.5','translation','-',42),'7.5000')
 storage.set('user_id','mixedRows')
 assert.equal(formatFinanceUnitPrice('7.5','translation','-',42),'8')
})

test('旧对账单的相同位数和冲突位数均忽略，客户按字段优先，其余跟随财务设置',t=>{
 const storage=useStorage(t,'previous')
 const old=(type,digits)=>storage.set('statement-display:previous:'+type+':client:A%2FB',JSON.stringify({clientNameMode:'short',amountDigits:digits}))
 old('translation',{unit_price:0,subtotal:5,total:4})
 old('annotation',{unit_price:2,subtotal:5,total:7})
 const client='A/B'
 const view=financeFormatter(client)
 assert.deepEqual(readClientAmountSettings(client),{digits:{}})
 assert.equal(view.formatFinanceUnitPrice('2.5','translation'),'2.5000')
 assert.equal(view.formatFinanceUnitPrice('2.5','annotation'),'2.5000')
 assert.equal(view.formatFinanceUnitPrice('2.5','recruitment'),'2.5000')
 assert.equal(view.formatFinanceAmount(2,'interpretation'),'2.00')
 assert.equal(view.formatFinanceSubtotal('357.75'),'357.75')
 const legacy={amountDigits:{unit_price:1,subtotal:3,total:0}}
 assert.deepEqual(statementPrecisionParams('translation',legacy),financePrecisionParams('translation'))
 assert.deepEqual(statementPrecisionParams('translation',legacy,client),financePrecisionParams('translation'))
 saveClientAmountSettings(client,{total:0})
 assert.equal(view.formatFinanceUnitPrice('2.5','translation'),'2.5000')
 saveClientAmountSettings(client,{unit_price:3,subtotal:null})
 assert.equal(view.formatFinanceUnitPrice('2.5','translation'),'2.500')
 assert.equal(view.formatFinanceUnitPrice('2.5','annotation'),'2.500')
 assert.equal(view.formatFinanceSubtotal(4),'4.00')
 assert.equal(view.formatFinanceAmount(4),'4')
 const inherited=computed(()=>view.formatFinanceSubtotal(4))
 assert.equal(inherited.value,'4.00')
 saveFinanceAmountSettings({translation:{subtotal:1,total:5}})
 assert.equal(inherited.value,'4.0')
 assert.equal(view.formatFinanceAmount(4),'4')
 assert.deepEqual(statementPrecisionParams('translation',legacy,client),{
   unit_price_decimals:3,subtotal_decimals:1,total_decimals:0,amount_decimals:0,
 })
 saveClientAmountSettings(client,{unit_price:null,subtotal:null,total:null})
 assert.equal(view.formatFinanceAmount(4),'4.00000')
 assert.equal(view.formatFinanceAmount(4,'annotation'),'4.00')
 assert.equal(JSON.parse(storage.get('statement-display:previous:translation:client:A%2FB')).clientNameMode,'short')
})

test('汇总只取所含项目各项的最高位数，同一母客户的明确设置始终优先',t=>{
 useStorage(t,'summary')
 saveFinanceAmountSettings({
   translation:{unit_price:4,subtotal:2,total:0},
   interpretation:{unit_price:2,subtotal:2,total:3},
   annotation:{unit_price:5,subtotal:1,total:4},
   recruitment:{unit_price:1,subtotal:6,total:1},
 })
 const a={client_id:'A',project_type:'translation'}
 const b={clientId:'A',projectType:'interpretation',sub_client_id:'child'}
 const group=[a,b,{clientId:'A',module:'translation'}]
 const mixed=financeSummaryModule(group)
 assert.equal(financeSummaryModule([a,a]),'translation')
 assert.equal(financeSummaryModule([], 'annotation'),'annotation')
 assert.deepEqual(mixed,['translation','interpretation'])
 assert.deepEqual(financePrecisionParams(mixed),{
   unit_price_decimals:4,subtotal_decimals:2,total_decimals:3,amount_decimals:3,
 })
 assert.equal(formatFinanceAmount('357.75',financeSummaryModule(a)),'358')
 const summary=computed(()=>formatFinanceMoney({CNY:'357.75'},mixed,'-',group))
 assert.equal(summary.value,'CNY 357.750')
 saveClientAmountSettings('A',{total:0})
 assert.equal(summary.value,'CNY 358')
 assert.equal(formatFinanceMoney({CNY:'357.75'},mixed,'-',[a,{...b,clientId:'B'}]),'CNY 357.750')
 assert.equal(formatFinanceUnitPrice('0.225',mixed,'-',group),'0.2250')
 saveClientAmountSettings('A',{total:null})
 assert.equal(summary.value,'CNY 357.750')
 for(const type of ['multi','all',financeSummaryModule([]),financeSummaryModule({module:'all'})]){
  assert.deepEqual(financePrecisionParams(type),{
    unit_price_decimals:5,subtotal_decimals:6,total_decimals:4,amount_decimals:4,
  })
 }
})

test('不接受无客户、非法位数或失败的保存',t=>{
 useStorage(t,'invalid')
 assert.throws(()=>saveClientAmountSettings(null,{total:0}))
 for(const total of ['0',-1,7,1.5])assert.throws(()=>saveClientAmountSettings('A',{total}),RangeError)
 saveClientAmountSettings('A',{total:0})
 globalThis.localStorage.setItem=()=>{throw new Error('storage unavailable')}
 assert.throws(()=>saveClientAmountSettings('A',{total:5}))
 assert.equal(financePrecisionParams('translation','A').total_decimals,0)
})

test('招聘默认两位，偏好实时生效且按账号隔离，四类默认两位并四舍五入',()=>{
 const storage=new Map([['user_id','alice']])
 globalThis.localStorage={getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)}
 assert.deepEqual(readFinanceAmountSettings().recruitment,{unit_price:4,subtotal:2,total:2})
 for(const module of ['translation','interpretation','annotation','recruitment']){assert.equal(formatFinanceAmount('8.125',module),'8.13');assert.equal(formatFinanceUnitPrice('8.12345',module),'8.1235');assert.equal(financePrecisionParams(module).unit_price_decimals,4)}
 assert.equal(formatFinanceAmount('8.1','recruitment',6),'8.10')
 assert.equal(formatFinanceAmount('8.1','translation',3),'8.10')
 assert.equal(formatFinanceAmount('8.125','annotation'),'8.13')
 const live=computed(()=>formatFinanceAmount('8.1','recruitment'))
 assert.equal(live.value,'8.10')
 saveFinanceAmountSettings({recruitment:{total:4}})
 assert.equal(live.value,'8.1000')
 storage.set('user_id','bob')
 assert.equal(formatFinanceAmount('8.1','recruitment'),'8.10')
 storage.set('user_id','alice')
 assert.equal(formatFinanceAmount('8.1','recruitment'),'8.1000')
 saveFinanceAmountSettings({recruitment:{total:20}})
 assert.equal(formatFinanceAmount('8.1','recruitment'),'8.10')
 delete globalThis.localStorage
})

test('单价、小计、总价独立同步，旧版共用位数不再影响显示和导出',()=>{
 const storage=new Map([['user_id','split-precision'],['finance-amount-decimals:split-precision',JSON.stringify({translation:4})]])
 globalThis.localStorage={getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)}
 assert.equal(formatFinanceUnitPrice('1.23456'),'1.2346')
 assert.equal(formatFinanceSubtotal('1.23456'),'1.23')
 assert.equal(formatFinanceAmount('1.23456'),'1.23')
 assert.deepEqual(financePrecisionParams('translation'),{unit_price_decimals:4,subtotal_decimals:2,total_decimals:2,amount_decimals:2})
 const unit=computed(()=>formatFinanceUnitPrice('1.23555')),subtotal=computed(()=>formatFinanceSubtotal('1.23555')),total=computed(()=>formatFinanceAmount('1.23555'))
 saveFinanceAmountSettings({...readFinanceAmountSettings(),translation:{unit_price:5,subtotal:1,total:0}})
 assert.equal(unit.value,'1.23555');assert.equal(subtotal.value,'1.2');assert.equal(total.value,'1')
 assert.deepEqual(financePrecisionParams('translation'),{unit_price_decimals:5,subtotal_decimals:1,total_decimals:0,amount_decimals:0})
 assert.deepEqual(readFinanceAmountSettings().recruitment,{unit_price:4,subtotal:2,total:2})
 assert.equal(formatFinanceUnitPrice('-1.2345','recruitment'),'-1.2345')
 assert.equal(formatFinanceSubtotal('-1.235','recruitment'),'-1.24')
 delete globalThis.localStorage
})
