export function salaryTerms(row={},model={}){return row.salary_group?row:model}
export function salaryUnit(row,model){
  const value=salaryTerms(row,model)
  return value.salary_basis==null||value.salary_multiplier==null?undefined:Number(value.salary_basis)*Number(value.salary_multiplier)
}
export function salaryDescription(row,model){
  const value=salaryTerms(row,model)
  return `${value.salary_period==='annual'?'年薪':'月薪'} ${value.salary_basis??'待填'} × ${value.salary_multiplier??'待填'}倍`
}
export function initializeSalaryGroups(model){
  for(const row of model.rates||[]){
    const values=salaryTerms(row,model)
    const period=values.salary_period||'monthly',basis=values.salary_basis,multiplier=values.salary_multiplier
    Object.assign(row,{salary_group:true,salary_period:period,salary_basis:basis==null?undefined:Number(basis),salary_multiplier:multiplier==null?undefined:Number(multiplier)})
  }
}
export function salaryQuote(model){return (model.rates||[]).map((row,index)=>`${model.rates.length>1?'组合单价'+(index+1)+'：':''}${salaryDescription(row,model)}`).join('；')||'未填写'}
