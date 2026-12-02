// 仅用于本公司对账单/开票主体字段，不用于客户名称匹配。
export const financeSubjectLabels={guangzhou:'广州总公司',shenzhen:'深圳分公司',shanghai:'上海分公司'}
export const financeSubjectCompanies={guangzhou:'广州信实翻译服务有限公司',shenzhen:'广州信实翻译服务有限公司深圳分公司',shanghai:'广州信实翻译服务有限公司上海分公司'}
const normalize=value=>String(value??'').replace(/\s+/gu,'').toLowerCase()
const aliases={guangzhou:['广州','广州公司','广州分公司','广州总公司','广州信实翻译公司','广州信实翻译服务公司','信实翻译公司','信实翻译服务有限公司','信实公司','信实总公司'],shenzhen:['深圳','深圳公司','深圳分公司'],shanghai:['上海','上海公司','上海分公司']}
export function financeSubjectKey(company,fallback){
  const name=normalize(company)
  if(!name)return fallback?financeSubjectKey(fallback):null
  return Object.keys(aliases).find(key=>[key,financeSubjectCompanies[key],...aliases[key]].some(alias=>normalize(alias)===name))??null
}
