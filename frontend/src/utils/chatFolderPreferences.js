export const projectFolderModules=['translation','annotation','interpretation','recruitment']
export const folderDayOptions=[3,7,30]
export const normalizeFolderDays=value=>folderDayOptions.includes(value)?value:3

// 目录名称表示 UTC+8 业务日期，不依赖浏览器所在时区。
export function folderDateStamp(row){
 if(row.isConversation)return null
 const value=String(row.name||'').trim(),match=/^(?:(\d{2})|(\d{4}))-?(\d{2})-?(\d{2})$/.exec(value)
 if(!match)return null
 const year=match[2]?Number(match[2]):2000+Number(match[1]),month=Number(match[3]),day=Number(match[4])
 const stamp=Date.UTC(year,month-1,day),date=new Date(stamp)
 return date.getUTCFullYear()===year&&date.getUTCMonth()===month-1&&date.getUTCDate()===day?stamp:null
}
export function projectDateFolders(rows,days,now=Date.now()){
 const day=new Date(now+8*3600000),cutoff=Date.UTC(day.getUTCFullYear(),day.getUTCMonth(),day.getUTCDate())-(normalizeFolderDays(days)-1)*86400000
 const dated=rows.map(row=>({row,stamp:folderDateStamp(row)})).filter(item=>item.stamp!==null).sort((a,b)=>b.stamp-a.stamp||String(a.row.id).localeCompare(String(b.row.id)))
 return {other:rows.filter(row=>folderDateStamp(row)===null),recent:dated.filter(item=>item.stamp>=cutoff).map(item=>item.row),older:dated.filter(item=>item.stamp<cutoff).map(item=>item.row)}
}

// 月份来源于目录标注的业务日期；每月独立保留最新 N 个日期目录。
export const projectMonthFolderId=(rootId,month)=>`project-month:${rootId}:${month}`
export function projectMonthFolders(rows,days){
 const groups=new Map(),other=[]
 for(const row of rows){
  const stamp=folderDateStamp(row)
  if(stamp===null){other.push(row);continue}
  const month=new Date(stamp).toISOString().slice(0,7).replace('-','')
  if(!groups.has(month))groups.set(month,[])
  groups.get(month).push({row,stamp})
 }
 const months=[...groups].sort(([a],[b])=>b.localeCompare(a)).map(([month,entries])=>{
  const dates=entries.sort((a,b)=>b.stamp-a.stamp||String(a.row.id).localeCompare(String(b.row.id))).map(item=>item.row)
  // 同一天存在多个目录时一同展示，不把同一天分到折叠区。
  const stamps=[...new Set(entries.map(item=>item.stamp))],visible=new Set(stamps.slice(0,normalizeFolderDays(days)))
  return {month,name:month.slice(2),dates,recent:dates.filter(row=>visible.has(folderDateStamp(row))),older:dates.filter(row=>!visible.has(folderDateStamp(row)))}
 })
 return {other,recent:months.slice(0,2),older:months.slice(2),months}
}
