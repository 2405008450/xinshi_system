import {matchesSearchFields} from './searchMatching.js'
import {businessDateTimeInputValue} from './dateTime.js'
import {accountsWithoutPayerName} from './incomingAccounts.js'

export function matchesComparison(item,orders,keyword){
  if(!keyword)return true
  const fields=[item.proof?.name,item.proof?.image,item.clientName,item.candidate_name,item.projectName,item.label,...(item.names||[])]
  const addDate=value=>{
    if(!value)return
    const date=String(value).slice(0,10)
    fields.push(date,date.replaceAll('-','/'),date.replaceAll('-',''),date.replace('-','年').replace('-','月')+'日')
  }
  addDate(item.date)
  for(const number of new Set([item.orderNo,...(item.orders||[])])){
    if(!number)continue
    const order=orders?.[item.module]?.[item.client]?.[number]
    fields.push(number,order?.name)
    addDate(order?.date)
  }
  return matchesSearchFields(fields,keyword)
}

export const proofTabs=['proof_exact','proof_direct','proof_clock','proof_review']
export const regularTabs=['combined_date','combined','eligible','exact','near','projects']
export const rankedComparisonTabs=[...proofTabs,...regularTabs]
export const hasProofTabs=data=>Array.isArray(data.ranked) &&
  Boolean(data.proof_clock?.length || data.payments?.some(item=>item.proof))
export const comparisonTitles={proof_exact:'水单：客户名＋同额＋日期＋时间',proof_direct:'水单：户名＋同额＋日期＋时间',
  proof_review:'水单：待核实',proof_clock:'水单：同额＋日期＋时间',combined_date:'客户名＋同额＋日期',combined:'客户名＋同额',
  eligible:'同额＋日期',exact:'同额',near:'近似金额',projects:'客户名候选项目'}
export const disabledComparisonTab=(account,key)=>accountsWithoutPayerName.includes(account)
  && ['proof_exact','proof_direct','combined_date','combined','projects'].includes(key)

export function firstComparisonTab(data,account){
  if(!Array.isArray(data.ranked))return 'combined_date'
  const groups=comparisonGroups(data,account)
  if(groups.proof_clock.some(i=>i.proof.recommended))return 'proof_clock'
  return ['proof_exact','proof_direct','proof_clock','combined_date','combined','eligible','exact','projects','proof_review','near'].find(
    key=>!disabledComparisonTab(account,key)&&groups[key].length
  )||'eligible'
}

export function comparisonTabCounts(report,data,account){
  if(Array.isArray(data?.ranked)){
    const groups=comparisonGroups(data,account)
    return Object.fromEntries(rankedComparisonTabs.map(key=>[key,groups[key].length]))
  }
  const counts=report.rank_counts
  // 历史快照中的 exact 是同额并集，第四个页签已排除第三个页签。
  const exact=Number.isInteger(counts?.exact)&&Number.isInteger(counts.eligible)&&counts.exact>=counts.eligible
    ?counts.exact-counts.eligible:undefined
  return {...counts,exact,
    near:report.near,projects:report.project_count}
}

function distance(value){
  return value??Number.MAX_SAFE_INTEGER
}

function byRule(a,b){
  return Number(b.method_same)-Number(a.method_same)
    || (a.rule||'Z').localeCompare(b.rule||'Z')
    || distance(a.distance)-distance(b.distance)
    || distance(a.created_gap)-distance(b.created_gap)
}

function unitKey(item){
  return item.key || (item.orderNo && JSON.stringify([item.module,item.orderNo])) || item.payment_id || item
}

// 同一单元在最早命中的可用页签展示。保留该页签内金额相同的各笔独立实收。
function comparisonGroups(data,account){
  const ranked=data.ranked.map(item=>{
    if(!item.registrations?.some(confirmedCandidate))return item
    const pending=item.registrations.filter(p=>!confirmedCandidate(p))
    if(!pending.length)return item
    const base=item.registration_only?{...item,...pending[0]}:item
    return {...base,registrations:pending,review_links:undefined,review_status:undefined}
  })
  const clockPayments=new Set((data.proof_clock||[]).map(item=>item.payment_id))
  // 旧快照可能只保存了户名待核实的登记，不能把它当作已完成时差核对。
  const proofGroup=item=>item.proof?.group==='proof_time' && !clockPayments.has(item.payment_id)
    ? 'proof_review' : item.proof?.group
  const groups={
    proof_clock:data.proof_clock||[],
    ...Object.fromEntries(['proof_exact','proof_direct','proof_review'].map(key=>[key,(data.payments||[]).filter(p=>proofGroup(p)===key)
      .sort((a,b)=>distance(a.proof.gap)-distance(b.proof.gap))])),
    combined_date:ranked.filter(i=>i.names?.length&&i.rule),
    combined:ranked.filter(i=>i.names?.length&&!i.rule),
    eligible:ranked.filter(i=>!i.names?.length&&i.rule),
    exact:ranked.filter(i=>!i.names?.length&&!i.rule),
    near:data.near||[],
    projects:data.projects||[]
  }
  const seen=new Set()
  for(const key of rankedComparisonTabs){
    groups[key]=disabledComparisonTab(account,key)?[]:groups[key].filter(item=>
      !confirmedCandidate(item)&&!seen.has(unitKey(item)))
    for(const item of groups[key])seen.add(unitKey(item))
  }
  return groups
}

export function proofGapLabel(gap){
  const days=Math.floor(gap/86400),hours=Math.floor(gap/3600)%24
  return [days&&days+' 天', (days||hours)&&hours+' 小时', Math.floor(gap/60)%60+' 分',
    Number((gap%60).toFixed(3))+' 秒'].filter(Boolean).join(' ')
}

export function clockSections(items, mode){
  const labels={match:'三方同额，时差不超过 5 分钟（不受整百限制）',round:'2,000 元以内（含）的整百金额，待人工确认',
    late:mode==='A'?'三方同额，跨日或时差超过 5 分钟':'三方同额，时差超过 5 分钟',amount:'水单与流水同额，登记金额不同，时差不超过 5 分钟'}
  return Object.entries(labels).map(([kind,label])=>{
    const list=items.filter(i=>i.proof.mode===mode&&i.proof.kind===kind)
    list.sort((a,b)=>(kind==='amount'?Number(a.proof.delta)-Number(b.proof.delta):0)||a.proof.gap-b.proof.gap)
    return {kind,label,list}
  })
}

// 与通知选人共用后端排序值。旧接口未提供时保留原页签顺序。
function compareProofRank(a,b){
  const left=a.item.proof_rank,right=b.item.proof_rank
  if(!left||!right)return 0
  for(let i=0;i<left.length;i++){
    if(left[i]!==right[i])return left[i]-right[i]
  }
  return 0
}

export function topComparisonCandidates(groups,account){
  const seen=new Set(),result=[]
  for(const tab of rankedComparisonTabs){
    if(disabledComparisonTab(account,tab)||tab==='proof_review')continue
    const items=groups[tab]||[]
    const candidates=tab==='proof_clock'
      ? ['A','B'].flatMap(mode=>clockSections(items,mode))
          .flatMap(({list,label})=>list.map(item=>({tab,item,label})))
          .concat((groups.proof_review||[]).map(item=>({tab:'proof_review',item})))
          .sort(compareProofRank)
      : items.map(item=>({tab,item}))
    for(const candidate of candidates){
      const {item}=candidate
      if(confirmedCandidate(item))continue
      const id=item.key||item.orderNo||item.payment_id
      const key=id?JSON.stringify([item.module,item.client,id]):item
      if(seen.has(key))continue
      seen.add(key)
      result.push(candidate)
      if(result.length===3)return result
    }
  }
  return result
}

function reviewDate(item,transaction){
  const proofDay=item.proof.day
  const start=proofDay||item.start_date
  const range=!proofDay&&item.is_range
  const end=range?item.end_date:start
  if(!start||!end||end<start)return item
  const days=Math.max(0,Date.parse(start)-transaction,transaction-Date.parse(end))/86400000
  if(!Number.isFinite(days))return item
  const source=proofDay?'水单日期 '+start:range?'登记付款区间':'登记付款日期'
  const label=days?'与流水相差 '+days+' 天':range?'流水日在区间内':'与流水同日'
  return {...item,reviewDays:days,reviewDateHint:item.proof.gap==null?
    source+' · '+label+'，仅按日期排序，无法核实 5 分钟时差':''}
}

export function rankedComparisonGroups(data,at,account){
  const groups=comparisonGroups(data,account)
  const transaction=at&&Date.parse(businessDateTimeInputValue(at).slice(0,10))
  if(Number.isFinite(transaction)){
    groups.proof_review=groups.proof_review.map(item=>reviewDate(item,transaction))
      .sort((a,b)=>distance(a.reviewDays)-distance(b.reviewDays)||distance(a.proof.gap)-distance(b.proof.gap))
  }
  groups.combined_date.sort(byRule)
  groups.combined.sort((a,b)=>Number(b.method_same)-Number(a.method_same)||distance(a.created_gap)-distance(b.created_gap))
  groups.eligible.sort(byRule)
  groups.exact.sort((a,b)=>Number(b.net_exact)-Number(a.net_exact)||byRule(a,b))
  groups.near=[...groups.near].sort((a,b)=>Number(a.gap)-Number(b.gap))
  return groups
}

// 仅登记候选由第一笔付款复制而来，多笔时不能用其 ID 替用户做选择。
export function confirmedCandidate(item){
  if(item.registrations?.length)return item.registrations.every(confirmedCandidate)
  return !!item.review_status && item.review_status.split('、').every(
    status=>status==='系统已成功核对'||status==='人工已核对')
}

export function confirmedComparisons(data){
  // 同一付款可能同时出现在水单、付款登记和项目中，优先保留水单依据。
  const result=[],payments=new Set(),units=new Set()
  const registered=(data.ranked||[]).flatMap(row=>(row.registrations||[]).map(p=>({...row,...p,registrations:undefined})))
  for(const item of [...(data.proof_clock||[]),...(data.payments||[]),...registered,...(data.projects||[]),
    ...(data.exact||[]),...(data.near||[]),...(data.ranked||[]).filter(i=>!i.registrations?.length)]){
    if(!confirmedCandidate(item))continue
    if(item.payment_id ? payments.has(item.payment_id) : item.key && units.has(item.key))continue
    if(item.payment_id)payments.add(item.payment_id)
    if(item.key)units.add(item.key)
    result.push(item)
  }
  return result
}

// 仅在定位时将本笔关联的候选放回。不能把其他流水的成功状态算在本笔上。
export function currentMatchLocation(data,row){
  const target=row?.target
  if(!target||!data)return null
  const ids=[row.registered_link?.payment_id,row.registered_link?.original_payment_id].filter(Boolean)
  const same=item=>item.review_links?.some(link=>link.same===true)
  function matches(item){
    if(target.key&&item.key&&target.key!==item.key)return false
    if(same(item))return true
    if(item.payment_id&&ids.length)return ids.includes(item.payment_id)
    if(item.review_links?.some(link=>link.same===false)&&item.payment_id)return false
    return !!target.key&&item.key===target.key
  }
  const restore=item=>{
    const registrations=item.registrations?.map(restore)
    const candidate=registrations?{...item,registrations}:item
    return matches(item)?{...candidate,review_status:undefined}:candidate
  }
  const snapshot={...data}
  for(const key of ['proof_clock','payments','ranked','near','projects','exact']){
    snapshot[key]=(data[key]||[]).map(restore)
  }
  const groups=rankedComparisonGroups(snapshot,row.at||data.comparison_day,row.account)
  const recommendations=topComparisonCandidates(groups,row.account)
  const related=item=>item.registrations?.length&&ids.length
    ? item.registrations.some(matches) : matches(item)
  const rank=recommendations.findIndex(r=>related(r.item))+1
  for(const tab of rankedComparisonTabs){
    const items=groups[tab]
    const sections=tab==='proof_clock'
      ? ['A','B'].flatMap(mode=>clockSections(items,mode))
      : [{list:items}]
    for(const section of sections){
      const index=section.list.findIndex(related)
      if(index<0)continue
      const item=section.list[index]
      const mode=item.proof?.mode==='A'?'日期＋时间点':'仅时间点'
      return {item,rank,tab,title:comparisonTitles[tab],position:index+1,
        tabNumber:(hasProofTabs(data)?rankedComparisonTabs:regularTabs).indexOf(tab)+1,
        group:section.label?mode+' · '+section.label:''}
    }
  }
  return null
}

export function reviewRelation(source){
  if(source?.same===true)return '已与本笔流水核对成功'
  if(source?.same===false)return '已与其他流水核对成功'
  return '已核对，原关联流水待核实'
}

export function comparisonMatchTarget(item){
  const payment=!!(item.registration_only || item.date_status || item.payment_id)
  const paymentId=item.registration_only && item.registrations?.length
    ? (item.registrations.length===1 ? item.registrations[0].payment_id : '')
    : item.payment_id
  return {payment,paymentId:paymentId||''}
}

export function candidateBasis(row,item) {
  const basis=item.name_basis||''
  if (basis.includes('联系人')&&!basis.includes('星号位置匹配')) return basis
  if (basis.includes('星号位置匹配')) {
    const chars=Array.from((row?.payer||row?.ocr_payer_text||'').normalize('NFKC').replace(/\s/g,''))
    const hidden=chars.filter(c=>c==='*').length
    return hidden ? `${basis} · 共${chars.length}个字符，已知${chars.length-hidden}个，隐藏${hidden}个` : basis
  }
  if (['已绑定支付户名','前缀匹配','客户简称一致'].includes(basis)||item.name_score==null) return basis
  return `${basis} · 相似度 ${Number((item.name_score*100).toFixed(2))}%`
}

export function ownerHeading(row) {
  const hint=row.customer_hint
  const client=row.assigned_client||row.target?.clientName
  if (client) return (row.bound_client?'已绑定 · ':'')+client
  if (hint?.kind==='bound') return '已绑定 · '+hint.name
  if (hint?.kind==='matched') return hint.count===1 ? hint.name : `匹配到${hint.count}个客户，需指定`
  if (hint?.kind==='contact') return `含联系人匹配 · ${hint.count}个候选客户`
  if (hint?.kind==='unverified') return `户名待核实 · ${hint.count}个候选客户`
  if (hint?.kind==='masked' && hint.count) return `星号匹配 · ${hint.count}个候选客户`
  if (hint?.kind==='similar') return `近似匹配 · ${hint.count}个候选客户`
  if (!hint && row.similar?.length) return `近似匹配 · ${row.similar.length}个候选客户`
  return row.matched_client ? '' : '未匹配客户'
}

export function customerTip(row) {
  if (row.target||row.excluded) return ''
  const hint=row.customer_hint
  const best=hint ? hint.best : row.similar?.[0]
  const count=hint?.count??row.similar?.length
  return best ? `候选客户 ${best.name}（${best.percent}%）${count>1?'等 '+count+' 家':''} · 仅供人工核对` : ''
}
