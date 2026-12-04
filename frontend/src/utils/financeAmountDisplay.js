import {ref} from 'vue'
export const financeAmountModules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'}
export const financeAmountKinds={unit_price:'单价',subtotal:'小计',total:'总价等金额'}
export const financeAmountDefaults=Object.fromEntries(Object.keys(financeAmountModules).map(module=>[module,{unit_price:4,subtotal:2,total:2}]))
const valid=value=>Number.isInteger(value)&&value>=0&&value<=6
const normalize=(saved={})=>Object.fromEntries(Object.entries(financeAmountDefaults).map(([module,defaults])=>{
 const value=saved?.[module]
 return [module,Object.fromEntries(Object.entries(defaults).map(([kind,fallback])=>[kind,valid(value?.[kind])?value[kind]:valid(value)&&kind!=='unit_price'?value:fallback]))]
}))
const revision=ref(0)
const storageKey=()=>`finance-amount-decimals:${typeof localStorage==='undefined'?'anonymous':localStorage.getItem('user_id')||localStorage.getItem('user_name')||'anonymous'}`
export function readFinanceAmountSettings(){
 let saved={}
 try{saved=JSON.parse(localStorage.getItem(storageKey())||'{}')||{}}catch{}
 return normalize(saved)
}
let cachedOwner='',cachedSettings
function currentSettings(){const owner=storageKey();if(owner!==cachedOwner){cachedOwner=owner;cachedSettings=readFinanceAmountSettings()}return cachedSettings}
export function saveFinanceAmountSettings(settings){
 const values=normalize(settings)
 localStorage.setItem(storageKey(),JSON.stringify(values));cachedOwner='';revision.value++
}
export function financeAmountDigits(module,kind='total'){revision.value;return currentSettings()[module]?.[kind]??(kind==='unit_price'?4:2)}
export function financePrecisionParams(module){return {unit_price_decimals:financeAmountDigits(module,'unit_price'),subtotal_decimals:financeAmountDigits(module,'subtotal'),total_decimals:financeAmountDigits(module,'total'),amount_decimals:financeAmountDigits(module,'total')}}
export function statementPrecisionParams(module,options){const result=financePrecisionParams(module);for(const kind of Object.keys(financeAmountKinds)){const value=options?.amountDigits?.[kind];if(valid(value))result[kind+'_decimals']=value}result.amount_decimals=result.total_decimals;return result}
export function formatAmountDecimals(value,digits=2,empty='-'){
 if(value==null||value===''||typeof value==='boolean')return empty
 let text=String(value).trim(),match=/^([+-]?)(\d+)(?:\.(\d*))?$/.exec(text)
 if(!match){
  const scientific=/^([+-]?)(\d*)(?:\.(\d*))?(?:e([+-]?\d+))?$/i.exec(text)
  if(scientific&&(scientific[2]||scientific[3])){
   const exponent=Number(scientific[4]||0),whole=scientific[2]||'',fraction=scientific[3]||'',point=whole.length+exponent
   if(Number.isSafeInteger(exponent)&&Math.abs(exponent)<=1000){
    const digits=whole+fraction
    text=scientific[1]+(point<=0?'0.'+'0'.repeat(-point)+digits:point>=digits.length?digits+'0'.repeat(point-digits.length):digits.slice(0,point)+'.'+digits.slice(point))
    match=/^([+-]?)(\d+)(?:\.(\d*))?$/.exec(text)
   }
  }
 }
 if(!match)return empty
 const places=Math.max(0,Math.min(6,Math.trunc(digits))),scale=10n**BigInt(places),fraction=(match[3]||'').padEnd(places+1,'0')
 let amount=BigInt(match[2])*scale+BigInt(fraction.slice(0,places)||'0')
 if(Number(fraction[places])>=5)amount++
 return `${match[1]==='-'&&amount?'-':''}${amount/scale}${places?'.'+String(amount%scale).padStart(places,'0'):''}`
}
export function formatFinanceAmount(value,module='translation',fallbackDigits=null,empty='-',kind='total'){
 const digits=financeAmountDigits(module,kind)
 if(digits!==null)return formatAmountDecimals(value,digits,empty)
 if(value==null||value===''||typeof value==='boolean')return empty
 const text=String(value).trim()
 return /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(text)?text:empty
}
export function formatFinanceMoney(values,module='translation',empty='待填写'){return Object.entries(values||{}).map(([code,amount])=>`${code} ${formatFinanceAmount(amount,module)}`).join(' / ')||empty}
export const formatFinanceUnitPrice=(value,module='translation',empty='-')=>formatFinanceAmount(value,module,4,empty,'unit_price')
export const formatFinanceSubtotal=(value,module='translation',empty='-')=>formatFinanceAmount(value,module,2,empty,'subtotal')
export const formatFinanceTaxPrice=(value,module='translation',key='')=>key.startsWith('unit')?formatFinanceUnitPrice(value,module):formatFinanceAmount(value,module)
if(typeof window!=='undefined'){
 const reset=()=>{cachedOwner='';revision.value++}
 window.addEventListener('storage',reset)
 window.addEventListener('auth-session-clearing',reset)
}
