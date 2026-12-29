import {computed,ref,reactive} from 'vue'
export const financeNoteModules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'}
export const financeNoteKinds={internal:'内部说明',customer:'客户说明'}
const revision=ref(0),prefix='finance-note-defaults:'
const selections=reactive(new Map())
const userKey=()=>localStorage.getItem('user_id')||localStorage.getItem('user_name')||'anonymous'
const key=()=>prefix+userKey()
export function readFinanceNoteDefaults(){
  let saved={}
  try{saved=JSON.parse(localStorage.getItem(key())||'{}')||{}}catch{localStorage.removeItem(key())}
  return Object.fromEntries(Object.keys(financeNoteModules).map(module=>[module,saved[module]==='customer'?'customer':'internal']))
}
export function saveFinanceNoteDefaults(values){
  const saved=Object.fromEntries(Object.keys(financeNoteModules).map(module=>[module,values[module]==='customer'?'customer':'internal']))
  localStorage.setItem(key(),JSON.stringify(saved));selections.clear();revision.value++
}
export function useFinanceNoteDefault(module){return computed(()=>{revision.value;return readFinanceNoteDefaults()[typeof module==='function'?module():module]||'internal'})}
export function useFinanceNoteSelection(module,identity){
  const defaultKind=useFinanceNoteDefault(module)
  const selectionKey=()=>[userKey(),typeof module==='function'?module():module,typeof identity==='function'?identity():identity].join(':')
  return computed({get:()=>selections.get(selectionKey())||defaultKind.value,set:value=>selections.set(selectionKey(),value==='customer'?'customer':'internal')})
}
if(typeof window!=='undefined')window.addEventListener('storage',event=>{if(event.key===key()||event.key===null||event.key==='user_id'||event.key==='user_name'){selections.clear();revision.value++}})
export function financeNoteValue(row,kind){
  return kind==='customer'?row.customerExplanation??row.customer_explanation??row.payload?.settlement?.customer_explanation??'':row.explanation??row.payload?.explanation??''
}
