export function financeManagerRoleLines(row={}){
  const names=[...new Set((row.clientPrimaryManagerNames||row.client_primary_manager_names||[]).map(name=>String(name||'').trim()).filter(Boolean))]
  const registered=String(row.clientManager||row.client_manager_name||row.client_manager||'').trim()
  if(names.length===1&&names[0]===registered)return [`${registered}（客户经理／项目登记经理）`]
  return [names.length?`客户经理：${names.join('、')}`:'',registered?`项目登记经理：${registered}`:''].filter(Boolean)
}
export const financeManagerRoleText=row=>financeManagerRoleLines(row).join('\n')||'未设置'
