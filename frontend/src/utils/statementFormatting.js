// 单价仅在对外展示时四舍五入，不改变原始单价和金额计算。
export function statementTaxLabel(statement){
  const labels=new Set((statement.rows||[]).map(row=>row.unit_label).filter(Boolean))
  if(['interpretation','annotation','recruitment','development'].includes(statement.module))return labels.size>1?'税口径按项目':[...labels][0]||''
  const taxLabels=[...labels].filter(label=>['含税','不含税'].includes(label))
  return taxLabels.length>1?'含税／不含税（按项目）':statement.tax_included?'含税':'不含税'
}
export function statementUnitPrice(value){
  if(value==null||value==='')return '-'
  const match=String(value).trim().match(/^([+-]?)(\d+)(?:\.(\d*))?$/)
  if(!match)return Number.isFinite(Number(value))?Number(value).toFixed(3):'-'
  const decimals=(match[3]||'').padEnd(4,'0')
  let scaled=BigInt(match[2])*1000n+BigInt(decimals.slice(0,3))
  if(Number(decimals[3])>=5)scaled++
  return `${match[1]==='-'&&scaled?'-':''}${scaled/1000n}.${String(scaled%1000n).padStart(3,'0')}`
}

export const statementColumnWeights={received_date:24,project_name:35.7,language_pair:17.6,workload:29.7,unit_price:30,subtotal:22,remarks:34}
export function statementMonthLabel(data){
 const raw=String(data.month||''),clean=raw.replace(/[（(]合并(?:账期|账单)[）)]|合并账单|未分账期/g,'').replace(/^[\s·、]+|[\s·、]+$/g,'')
 if(clean.replace(/\d{4}-(?:0[1-9]|1[0-2])|第\s*\d+\s*期|[\s·、,，/]+/g,''))return clean
 const matches=clean.match(/\d{4}-(?:0[1-9]|1[0-2])/g),months=[...new Set(matches||data.months||[])].sort()
 if(!months.length)return clean
 const groups=new Map()
 for(const value of months){if(!/^\d{4}-(?:0[1-9]|1[0-2])$/.test(value))return clean;const [year,month]=value.split('-');if(!groups.has(year))groups.set(year,[]);groups.get(year).push(Number(month))}
 const compact=()=>[...groups].map(([year,values])=>`${year}年${values.length>1&&values.at(-1)-values[0]+1===values.length?`${values[0]}-${values.at(-1)}`:values.join('、')}${values.length>=3?'月份':'月'}`).join('、')
 const periods=data.billing_periods||[]
 if(periods.some(item=>item.period_number)){const numbers=new Set(periods.map(item=>item.period_number));if(numbers.size===1)return `${compact()} · 第${[...numbers][0]}期`;return periods.map(item=>statementMonthLabel({month:item.month})+(item.period_number?` · 第${item.period_number}期`:'')).join('、')}
 const numbers=[...new Set([...clean.matchAll(/第\s*(\d+)\s*期/g)].map(match=>match[1]))]
 return numbers.length===1?`${compact()} · 第${numbers[0]}期`:numbers.length?clean:compact()
}
export const statementBasis=value=>String(value||'').replace(/[（(]每1(?:\.0+)?计价[）)]/g,'')
export const isFixedStatementRow=row=>row?.pricing_mode==='fixed'||(!row?.pricing_mode&&String(row?.basis||'').split('\n')[0]==='固定收费')

export const statementTitle=statement=>{const title=statement.title||'对账单',prefix=statement.month?`${statement.month} `:'';return prefix&&title.startsWith(prefix)?title.slice(prefix.length):title}

export const statementFileStem=name=>String(name||'客户对账单').replace(/[<>:"/\\|?*\x00-\x1f]/g,'_').replace(/[. ]+$/,'').slice(0,120).replace(/(?:\.(?:xlsx|pdf))+$/i,'')||'客户对账单'
export const statementFileName=(name,format='excel')=>statementFileStem(name)+(format==='pdf'?'.pdf':'.xlsx')


// 只同步自动生成的计价口径，保留手工填写的说明和每份计价数量。
export function changeStatementWorkloadUnit(row, unit) {
  row.workload_unit = unit
  const metric = {页:'页数', 份:'份数', 字数:'字数'}[unit]
  if (!metric || !row.basis) return
  row.basis = row.basis.replace(/^(我司统计|客户统计) · (页数|份数|字数|字符数（不计空格）|外文字数|中朝字数)(?=（每|$)/, '$1 · '+metric)
    .replace(/ · (页|份)$/, ' · '+unit)
}
