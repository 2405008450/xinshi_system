export function financeManagerSelection(query={},onlyMine=true){
  const ids=Array.isArray(query.manager_ids)?[...query.manager_ids]:[]
  return {...(query.excluded_customers!=null?{excluded_customers:query.excluded_customers}:{}),only_mine:query.only_mine??(!ids.length&&!query.client_manager&&onlyMine),manager_ids:ids,client_manager:query.client_manager||'',manager_basis:['customer','project','either'].includes(query.manager_basis)?query.manager_basis:'customer'}
}

export const financeManagerBasisLabel=basis=>({customer:'仅客户主负责人',project:'仅项目登记经理',either:'客户主负责人或项目登记经理'}[basis]||'仅客户主负责人')

// 从进账定位对账单时只解除人员筛选，保留客户排除条件及其他查询范围。
export function incomingStatementQuery(query) {
  return {...query,only_mine:false,manager_ids:[],client_manager:''}
}
