export function customerOptionLabel(option){return [...new Set([option.name,option.shortName||option.short_name,option.code].filter(Boolean))].join(' / ')}
export function financeCustomerOptions(rows){
  const clients=new Map(),subClients=new Map()
  for(const row of rows){
    if(row.client_id)clients.set(String(row.client_id),{id:String(row.client_id),name:row.client_full_name||row.client_name,shortName:row.client_short_name,code:row.client_code})
    if(row.sub_client_id)subClients.set(String(row.sub_client_id),{id:String(row.sub_client_id),name:row.sub_client_full_name||row.sub_client_name,shortName:row.sub_client_short_name,code:row.sub_client_code,parentClientId:String(row.client_id)})
  }
  const sort=map=>[...map.values()].sort((a,b)=>customerOptionLabel(a).localeCompare(customerOptionLabel(b),'zh-CN'))
  return {clients:sort(clients),subClients:sort(subClients)}
}
export function matchesFinanceCustomers(row,clients=[],children=[]){return (!clients.length||clients.includes(String(row.client_id)))&&(!children.length||children.includes(String(row.sub_client_id)))}
export function matchesFinancePeriod(row,month,period){const number=row.billed_by_parent?row.effective_period_number:row.payload?.settlement?.period_number;return (!month||row.billing_month===month)&&(period==null||period==='all'||(period==='unassigned'?number==null:Number(number)===Number(period)))}
