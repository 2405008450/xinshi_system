import {ref} from 'vue'

export const financeManagerDepartmentLabels={both:'客户部和销售部',customer:'仅客户部',sales:'仅销售部'}
const modules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'}
export const financeManagerWindows=Object.entries(modules).flatMap(([module,label])=>[
  {key:module+'.main',group:label,label:'财务主表'},
  {key:module+'.process',group:label,label:'财务流程查询'},
  {key:module+'.statement',group:label,label:'对账单'},
  {key:module+'.special',group:label,label:'特殊结算'},
  {key:module+'.invoice',group:label,label:'发票开具'},
  ...(module==='translation'?[
    {key:module+'.audit',group:label,label:'查账'},
    {key:module+'.collection',group:label,label:'追账'},
    {key:module+'.backup',group:label,label:'对账单备份'},
  ]:[]),
]).concat({key:'revenue',group:'综合',label:'营收统计'})
const valid=value=>Object.hasOwn(financeManagerDepartmentLabels,value)
export const normalizeFinanceManagerDepartments=saved=>Object.fromEntries(financeManagerWindows.map(row=>[row.key,valid(saved?.[row.key])?saved[row.key]:'both']))
const revision=ref(0)
const storageKey=()=>`finance-manager-departments:${typeof localStorage==='undefined'?'anonymous':localStorage.getItem('user_id')||localStorage.getItem('user_name')||'anonymous'}`
export function readFinanceManagerDepartments(){
  try{return normalizeFinanceManagerDepartments(JSON.parse(localStorage.getItem(storageKey())||'{}'))}catch{return normalizeFinanceManagerDepartments({})}
}
export function financeManagerDepartment(key){revision.value;return readFinanceManagerDepartments()[key]||'both'}
export function saveFinanceManagerDepartments(values){localStorage.setItem(storageKey(),JSON.stringify(normalizeFinanceManagerDepartments(values)));revision.value++}
if(typeof window!=='undefined'){
  window.addEventListener('storage',()=>revision.value++)
  window.addEventListener('auth-session-clearing',()=>revision.value++)
}
