import {matchesSearch} from './searchMatching.js'
const compareDepartment=(a,b)=>a<b?-1:a>b?1:0

export function filterWeeklyShifts(rows,{name='',shift=''}={}){
 return rows.filter(row=>matchesSearch(row.name,name)&&matchesSearch(row.shift,shift))
  .map(row=>({...row,department:row.department||'未分配部门'}))
  .sort((a,b)=>compareDepartment(a.department,b.department)||a.day.localeCompare(b.day)||a.name.localeCompare(b.name,'zh-CN')||String(a.user_id||'').localeCompare(String(b.user_id||'')))
}

export function groupWeeklyPage(rows,page=1,size=10){
 const groups=new Map()
 for(const row of rows.slice((page-1)*size,page*size)){
  if(!groups.has(row.department))groups.set(row.department,[])
  groups.get(row.department).push(row)
 }
 return [...groups].map(([department,records])=>({department,records}))
}

export function sortWeekendShifts(rows){
 return [...rows].sort((a,b)=>Number(!!a.night_duty||String(a.shift).includes('夜间'))-Number(!!b.night_duty||String(b.shift).includes('夜间'))||compareDepartment(a.department||'未分配部门',b.department||'未分配部门')||a.day.localeCompare(b.day)||a.name.localeCompare(b.name,'zh-CN'))
}
