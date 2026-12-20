import {matchesSearch} from './searchMatching.js'
const compareDepartment=(a,b)=>a<b?-1:a>b?1:0
const weeklyShiftOrder = ['早早班', '早班', '晚班', '晚晚班']

function weeklyShiftRank(shift) {
 // 只取班次名称，固定、居家等附加说明不改变顺序。
 const label = String(shift || '').trim()
 const rank = weeklyShiftOrder.findIndex(name => label.startsWith(name))
 return rank < 0 ? weeklyShiftOrder.length : rank
}

function shiftDateLabel(dates){
 const ranges=[]
 let start,end
 const append=()=>{if(start)ranges.push(start===end?start:`${start} 至 ${end}`)}
 for(const day of dates){
  if(end&&Date.parse(`${day}T00:00:00+08:00`)-Date.parse(`${end}T00:00:00+08:00`)===86400000){end=day;continue}
  append();start=end=day
 }
 append();return ranges.join('、')||'-'
}

export function filterWeeklyShifts(rows,{name='',shift='',department=''}={}){
 const combined=new Map()
 for(const row of rows){
  const dept=row.department||'未分配部门'
  if(!matchesSearch(row.name,name)||!matchesSearch(row.shift,shift)||(department&&dept!==department))continue
  const periods=row.periods||[]
  // 班次名称相同但时段不同，或同名不同人员，均保留独立记录。
  const key=JSON.stringify([dept,row.user_id||row.name,row.shift,periods])
  if(!combined.has(key))combined.set(key,{...row,department:dept,periods,dates:new Set()})
  if(row.day)combined.get(key).dates.add(row.day)
 }
 return [...combined.values()].map(row=>{
  const dates=[...row.dates].sort()
  return {...row,dates,day:dates[0]||'',dateLabel:shiftDateLabel(dates)}
 }).sort((a,b)=>compareDepartment(a.department,b.department)
   || weeklyShiftRank(a.shift) - weeklyShiftRank(b.shift)
   || String(a.name||'').localeCompare(String(b.name||''),'zh-CN')
   || String(a.user_id||'').localeCompare(String(b.user_id||''))
   || a.day.localeCompare(b.day)
   || String(a.shift||'').localeCompare(String(b.shift||''),'zh-CN'))
}

function groupByDepartment(rows){
 const groups=new Map()
 for(const row of rows){
  const department=row.department||'未分配部门'
  if(!groups.has(department))groups.set(department,[])
  groups.get(department).push(row)
 }
 return [...groups].map(([department,records])=>({department,records}))
}

export function groupWeeklyPage(rows,page=1,size=10){
 return groupByDepartment(rows.slice((page-1)*size,page*size))
}

const isNightDuty=row=>!!row.night_duty||String(row.shift).includes('夜间')

export function sortWeekendShifts(rows){
 return [...rows].sort((a,b)=>Number(isNightDuty(a))-Number(isNightDuty(b))
  ||compareDepartment(a.department||'未分配部门',b.department||'未分配部门')
  ||a.day.localeCompare(b.day)||a.name.localeCompare(b.name,'zh-CN'))
}

export function groupWeekendShifts(rows){
 const sorted=sortWeekendShifts(rows)
 return [false,true].map(night=>({
  night,
  departments:groupByDepartment(sorted.filter(row=>isNightDuty(row)===night))
 })).filter(section=>section.departments.length)
}
