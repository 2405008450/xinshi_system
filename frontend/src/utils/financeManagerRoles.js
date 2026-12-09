const uniqueNames=value=>[...new Set((Array.isArray(value)?value:[value]).map(name=>String(name??'').trim()).filter(Boolean))]

// 按每个项目判断角色重叠，避免跨项目汇总后把不同的登记归属误隐藏。
export function financeManagerRoles(row={}){
  const owners=uniqueNames(row.clientPrimaryManagerNames||row.client_primary_manager_names||[])
  const registered=uniqueNames(row.clientManagers||row.client_managers||[row.clientManager||row.client_manager_name||row.client_manager||row.manager])
  return {owners,registrars:registered.filter(name=>!owners.includes(name))}
}

export function financeManagerRoleLines(row={}){
  const {owners,registrars}=financeManagerRoles(row)
  return [owners.length?`客户主负责人：${owners.join('、')}`:'',registrars.length?`项目登记经理：${registrars.join('、')}`:''].filter(Boolean)
}
export const financeManagerRoleText=row=>financeManagerRoleLines(row).join('\n')||'未设置'
