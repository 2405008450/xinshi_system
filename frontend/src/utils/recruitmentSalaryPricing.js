export function salaryTerms(row={},model={}){return row.salary_group?row:model}
export function salaryUnit(row,model){
  const value=salaryTerms(row,model)
  return value.salary_basis==null||value.salary_multiplier==null?undefined:Number(value.salary_basis)*Number(value.salary_multiplier)
}
export function salaryDescription(row,model,amountText=value=>value){
  const value=salaryTerms(row,model)
  return `${value.salary_period==='annual'?'年薪':'月薪'} ${value.salary_basis==null?'待填':amountText(value.salary_basis)} × ${value.salary_multiplier??'待填'}倍`
}
export function initializeSalaryGroups(model){
  for(const row of model.rates||[]){
    const values=salaryTerms(row,model)
    const period=values.salary_period||'monthly',basis=values.salary_basis,multiplier=values.salary_multiplier
    Object.assign(row,{salary_group:true,salary_period:period,salary_basis:basis==null?undefined:Number(basis),salary_multiplier:multiplier==null?undefined:Number(multiplier)})
  }
}
export function salaryQuote(model,amountText){return (model.rates||[]).map((row,index)=>`${model.rates.length>1?'薪资类型'+(index+1)+'：':''}${salaryDescription(row,model,amountText)}`).join('；')||(model.salary_pricing&&model.salary_multiplier!=null?salaryDescription({},{...model,salary_basis:undefined}):'未填写')}

export function candidateSalaryGroups(model,people){
  if(!model.salary_pricing||!people?.length)return model.rates
  people=people.filter(person=>person.onboarded!==false)
  if(!people.length)return []
  const old=model.rates||[],byId=new Map(old.flatMap(row=>(row.salary_candidate_ids||[]).map(id=>[id,row]))),groups=new Map()
  for(const person of people){
    const previous=byId.get(person.id)
    let period=previous?.salary_period||model.salary_period||'monthly'
    if(!previous&&person[period+'_salary']==null){const other=period==='monthly'?'annual':'monthly';if(person[other+'_salary']!=null)period=other}
    const basis=person[period+'_salary']==null?undefined:Number(person[period+'_salary'])
    const template=previous||old.find(row=>(row.salary_period||model.salary_period||'monthly')===period)||old[0]||{}
    const multiple=template.salary_group?template.salary_multiplier:(template.salary_multiplier??model.salary_multiplier)
    const key=JSON.stringify([period,basis,person.currency,multiple==null?null:Number(multiple)])
    if(!groups.has(key))groups.set(key,{...template,direction:template.direction||'招聘服务费',salary_group:true,salary_period:period,salary_basis:basis,salary_multiplier:multiple,currency:person.currency,unit:'人',quantity:0,salary_candidate_ids:[],tax_prices:null,taxPrices:{}})
    const group=groups.get(key);group.quantity++;group.salary_candidate_ids.push(person.id)
  }
  return [...groups.values()]
}
