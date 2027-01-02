import {businessDateTimeInputValue} from './dateTime.js'
import {validPaymentPeriod} from './paymentTiming.js'

const clean = value => String(value ?? '').normalize('NFKC').trim()
const missing = value => value == null || value === ''
function money(value) {
  const text = clean(value).replace(/^[+−-]\s*/, '')
  if (!/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2}0*)?$/.test(text)) return
  const n = Number(text.replaceAll(',', ''))
  if (n > 0 && n < 1e12) return Math.round(n*100)
}
function currency(value) {
  const text=clean(value).toUpperCase()
  return new Map([['人民币','CNY'],['人民币元','CNY'],['元','CNY'],['RMB','CNY'],['美元','USD'],['欧元','EUR'],['港币','HKD'],['日元','JPY']]).get(text)
    || (/^[A-Z]{3}$/.test(text) ? text : '')
}
function normalizePeriod(value) {
  const text=clean(value)
  return text.replace(/(上午|早上|凌晨|下午|中午|晚上|[ap]\.?\s*m\.?)?\s*(\d{1,2})(:\d{2}(?::\d{2}(?:\.\d+)?)?)\s*(上午|早上|凌晨|下午|中午|晚上|[ap]\.?\s*m\.?)?$/i,
    (original,before,hour,rest,after)=>{
      if ((!before && !after) || (before && after) || +hour<1 || +hour>12) return original
      const period=before||after
      const pm=/^(p|下午|中午)/i.test(period) || (period==='晚上' && +hour!==12)
      return (original.startsWith(' ')?' ':'')+String(+hour%12+(pm?12:0)).padStart(2,'0')+rest
    })
}
function clockOnly(value) {
  const match=/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(clean(value))
  if (!match || +match[1]>23 || +match[2]>59 || +match[3]>59) return {}
  return {time:match[1].padStart(2,'0')+':'+match[2]+':'+(match[3]||'00')}
}
function stamp(day, clock, timestamp) {
  clock=normalizePeriod(clock)
  timestamp=normalizePeriod(timestamp)
  const raw=clean(timestamp || day).replace(/^(\d{4})[年/.](\d{1,2})[月/.](\d{1,2})日?/,'$1-$2-$3').trim()
  const parts=/^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ](.+))?$/.exec(raw)
  if (!parts) return clockOnly(clock || timestamp)
  const date=[parts[1],parts[2].padStart(2,'0'),parts[3].padStart(2,'0')].join('-')
  if (!validPaymentPeriod({date})) return clockOnly(clock)
  const t=/^(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?$/.exec(parts[4]||clean(clock))
  if (!t) return {date}
  const time=t[1].padStart(2,'0')+':'+t[2]+':'+(t[3]||'00')
  if (!validPaymentPeriod({date,time})) return {date}
  if (!t[4]) return {date,time}
  const [localDay,localTime]=businessDateTimeInputValue(date+'T'+time+t[4]).split(' ')
  return {date:localDay,time:localTime}
}

function sameReceiver(left,right) {
  const a=Array.from(clean(left)), b=Array.from(clean(right))
  // 一个星号只占一位，至少有一位可实际核对。
  return a.length===b.length && a.some((c,i)=>c!=='*' && b[i]!=='*')
    && a.every((c,i)=>c==='*' || b[i]==='*' || c===b[i])
}

// 客户分次付款仅合计各张已确认的金额，日期、账户各自一致时才能共用。
export function customerProofSuggestion(documents,accounts,label,selected=''){
  if(!(documents?.length>1))return proofSuggestion(documents,accounts,label,selected)
  const parts=documents.map(doc=>proofSuggestion([doc],accounts,label,selected))
  const common=key=>parts.every(p=>p[key]===parts[0][key])?parts[0][key]:undefined
  const warnings=[...new Set(parts.flatMap(p=>p.warnings))]
  if(!common('code')||!parts.every(p=>p.cents)){
    return {warnings:[...warnings,'多张客户水单的金额或币种未确定，请核实后填写']}
  }
  const cents=parts.reduce((sum,p)=>sum+p.cents,0)
  if(!common('account'))warnings.push('多张水单未识别到统一收款账户，请核实')
  if(!common('date'))warnings.push('多张水单日期不同或缺失，请核实付款日期或区间')
  return {warnings,cents,code:common('code'),date:common('date'),time:common('date')?common('time'):undefined,
    account:common('account'),count:parts.length}
}

export function proofSuggestion(documents, accounts, label, selected='') {
  const warnings=[]
  if (!documents?.length) return {warnings}
  const rows=documents[0]?.transactions
  if (documents.length!==1 || rows?.length>1)
    return {warnings:[label+'有多张截图或多笔交易，请人工核实并填写']}
  if (!rows?.length) return {warnings:[label+'尚无可用交易，请核实原图']}
  const row=rows[0]
  const field=key=>{
    const value=key.split('.').reduce((v,k)=>v?.[k],row)
    if (/\[UNK\]|•|X{3,}/i.test(value||'')) return ''
    if (!key.startsWith('payee.') && /[*＊]/.test(value||'')) return ''
    return clean(value)
  }
  const usePayer=!missing(row.payer?.amount)
  const cents=money(field(usePayer?'payer.amount':'transaction_amount'))
  const code=currency(field(usePayer&&row.payer.currency?'payer.currency':'currency'))
  const {date,time:transactionTime}=stamp(field('transaction_date'),field('transaction_time'),field('timestamp'))
  const time=transactionTime || (!row.transaction_time && !row.timestamp
    ? clockOnly(normalizePeriod(documents[0].screen_time)).time : undefined)
  const receiverName=field('payee.account_name')
  const channel=clean(documents[0].bank_name || documents[0].document_type)
  const alipayName='公司(赵震锋)支付宝'
  const alipay=receiverName.replace(/\s+/g,'')==='赵震锋'
    && [field('payee.bank_name') || channel,documents[0].document_type].some(v=>/支付宝|alipay/i.test(v))
    && (!row.payee?.bank_name || /支付宝|alipay/i.test(field('payee.bank_name')))
  const shopWechat=receiverName.replace(/\s+/g,'')==='广州信实翻译服务有限公司'
    && field('payee.bank_name').replace(/\s+/g,'')==='财付通支付科技有限公司'
  const luluAlias=receiverName==='琴姐' || /^Vicky\s+Lu(?:\s*\(\s*\*\*锋\s*\))?$/.test(receiverName)
  const payee=[field('payee.account_number'),receiverName].filter(Boolean)
  const matches=name=>payee.some(value=>sameReceiver(value,name))
    || (alipay && clean(name)===alipayName)
    || (luluAlias && clean(name)==='LULU微信')
    || (shopWechat && clean(name)==='店铺公司微信')
  const hits=accounts.filter(matches)
  const account=hits.length===1 ? hits[0] : selected && matches(selected) ? selected : ''
  const payer=field('payer.account_number') || accounts.find(name=>clean(name)===field('payer.account_name'))
  if (!cents||!code) warnings.push(label+'金额或币种不明确，请核实')
  if (!time) warnings.push(label+(date?'时间点':'日期和时间')+'未确定，请核实')
  if (!account) warnings.push(label+'收款账户未唯一匹配，请核实'+(payee.length?'（'+payee.join(' / ')+'）':''))
  return {warnings,cents,code,date,time,account,payer,screenOnly:!!time&&!transactionTime}
}

export function proofPatch({timing={},method,amount,code,customer,manager,source,modern}) {
  const warnings=[...customer.warnings,...manager.warnings]
  const next={...timing}
  if (timing.transfer) next.transfer={...timing.transfer}
  const patch={},changes=[]
  const assign=(side,obj,key,value,label)=>{
    if (missing(value)) return
    if (missing(obj[key])) {
      if (side===source) obj[key]=value
    } else if (key==='method' ? !sameReceiver(obj[key],value) : clean(obj[key])!==clean(value)) {
      if(side===source){
        changes.push({kind:key==='method'?'account':key==='payer_account'?'payer':key,label,before:obj[key],after:value})
        obj[key]=value
      }else warnings.push(label+'与截图不一致，截图为 '+value)
    }
  }
  const period=(side,obj,info,label)=>{
    if (!info.date && !info.time) return
    if (obj.start||obj.end) {
      if (!info.date) {
        warnings.push(label+'截图只有时间 '+info.time+'，请核实付款区间')
        return
      }
      if (!obj.start||!obj.end||info.date<obj.start||info.date>obj.end) warnings.push(label+'截图日期 '+info.date+' 与已填区间不符')
      return
    }
    assign(side,obj,'date',info.date,label+'日期')
    if ((!info.screenOnly||!obj.time) && (!info.date || obj.date===info.date) && !(obj.time?.length===5 && obj.time+':00'===info.time))
      assign(side,obj,'time',info.time,label+'时间')
  }
  const values={method,amount}
  period('customer',modern?next.transfer:next,customer,'客户付款')
  assign('customer',modern?next.transfer:values,'method',customer.account,'客户付款收款账户')
  if (customer.cents) {
    if (customer.code && customer.code!==code) warnings.push('客户截图币种 '+customer.code+' 与付款币种 '+code+' 不一致，请核实')
    else if (source==='customer' && (missing(amount)||Math.round(Number(amount)*100)!==customer.cents)){
      values.amount=customer.cents/100
      if(!missing(amount))changes.push({kind:'amount',label:'实际付款金额',before:amount,after:values.amount})
    }
    else if (!missing(amount) && Math.round(Number(amount)*100)!==customer.cents)
      warnings.push('实际金额与客户截图不一致，截图为 '+(customer.cents/100).toFixed(2)+' '+code)
  }
  if (modern) {
    period('manager',next,manager,'负责人付款')
    assign('manager',values,'method',manager.account,'中转后支付接受账号')
    if (manager.payer?.length<=255) assign('manager',next.transfer,'payer_account',manager.payer,'负责人付款账户')
    else if (manager.cents || manager.date || manager.account) warnings.push('负责人付款账户不明确，请核实')
  }
  if (manager.cents && customer.cents) {
    if (!manager.code || manager.code!==customer.code) warnings.push('两张截图币种不同或不明确，请人工核实')
    else if (manager.cents!==customer.cents)
      warnings.push('客户支付与中转后支付相差 '+(Math.abs(manager.cents-customer.cents)/100).toFixed(2)+' '+manager.code+'，请人工核实')
  }
  if (values.amount!==amount) patch.amount=values.amount
  if (values.method!==method) patch.method=values.method
  if (JSON.stringify(next)!==JSON.stringify(timing)) patch.timing=next
  return {patch,warnings,changes}
}

export function paymentField(source,kind,modern){
  if(kind==='amount')return ['amount']
  if(kind==='account')return modern&&source==='customer'?['timing','transfer','method']:['method']
  if(kind==='payer')return ['timing','transfer','payer_account']
  return modern&&source==='customer'?['timing','transfer',kind]:['timing',kind]
}

export function restorePaymentField(current,change,modern){
  const path=paymentField(change.source,change.kind,modern)
  if(path.reduce((v,k)=>v?.[k],current)!==change.after)return
  const patch={}
  let target=patch,original=current
  for(const key of path.slice(0,-1)){
    original=original[key]
    target=target[key]={...original}
  }
  target[path.at(-1)]=change.before
  return patch
}
