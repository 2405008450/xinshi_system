export function financeManagerSelection(query={},onlyMine=true){
  const ids=Array.isArray(query.manager_ids)?[...query.manager_ids]:[]
  return {only_mine:query.only_mine??(!ids.length&&!query.client_manager&&onlyMine),manager_ids:ids,client_manager:query.client_manager||'',manager_basis:query.manager_basis==='project'?'project':'customer'}
}
