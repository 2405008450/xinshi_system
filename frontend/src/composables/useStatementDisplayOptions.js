import {reactive,watch,onBeforeUnmount,toValue} from 'vue'
const keys=['sequence','received_date','project_name','language_pair','workload','unit_price','subtotal','remarks','statement_number','billing_month','tax_label','issue_date','account_information']
const defaults=()=>({clientNameMode:'full',subClientDisplay:'header',hiddenColumns:[],amountDigits:{}})
export function useStatementDisplayOptions(module,clientId){
 const owner=localStorage.getItem('user_id')||localStorage.getItem('user_name')||'anonymous'
 const storageKey=()=>toValue(clientId)?`statement-display:${owner}:${toValue(module)}:client:${encodeURIComponent(String(toValue(clientId)))}`:null
 const normalize=value=>({clientNameMode:['full','short','hidden'].includes(value?.clientNameMode)?value.clientNameMode:'full',subClientDisplay:['hidden','header','column'].includes(value?.subClientDisplay)?value.subClientDisplay:'header',hiddenColumns:Array.isArray(value?.hiddenColumns)?[...new Set(value.hiddenColumns.filter(key=>keys.includes(key)))]:[],amountDigits:Object.fromEntries(['unit_price','subtotal','total'].filter(key=>Number.isInteger(value?.amountDigits?.[key])&&value.amountDigits[key]>=0&&value.amountDigits[key]<=6).map(key=>[key,value.amountDigits[key]]))})
 let reading=false
 const read=()=>{try{return normalize(JSON.parse(storageKey()?localStorage.getItem(storageKey())||'null':'null'))}catch{return defaults()}}
 const options=reactive(defaults())
 function reload(){reading=true;try{Object.assign(options,read())}finally{reading=false}}
 watch(storageKey,reload,{immediate:true,flush:'sync'})
 function refresh(event){if(event.type==='storage'?event.key!==storageKey():event.detail!==storageKey())return;reload()}
 watch(options,()=>{if(reading||!storageKey())return;try{localStorage.setItem(storageKey(),JSON.stringify(options));window.dispatchEvent(new CustomEvent('statement-display-changed',{detail:storageKey()}))}catch{}},{deep:true,flush:'sync'})
 window.addEventListener('storage',refresh);window.addEventListener('statement-display-changed',refresh)
 onBeforeUnmount(()=>{window.removeEventListener('storage',refresh);window.removeEventListener('statement-display-changed',refresh)})
 return options
}
