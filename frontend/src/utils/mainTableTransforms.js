import {matchesSearchFields} from './searchMatching.js'
export function filterAndSortRows(rows,conditions,sortField,direction,value){
 const selected=rows.filter(row=>conditions.every(c=>!c.value.trim()||matchesSearchFields([value(row,c.field)],c.value)))
 if(sortField)selected.sort((a,b)=>String(value(a,sortField)??'').localeCompare(String(value(b,sortField)??''),'zh-CN',{numeric:true,sensitivity:'base'})*(direction==='descending'?-1:1))
 return selected
}
