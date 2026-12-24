import { bocAccounts, cmbAccounts } from './incomingAccounts.js'

// 各账户的原图字段及核对路径。这里只说明规则，不改变核对结果。
const gf = {amount:'广发网银收入列（排除支出与余额）',payer:'对方户名列',date:'交易时间列'}
const boc = method => ({method,amount:'收入金额下方的原币金额',payer:'对方名称右侧',date:'交易时间右侧，不取记账时间',boc:true})
const cmb = method => ({method,amount:'客户名右侧的人民币收入',payer:'人民币符号右侧的客户名',date:'客户名上方的月日及流水所属年份',cmb:true})
const profiles = {
  gz_gf:gf, sh_gf:gf,
  sz_pa_web:{amount:'平安网银收入列（排除支出与账户余额）',payer:'对方账号/户名列中的户名',date:'交易时间列的日期和时分秒'},
  sz_pa_mobile:{amount:'钱袋图标所在行右侧的进账',payer:'钱袋图标右侧户名，不取下一行账号尾号',date:'尾号下方的交易时间及查询区间年份'},
  zzf_icbc:{method:'赵震锋工行',registrationOnly:true,amount:'收支详情与交易金额',date:'交易时间右侧'},
  zzf_boc:boc(bocAccounts.zzf_boc), ljq_boc:boc(bocAccounts.ljq_boc),
  zzf_cmb:cmb(cmbAccounts.zzf_cmb), ljq_cmb:cmb(cmbAccounts.ljq_cmb),
  zzf_abc:{method:'赵震锋农行',amount:'交易金额右侧的人民币收入',payer:'对方户名右侧',date:'交易时间右侧'},
  alipay:{method:'公司（赵震锋）支付宝',amount:'“来自”所在行右侧的收入，不取余额',payer:'“来自”后的名称',date:'收款人信息下一行的日期时间',masked:true},
  lulu:{method:'LULU微信',amount:'客户名右侧的单笔收款，不取当日累计',payer:'时间上方的客户名',date:'按月日和时分秒组合，1–2 月读取 11–12 月流水时取上一年',masked:true},
  shop:{method:'店铺公司微信',registrationOnly:true,amount:'支付金额下一行的人民币金额',date:'交易时间右侧'},
}

export function accountChecks(account, evidence) {
  const p=profiles[account]
  const checks={金额:[],客户名:[],日期:[]}
  if(!p)return checks
  const add=(label,text,seen)=>{if(!seen?.test(evidence))checks[label].push(text)}
  const money=(text,seen)=>add('金额',text,seen)
  const name=(text,seen)=>add('客户名',text,seen)
  const date=(text,seen)=>add('日期',text,seen)
  money('取值位置 · '+p.amount)
  date('取值位置 · '+p.date)
  date('交易日期缺失或无效，需核对原图',/交易时间未通过|交易时间缺失|交易日期无效/)
  if (!p.registrationOnly) name('客户简称一致，仅供人工核对',/客户的简称一致|简称匹配/)
  if (p.registrationOnly) {
    name('本账户按付款登记核对，不按户名直接登记应收',/按付款登记核对/)
    name('原图未提供付款方户名',/未提供/)
    name('付款登记所属客户与原图户名不一致，需核实',/付款登记所属客户与户名/)
  } else {
    name('取值位置 · '+p.payer)
    name('客户全称完全一致',/^全称匹配|^全称命中/m)
    name('英文全称完全一致',/英文全称匹配/)
    name('前 8 个汉字一致',/前 8 个汉字/)
    name('前 12 个英文字母一致',/前 12 个英文字母/)
    name('命中母客户',/匹配.*母客户/)
    name('命中一级子客户，可按原规则核对',/匹配.*一级子客户/)
    name('命中二级子客户，需人工确认',/二级子客户/)
    name('命中多家客户，需人工确认',/无法唯一确定|同名客户/)
    name('仅近似匹配，需人工确认',/近似户名|近似待核实/)
    name('户名未识别或复读不一致',/未提供|未识别|复读结果不一致/)
    name('未匹配到客户',/^未匹配|均未命中/m)
    if(p.masked){
      name('星号遮挡，名称等长且可见字符位置一致，需人工确认',/星号户名的可见字符和位置与/)
      name('星号遮挡，未找到等长且可见字符位置一致的客户',/未找到长度及可见字符位置一致/)
    }
    date('来单时间在交易前或交易当天',/来单时间在交易前/)
    date('交易后至首个工作日的来单也参与核对，含中间周末',/首个工作日/)
    date('没有符合时间条件的结算单元',/没有符合时间条件|，0 个符合时间条件/)
    money('客户无项目或没有可核对应收',/没有可查项目|没有可核对的结算单元|无结算单元可核对/)
    money('有效对账单最终金额一致',/匹配有效对账单最终金额/)
    money('项目计费金额合计一致',/匹配项目计费金额合计/)
    money('单项目计费金额一致，合并单据按实际收款登记',/匹配项目计费金额(?!合计)/)
    money('无对账单时，结算单元应收合计一致（含特殊结算）',/匹配结算单元应收合计/)
    money('待收差额一致',/匹配.*已收差额|匹配待收差额/)
    money('仅折前或调整后总价减已收的差额相同，与有效应收不符时需核实',/折前|调整后/)
    money('付款计划中唯一定金、进度款或尾款金额一致',/匹配.*付款计划/)
    money('同额多期或多单，需人工核实',/同额多期|同额多单/)
    money('已收定金后收到全款，可能需退定金',/退定金/)
    money('已有进度款后又收到全额，转人工核实',/已收进度款/)
    money('结算单元已付全款，防止重复入账',/已付全款/)
    money('应收金额未匹配',/未匹配.*应收|未找到同币种同额应收/)
    if(!p.method) money('仅金额一致而户名未匹配，需人工确认',/跨四类项目核对应收|仅金额匹配|金额一致，客户名称/)
  }
  if(p.method){
    money('付款方式 · '+p.method)
    money('该付款方式没有可核对登记',/未找到付款方式|未找到同时符合/)
    money('付款登记币种与进账不一致',/币种均与|币种不符/)
    money('付款登记无同额记录',/同额 0 条|没有同金额/)
    money('付款登记仅一条同额',/其中同额 1 条/)
    money('多条同额登记，需结合其他条件确定',/其中同额 (?:[2-9]|\d{2,}) 条/)
    money('整百金额不自动关联付款登记',/整百/)
    money('原付款已关联其他流水，不重复入账',/已关联其他流水/)
    date('登记日期缺失或无效',/登记付款日期缺失|登记日期缺失/)
    date('交易日与登记日期相差不超过 5 个自然日',/相差 [0-5] 个自然日/)
    date('交易日与登记日期相差超过 5 个自然日',/相差超过5个自然日|相差 (?:[6-9]|\d{2,}) 个自然日/)
    date('交易日在登记付款区间内',/交易日在付款区间内/)
    date('交易日在登记付款区间外',/超出付款区间|不在付款区间/)
  }
  if(p.boc) money('人民币、美元、欧元按原币分别核对，不跨币种匹配')
  if(p.cmb) money('美元、欧元按公司汇率折算人民币，仅供人工关联，保留原币实收',/外币折算|折算人民币/)
  if(account==='zzf_icbc'){
    money('收支详情和交易金额一致',/收支详情与交易金额一致/)
    money('两处金额缺失或不一致，需人工核实',/收支详情.*不一致/)
  }
  if(account==='shop'){
    money('支付金额与用户实付一致',/支付金额与用户实付金额一致/)
    money('差额不足 1 元，按支付金额核对并提示差额',/相差 .*按支付金额核对/)
    money('差额至少 1 元，需人工核实',/相差至少 1 元/)
    money('只取得支付金额，未提供用户实付',/未提供用户实付金额/)
  }
  if(account==='lulu'){
    date('同一笔同额登记的单日付款日期完全相同',/付款日期相同/)
    name('户名与付款登记客户全称相同',/对方户名与客户全称相同/)
    name('中转付款户名包含完整操作账号',/连续完整包含操作账号/)
    money('同额且备注中的订单号完全一致',/备注中订单号完全一致/)
  }
  money('重复流水，保留原付款',/重复流水|未重复入账|未重复匹配/)
  return checks
}
