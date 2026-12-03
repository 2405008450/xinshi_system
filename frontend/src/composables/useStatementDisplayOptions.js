import {reactive,watch,onBeforeUnmount} from 'vue'
const keys=['sequence','received_date','project_name','language_pair','workload','unit_price','subtotal','remarks']
const defaults=()=>({clientNameMode:'full',subClientDisplay:'header',hiddenColumns:[]})
export function useStatementDisplayOptions(module){
 const owner=localStorage.getItem('user_id')||localStorage.getItem('user_name')||'anonymous'
 const storageKey=`statement-display:${owner}:${module}`
 const normalize=value=>({clientNameMode:value?.clientNameMode==='short'?'short':'full',subClientDisplay:['hidden','header','column'].includes(value?.subClientDisplay)?value.subClientDisplay:'header',hiddenColumns:Array.isArray(value?.hiddenColumns)?[...new Set(value.hiddenColumns.filter(key=>keys.includes(key)))]:[]})
 let reading=false
 const read=()=>{try{return normalize(JSON.parse(localStorage.getItem(storageKey)||'null'))}catch{return defaults()}}
 const options=reactive(read())
 function refresh(event){if(event.type==='storage'?event.key!==storageKey:event.detail!==storageKey)return;reading=true;try{Object.assign(options,read())}finally{reading=false}}
 watch(options,()=>{if(reading)return;try{localStorage.setItem(storageKey,JSON.stringify(options));window.dispatchEvent(new CustomEvent('statement-display-changed',{detail:storageKey}))}catch{}},{deep:true,flush:'sync'})
 window.addEventListener('storage',refresh);window.addEventListener('statement-display-changed',refresh)
 onBeforeUnmount(()=>{window.removeEventListener('storage',refresh);window.removeEventListener('statement-display-changed',refresh)})
 return options
}
