export function statementPresentation(data,clientNameMode='full',subClientDisplay='header'){
 const copyRow=row=>({...row,...(row.presentation_original||{})})
 const result={...data,...(data.presentation_original||{}),rows:(data.rows||[]).map(copyRow),client_name_mode:clientNameMode,sub_client_display:subClientDisplay}
 if(data.edit_rows)result.edit_rows=data.edit_rows.map(copyRow)
 const rows=result.edit_rows?[...result.rows,...result.edit_rows]:result.rows
 result.client_full_name=data.client_full_name||data.client_name||''
 result.client_name=clientNameMode==='hidden'?'':clientNameMode==='short'?(data.client_short_name||result.client_full_name):result.client_full_name
 const names=[...new Set([data.sub_client_original_name||data.sub_client_name,...rows.map(row=>row.sub_client_original_name||row.sub_client_name)].filter(Boolean))]
 result.sub_client_name=subClientDisplay==='header'?names.join('、'):null
 if(subClientDisplay==='hidden'){
  result.sub_client_code=null
  const remove=value=>typeof value==='string'?names.slice().sort((a,b)=>b.length-a.length).reduce((text,name)=>text.split(name).join(''),value).replace(/^[ ·、|/-]+|[ ·、|/-]+$/g,''):value
  result.title=remove(result.title)
  for(const row of rows)for(const key of ['project_name','remarks','language_pair','customer_order_no','origin_client_name'])row[key]=remove(row[key])
 }
 for(const row of rows)row.sub_client_name=subClientDisplay==='column'?(row.sub_client_original_name||row.sub_client_name||''):null
 return result
}
