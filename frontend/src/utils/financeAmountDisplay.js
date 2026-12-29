import {ref,toValue} from 'vue'
export const financeAmountModules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'}
export const financeAmountKinds={unit_price:'单价',subtotal:'小计',total:'总价等金额'}
export const financeAmountDefaults=Object.fromEntries(Object.keys(financeAmountModules).map(module=>[module,{unit_price:4,subtotal:2,total:2}]))
const valid=value=>Number.isInteger(value)&&value>=0&&value<=6
const normalize=(saved={})=>Object.fromEntries(Object.entries(financeAmountDefaults).map(([module,defaults])=>{
 // 只读取财务设置里当前三项的值，旧版每类项目共用的整数不再参与计算。
 const value=saved?.[module]
 return [module,Object.fromEntries(Object.entries(defaults).map(([kind,fallback])=>[kind,valid(value?.[kind])?value[kind]:fallback]))]
}))
const revision=ref(0)
function account(){
 try{return localStorage.getItem('user_id')||localStorage.getItem('user_name')||'anonymous'}catch{return 'anonymous'}
}
const storageKey=()=>`finance-amount-decimals:${account()}`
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

// 金额按母客户归属。项目、结算单元和子客户自己的 id 都不能当作客户编号。
export function financeClientId(source){
 const value=toValue(source)
 if(Array.isArray(value)){
  const first=financeClientId(value[0])
  return first && value.every(row=>financeClientId(row)===first)?first:''
 }
 const id=value && typeof value==='object'
  ? value.client_id??value.clientId??value.customerId??value.customer_id??value.client?.id
  : value
 return typeof id==='string'||typeof id==='number'?String(id).trim():''
}
const clientCache=new Map()
const clientKey=(owner,id)=>`finance-amount-decimals:${owner}:client:${encodeURIComponent(id)}`
function storedObject(key){
 try{return JSON.parse(localStorage.getItem(key))||{}}catch{return {}}
}
const kinds=Object.keys(financeAmountKinds)
const modules=Object.keys(financeAmountModules)
// 只取汇总实际包含的项目类型。无法区分项目类型时，按四类中该项的最高精度显示。
export function financeSummaryModule(rows,fallback='multi'){
 const found=new Set()
 function collect(source){
  const row=toValue(source)
  if(Array.isArray(row)){row.forEach(collect);return}
  const type=typeof row==='string'?row:row?.module||row?.project_type||row?.projectType
  if(Array.isArray(type)){type.forEach(collect);return}
  if(modules.includes(type))found.add(type)
  else if(type==='multi'||type==='all')modules.forEach(module=>found.add(module))
 }
 collect(rows)
 if(!found.size)collect(fallback)
 if(found.size===1)return found.values().next().value
 return found.size?[...found]:[...modules]
}
export function readClientAmountSettings(client){
 revision.value
 const id=financeClientId(client)
 if(!id)return {digits:{}}
 const owner=account(),key=clientKey(owner,id)
 if(clientCache.has(key))return clientCache.get(key)
 const saved=storedObject(key)
 const digits=Object.fromEntries(kinds.filter(kind=>valid(saved[kind])).map(kind=>[kind,saved[kind]]))
 const result={digits}
 clientCache.set(key,result)
 return result
}
// null 恢复跟随财务设置，未传入的字段保持不变。
export function saveClientAmountSettings(client,changes){
 const id=financeClientId(client)
 if(!id)throw new Error('请先保存客户')
 const key=clientKey(account(),id),saved=storedObject(key)
 const next={}
 for(const kind of kinds){
  const value=Object.hasOwn(changes,kind)?changes[kind]:saved[kind]
  if(valid(value)||value===null)next[kind]=value
  else if(Object.hasOwn(changes,kind))throw new RangeError('小数位数应为 0 至 6 的整数')
 }
 localStorage.setItem(key,JSON.stringify(next))
 clientCache.delete(key)
 revision.value++
}
export function financeAmountDigits(module,kind='total',client=null){
 revision.value
 if(!kinds.includes(kind))kind='total'
 const id=financeClientId(client)
 if(id){
  const value=readClientAmountSettings(id).digits[kind]
  if(valid(value))return value
 }
 const settings=currentSettings()
 if(modules.includes(module))return settings[module][kind]
 const types=financeSummaryModule(module)
 return Array.isArray(types)?Math.max(...types.map(type=>settings[type][kind])):settings[types][kind]
}
export function financePrecisionParams(module,client=null){
 const total=financeAmountDigits(module,'total',client)
 return {unit_price_decimals:financeAmountDigits(module,'unit_price',client),subtotal_decimals:financeAmountDigits(module,'subtotal',client),total_decimals:total,amount_decimals:total}
}
// 保留原调用参数，单据显示选项只控制名称与栏目。
export function statementPrecisionParams(module,_options,client=null){
 return financePrecisionParams(module,client)
}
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
export function formatFinanceAmount(value,module='translation',_fallbackDigits=null,empty='-',kind='total',client=null){
 return formatAmountDecimals(value,financeAmountDigits(module,kind,client),empty)
}
export function formatFinanceMoney(values,module='translation',empty='待填写',client=null,kind='total'){
 return Object.entries(values||{}).map(([code,amount])=>`${code} ${formatFinanceAmount(amount,module,null,'-',kind,client)}`).join(' / ')||empty
}
export const formatFinanceUnitPrice=(value,module='translation',empty='-',client=null)=>formatFinanceAmount(value,module,4,empty,'unit_price',client)
export const formatFinanceSubtotal=(value,module='translation',empty='-',client=null)=>formatFinanceAmount(value,module,2,empty,'subtotal',client)
export const formatFinanceTaxPrice=(value,module='translation',key='',client=null)=>key.startsWith('unit')?formatFinanceUnitPrice(value,module,'-',client):formatFinanceAmount(value,module,null,'-','total',client)
export function financeFormatter(client){
 return {
  formatFinanceAmount:(value,module,fallback,empty,kind)=>formatFinanceAmount(value,module,fallback,empty,kind,client),
  formatFinanceMoney:(values,module,empty,kind)=>formatFinanceMoney(values,module,empty,client,kind),
  formatFinanceUnitPrice:(value,module,empty)=>formatFinanceUnitPrice(value,module,empty,client),
  formatFinanceSubtotal:(value,module,empty)=>formatFinanceSubtotal(value,module,empty,client),
  formatFinanceTaxPrice:(value,module,key)=>formatFinanceTaxPrice(value,module,key,client),
  financeAmountDigits:(module,kind)=>financeAmountDigits(module,kind,client),
  financePrecisionParams:module=>financePrecisionParams(module,client)
 }
}
if(typeof window!=='undefined'){
 const reset=()=>{cachedOwner='';clientCache.clear();revision.value++}
 window.addEventListener('storage',({key})=>{
  if(!key||key==='user_id'||key==='user_name'){reset();return}
  // 其他窗口的表单草稿、筛选等频繁写入，无需重绘所有金额。
  const prefix=storageKey()
  if(key===prefix)cachedOwner=''
  else if(key.startsWith(prefix+':client:'))clientCache.delete(key)
  else return
  revision.value++
 })
 window.addEventListener('auth-session-clearing',reset)
}
