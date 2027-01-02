import {partialTransactionTime} from './incomingOcr.js'
import {comparisonTabCounts,comparisonTitles,rankedComparisonTabs,disabledComparisonTab} from './incomingComparisonGroups.js'
import { icbc, shop, automaticAccounts, accountsWithoutPayerName } from './incomingAccounts.js'
import { recognitionIssue } from './incomingHistory.js'

const hasPayerLabel = text => /^客户名[：:]/.test(text)

// 核对记录可能来自历史批次。付款登记和人工选单中的客户不能证明原图户名命中。
export function incomingPayerSummary(row) {
  const first = Array.isArray(row.match_details) ? row.match_details[0] : null
  if (typeof first === 'string' && hasPayerLabel(first.trim())) return first.trim()
  if (row.payer_review) return '客户名：识别待核实'
  if (row.sub_client_review) return '客户名：二级子客户待核实'
  if (row.mask_priority) return '客户名：星号遮挡待核实'
  if (!row.payer?.trim()) return [icbc, shop].includes(row.account) ? '客户名：未提供' : '客户名：未识别'
  if (row.reason?.includes('同名客户')) return '客户名：同名待核实'
  if (row.similar?.length) return '客户名：近似待核实'
  if (row.amount_only || row.reason?.includes('系统中无法查到该客户')) return '客户名：未匹配'
  if (row.registered_link || row.reviewer || row.match_origin === 'manual' || row.match_name ||
      row.removed_target || row.excluded || row.manual_input) return '客户名：无核对记录'
  if (row.matched_client || row.no_projects) return '客户名：已匹配'
  return row.matched_client === false ? '客户名：未匹配' : '客户名：无核对记录'
}

// 老批次把付款方式缺失、币种不符合并成同一句。没有核对步骤时不推断具体原因。
export function incomingReason(row) {
  const reason = row.reason || ''
  if(reason==='店铺公司微信交易时间缺失、无效或晚于当前时间，需人工核实'&&!row.at){
    return '店铺公司微信交易时间未通过校验，请对照原图核实日期和时分秒'
  }
  const legacy = /^未找到(.+) (USD|EUR|CNY) 付款登记$/.exec(reason)
  if (!legacy) return reason
  const [, method, code] = legacy
  const currency = {USD:'美元', EUR:'欧元', CNY:'人民币'}[code]
  const mismatch = Array.isArray(row.match_details) && row.match_details.some(line =>
    typeof line === 'string' && line.includes('币种均与进账币种'))
  const finding = mismatch ? '找到了该付款方式的实收登记，但币种均与本笔进账不符' : '未找到同时符合该付款方式和币种的可核对实收登记'
  return `本笔进账对应「${method}」，币种为${currency}（${code}）。${finding}。请到项目「价格与付款」核实实收登记的付款方式和币种。`
}

// 展开时保留原有红色提示，同一说明只显示一次。
export function incomingMatchWarnings(row) {
  const issue = recognitionIssue(row)
  if (row.display_update && Object.hasOwn(row.display_update,'recognition_issue') && row.reason)
    return ['原核对提示（未改状态）· '+row.reason,row.difference_reason].filter(Boolean)
  return [...new Set([issue === row.reason ? '' : issue, incomingReason(row), row.difference_reason]
    .filter(value => value && value !== '已系统自动匹配但存疑'))]
}

export function incomingMatchSteps(row) {
  if (!Array.isArray(row.match_details)) return []
  const hidden = new Set([incomingPayerSummary(row), row.reason, ...incomingMatchWarnings(row)])
  const steps = row.match_details.filter(line => typeof line === 'string').map(line => line.trim())
  const hint = row.customer_hint
  if (hint) {
    for (const line of steps) if (line.startsWith('近似户名：')) hidden.add(line)
    if (hint.kind==='similar') steps.push(`近似户名：相似度达到 50% 的候选客户共 ${hint.count} 家，仅供人工核对`)
  }
  return [...new Set(steps.filter(line => line && !hidden.has(line)))]
}

import { accountChecks } from './incomingAccountChecks.js'

function dateSummary(report, add) {
  const { dates, receivables, registrations } = report
  if (!receivables && !registrations) {
    add('日期','未找到同币种同额应收或付款登记，没有可比对的日期')
    return
  }
  if (receivables) {
    const late = receivables - dates.eligible - dates.missing_unit
    add('日期',`跨客户同额应收 ${receivables} 个，${dates.eligible} 个符合来单及建单日期要求（最晚 ${dates.cutoff}，交易后首个工作日）`,false,report.rank_counts?'project_dates':'eligible')
    if (late) add('日期',`${late} 个结算单元的来单或建单日期晚于截止日`,true,'late')
    if (dates.missing_unit) add('日期',`${dates.missing_unit} 个结算单元的日期缺失或无效`,true,'missing_unit')
  } else add('日期','没有同额未结清应收可比对项目日期')
  if (!registrations) return add('日期','没有同额人工付款登记可比对付款日期')
  add('日期',`跨客户、跨账户同额付款登记 ${registrations} 条，同日 ${dates.same_day} 条，落在付款区间内 ${dates.in_range} 条`,false,'payment_dates')
  if (dates.within_five) add('日期',`${dates.within_five} 条付款日期相差 1 至 5 个自然日`,false,'within_five')
  if (dates.overdue) add('日期',`${dates.overdue} 条付款日期相差超过 5 个自然日`,true,'overdue')
  if (dates.outside_range) add('日期',`${dates.outside_range} 条不在登记的付款区间内`,true,'outside_range')
  if (dates.missing) add('日期',`${dates.missing} 条付款登记日期缺失或无效`,true,'missing')
}

// 只归类实际核对过程，不能用当前规则倒推旧流水已经执行了哪些检查。
export function incomingBreakdown(row, transactionTime = '', data = null) {
  const names = incomingPayerSummary(row).replace(/^客户名[：:]/,'')
  const groups = new Map([['金额',[]],['客户名',[{text:names}]],['日期',[]]])
  const add = (label,text,warning=false,detail) => {
    if (!groups.has(label)) groups.set(label,[])
    const items = groups.get(label)
    if (!items.some(i=>i.text===text)) items.push(detail?{text,warning,detail}:{text,warning})
  }
  const warnings = incomingMatchWarnings(row)
  const report = data?.report || row.amount_comparison
  const ranked = Array.isArray(data?.ranked) || (!!report && (report.rank_counts || automaticAccounts.includes(row.account)))
  if (ranked) {
    const restricted=row.comparison_restricted&&!Array.isArray(data?.ranked)
    const counts=restricted?{}:comparisonTabCounts(report,data,row.account)
    const noName=accountsWithoutPayerName.includes(row.account)
    const link=(label,key)=>{
      const disabled=disabledComparisonTab(row.account,key)
      const count=disabled?0:counts[key]
      const text=comparisonTitles[key]+(count==null?' · 查看明细':' '+count)
      if(!groups.has(label))groups.set(label,[])
      groups.get(label).push({text,detail:key,disabled,matched:key!=='near'&&count>0,near:key==='near'&&count>0})
    }
    add('金额',(report.currency||row.currency||'CNY')+' '+(report.amount||row.amount)+(row.amount?'':'（原图识别值，待核实）'))
    link('金额','exact')
    link('金额','near')
    add('金额','同额应收和付款登记按结算单元合并去重，已排除“同额＋日期”中的单元。')
    if(!restricted && !data && !report.rank_counts){
      // 旧记录尚未打开明细时，原始条数不能用作去重后的页签数量。
      const {receivables,registrations,near,closest,currency,gap}=report
      if(receivables||registrations){
        if(receivables)groups.get('金额').push({text:'历史原始统计 · 未结清同额应收 '+receivables+' 个',matched:true})
        if(registrations)groups.get('金额').push({text:'历史原始统计 · 同额付款登记 '+registrations+' 条',matched:true})
      }else add('金额','已核对，未找到同额应收或付款登记')
      if(near&&closest)groups.get('金额').push({text:`最近 ${currency} ${closest}，相差 ${gap}`,near:true})
      if(report.dates)dateSummary(report,(label,text,warning)=>add(label,'历史日期统计 · '+text,warning))
    }
    if(!noName)link('客户名','projects')
    if(!noName)link('日期','combined_date')
    link('日期','eligible')
    for(const key of rankedComparisonTabs)if(!key.startsWith('proof_')||counts[key]>0)link('交叉匹配',key)
  } else if (report) {
    if (report.dates) dateSummary(report,add)
    const { currency, amount, receivables, registrations, near, closest, gap } = report
    const items = groups.get('金额')
    items.push({text:currency+' '+amount+(row.amount?'':'（原图识别值，待核实）')})
    add('金额','跨四类项目，仅比同币种金额，不限客户名、日期及收款账户')
    if (receivables || registrations) {
      items.push({text:'同额应收（未结清） '+receivables+' 个结算单元', detail:'exact', matched:receivables>0})
      items.push({text:'同额人工付款登记 '+registrations+' 条', detail:'payments', matched:registrations>0})
      if (report.net_count!=null && receivables) add('金额',`其中实际待收同额 ${report.net_count} 个`,false,'net')
    } else add('金额','已核对，未找到同额应收或付款登记')
    if (near) items.push({text:`近似金额取最近 ${near} 个结算单元，最近 ${currency} ${closest}，相差 ${gap}`, near:true,detail:'near'})
    else add('金额','没有其他可比较的未结清单元')
    if(report.payer_count!=null){
      add('交叉匹配',`客户名符合 ${report.payer_count} 个客户`,false,'projects')
      add('交叉匹配',`金额符合 ${report.receivables} 个结算单元`,false,'exact')
      add('交叉匹配',`客户名和金额同时符合 ${report.combined} 个`,!report.combined,'combined')
      if(report.combined_date!=null) add('交叉匹配',`客户名、金额和日期同时符合 ${report.combined_date} 个`,!report.combined_date,'combined_date')
    }
  }
  const lines = [...incomingMatchSteps(row),...warnings]
  const evidence = [names,...lines].join('\n')
  for (const line of lines) {
    if (report && /^未继续核对应收和付款登记$|^流水信息不完整，未继续核对/.test(line)) {
      add('核对说明','比对结果仅供参考，未自动关联或入账')
      continue
    }
    const warning = warnings.includes(line) || line.includes('金额一致，客户名称未匹配')
    const count = /^付款登记：(.+) 共 (\d+) 条，其中同额 (\d+) 条/.exec(line)
    if (count) {
      add('金额',(report?'按收款方式和日期范围筛选后，':'')+'付款登记同额 '+count[3]+' 条')
      add('付款登记',count[1]+' 共 '+count[2]+' 条')
      continue
    }
    const label = /未找到长度及可见字符|未取得对方户名|微信户名不完整|流水未提供可核对的对方户名/.test(line) ? '客户名'
      : /^(付款计划|分期计划)/.test(line) ? '付款计划'
      : /^(交易时间：|交易日|原登记付款日期|同额登记中)|日期缺失|日期无效|交易时间未通过|超出付款区间|付款日期相差|相差超过5个自然日|交易时间缺失|日期待核实/.test(line) ? '日期'
      : /付款方式|币种均与|可核对实收登记只有/.test(line) ? '付款登记'
      : /核对应收金额|未核对应收|同额|金额|整百|相差 .*元/.test(line) ? '金额'
      : /户名|客户名|全称|个客户档案|子客户|母客户|星号/.test(line) ? '客户名'
      : /币种|外币/.test(line) ? '币种'
      : /付款计划|期次/.test(line) ? '付款计划'
      : /付款登记|已关联|付款方式/.test(line) ? '付款登记'
      : /结算单元|项目/.test(line) ? '结算单元' : '核对说明'
    add(label,line.replace(/^(金额|交易时间|客户名|付款登记|付款计划|结算单元)：/, (prefix,key) =>
      key===label || key==='交易时间' && label==='日期' ? '' : prefix),warning)
  }
  if (row.account===icbc && (row.icbc_detail_amount || row.icbc_transaction_amount))
    add('金额','收支详情 '+(row.icbc_detail_amount||'待核实')+'，交易金额 '+(row.icbc_transaction_amount||'待核实'))
  if (row.account===shop && (row.shop_payment_amount || row.shop_actual_amount) && !evidence.includes('用户实付金额 '+row.shop_actual_amount))
    add('金额','支付金额 '+(row.shop_payment_amount||'待核实')+'，用户实付金额 '+(row.shop_actual_amount||'未提供'))
  const amount = [row.currency,row.amount||row.display_update?.ocr_income].filter(v=>v!=null&&v!=='').join(' ')
  if (row.registered_link?.start_date) {
    const {start_date,end_date} = row.registered_link
    add('日期','付款登记 '+start_date+(end_date && start_date!==end_date?' 至 '+end_date:''))
  }
  const skipped = /未重复核对|未继续核对|未再次核对/.test(evidence)
  if (!groups.get('金额').length) add('金额', !row.amount ? '待核实原图金额'
    : skipped ? '本次未继续比对' : row.registered_link ? '已关联原付款登记' : '这条记录未保存金额比对明细')
  if (!report && row.amount && !groups.get('金额').some(i=>i.text.includes(amount)))
    groups.get('金额').unshift({text:amount})
  const partial=partialTransactionTime(row,data)
  if(partial)groups.get('日期').unshift({text:partial})
  if (!groups.get('日期').length) add('日期', !row.at ? '未取得有效交易日期，无法比对'
    : !row.amount && !report ? '未取得可核对的金额，无法筛选同额记录比对日期'
    : skipped ? '本次未继续比对' : /同额 0 条|没有同金额的付款登记/.test(evidence)
      ? '无同额付款登记可比对日期' : '已识别交易日期，这条记录未保存日期比对明细')
  if (transactionTime) groups.get('日期').unshift({text:transactionTime})
  if (!ranked && report && !accountsWithoutPayerName.includes(row.account) && (row.mask_priority || row.masked_payer || row.payer?.includes('*'))) {
    const group=groups.get('客户名')
    const item=group.find(i=>i.text.includes('可见字符'))||group[0]
    item.detail='projects'
  }
  const checks = accountChecks(row.account,evidence)
  return {sections:Array.from(groups,([label,items])=>({label,items,other:checks[label]||[]}))}
}
