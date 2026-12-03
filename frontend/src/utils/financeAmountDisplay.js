import {ref} from 'vue'
export const financeAmountModules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'}
export const financeAmountDefaults={translation:2,interpretation:2,annotation:2,recruitment:2}
const revision=ref(0)
const storageKey=()=>`finance-amount-decimals:${typeof localStorage==='undefined'?'anonymous':localStorage.getItem('user_id')||localStorage.getItem('user_name')||'anonymous'}`
export function readFinanceAmountSettings(){
 let saved={}
 try{saved=JSON.parse(localStorage.getItem(storageKey())||'{}')||{}}catch{}
 return Object.fromEntries(Object.entries(financeAmountDefaults).map(([module,fallback])=>[module,Number.isInteger(saved[module])&&saved[module]>=0&&saved[module]<=6?saved[module]:fallback]))
}
let cachedOwner='',cachedSettings
function currentSettings(){const owner=storageKey();if(owner!==cachedOwner){cachedOwner=owner;cachedSettings=readFinanceAmountSettings()}return cachedSettings}
export function saveFinanceAmountSettings(settings){
 const values=Object.fromEntries(Object.entries(financeAmountDefaults).map(([module,fallback])=>[module,Number.isInteger(settings[module])&&settings[module]>=0&&settings[module]<=6?settings[module]:fallback]))
 localStorage.setItem(storageKey(),JSON.stringify(values));cachedOwner='';revision.value++
}
export function financeAmountDigits(module,fallback=2){revision.value;return currentSettings()[module]??fallback}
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
export function formatFinanceAmount(value,module='translation',fallbackDigits=null,empty='-'){
 const digits=financeAmountDigits(module,fallbackDigits)
 if(digits!==null)return formatAmountDecimals(value,digits,empty)
 if(value==null||value===''||typeof value==='boolean')return empty
 const text=String(value).trim()
 return /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(text)?text:empty
}
export function formatFinanceMoney(values,module='translation',empty='待填写'){return Object.entries(values||{}).map(([code,amount])=>`${code} ${formatFinanceAmount(amount,module)}`).join(' / ')||empty}
if(typeof window!=='undefined'){
 const reset=()=>{cachedOwner='';revision.value++}
 window.addEventListener('storage',reset)
 window.addEventListener('auth-session-clearing',reset)
}
