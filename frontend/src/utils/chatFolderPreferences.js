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
