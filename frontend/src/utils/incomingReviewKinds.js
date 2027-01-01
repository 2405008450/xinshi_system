export const reviewHints={
  '星号户名待确认':'户名含星号，可见字符与客户名称一致。请对照付款凭证核实完整户名及订单。',
  '已有付款登记待核实':'请点击人工匹配中的“查已有付款登记”，核实账户、日期、金额和订单。若同时存在同额应收，请确认归属后再操作，避免重复登记。',
  '同金额多个结算单元':'同一笔金额对应多个应收项目。例如到账 1,000 元，两张对账单各待收 1,000 元。请查付款附言、订单号和账期，核对系统已选项目，避免重复登记。',
  '仅金额匹配':'付款户名未能确认客户，但存在同额应收。例如个人代公司支付 2,380 元。请向客户核实代付关系和订单号，不能仅凭金额相同确认归属。',
  '近似匹配':'LULU微信如金额相同但日期仅接近、操作账号被空格隔开，或订单号相同但金额不同，请对照转款截图核实，系统不会自动关联。其他情形如户名或候选项目相近，仍需核实。例如“天华科技”和“大华科技”仅一字之差。请核对正式全称、付款账号及订单，避免记到相似客户名下。',
  '已匹配但存在疑点':'系统已有匹配或付款关联，但仍需确认。例如同日期、同金额的个人进账关联了一条付款登记。请核对当前关联、付款人和凭证，勿重复登记。原付款登记正确时点击「确认关联」并填写依据。需要改选同一客户的其他实收登记时，点击「人工匹配和调整」。若客户归属有误，请联系行政与财务部。',
  '客户简称匹配':'付款户名与客户简称一致。即使金额、日期均符合，也需核实客户全称和结算单元后人工确认，不自动入账。',
  '二级子客户':'付款户名命中二级子客户。例如集团下属分公司的项目部付款。请核实母客户、分公司、项目部与实际结算主体，确认订单归属后再匹配。',
  '已有进度款':'项目已收过部分款项，本次到账却等于整笔应收。例如应收 5,000 元，已收 2,000 元，又到账 5,000 元。请核查前款、剩余应收及是否重复付款，注明处理依据。',
  '户名识别不一致':'多次识别的付款户名不同。例如同一张截图先识别为“天华”，后识别为“大华”。系统通过铃铛通知赵震锋对照原图核实户名，暂不按该户名分派给客户主负责人。',
  '收入或金额存疑':'收支方向、金额或付款阶段需要确认。例如收入和支出两列都有金额。请先向行政与财务部核实银行原图、正负号、币种和实际到账金额，未确认前请勿入账。',
  '整百金额':'例如到账 300 元、1,200 元，容易与其他同额付款混淆。系统不会仅凭整百金额自动关联实收。请核对付款人、收款账户、币种、日期及订单。已有付款登记时请关联原记录，未登记时请核实待收项目后再匹配。',
  '个人账户未匹配':'系统尚未确定这笔进账对应哪个项目。付款登记指项目「价格与付款」中已登记的实收款，包括定金、进度款、尾款和全款。未找到登记不代表客户未付款。请核实付款人、付款方式、币种、实收金额和付款日期。例如美元进账登记成了人民币，系统就无法自动关联。确认项目后点击「人工匹配」，已有实收请关联原登记，避免重复入账。',
  '再次提取结果冲突':'同一张截图重新识别后与原核对记录不一致。例如原已匹配 7,048.67 元，本次识别为 7,848.67 元。请行政与财务部点击“查看冲突对比”，核实原图后处理，不重复入账。'
}
export const assignmentHints={
  ...reviewHints,
  '未匹配结算单元':'结算单元指独立收款的单个订单、合并订单或对账单。已找到客户和项目，但无法确定本笔归属。例如待收 3,000 元，实际只付 1,000 元。请核实订单、账期、付款阶段与差额，确认后人工匹配并填写说明。',
  '客户无项目':'请先核实项目的客户归属。请到「客户管理 → 财务信息」查看笔译、口译、标注和招聘四类项目。有记录时请查找应收或待收金额与本笔进账相近的客户和项目，仍无法确认请联系赵震锋。四类项目均无记录时，可能是 2026 年 9 月 1 日以前（不含当天）的项目。请在原财务总表（Excel）核实并登记，确认后选择“新系统以前的项目”并填写说明。'
}
export function reviewKind(row,amountCount=0){
  if(row.recheck_conflict)return '再次提取结果冲突'
  if(row.payer_review)return '户名识别不一致'
  if(row.short_name_review)return '客户简称匹配'
  if(amountCount&&(!row.review_kind||row.review_kind==='未匹配客户'))return '仅金额匹配'
  return row.review_kind||row.match_status
}


export const registrationState='人工登记后系统核对'
export const linkedPending='系统已关联，待人工确认'
export const recommendedPending='系统已推荐，待人工确认'
export const selectionPending='需人工选择匹配'
export const manualStates=[linkedPending,recommendedPending,selectionPending]
export const reviewActions={
  '系统已成功核对':'无需操作',
  '系统已成功核对（可能需退定金）':'核实退款',
  '人工已核对':'无需操作',
  [linkedPending]:'确认已有付款关联',
  [recommendedPending]:'确认推荐的结算单元',
  [selectionPending]:'从候选中选择',
  '未匹配客户':'确定客户',
  '客户无项目':'核实项目的客户归属',
  '未匹配结算单元':'查找对应项目',
  '识别异常，待核实':'修正流水信息'
}
// 保留后台原始状态和存档，用实际关联区分确认与选择，不能用候选排序推断推荐。
export function reviewDisplayStatus(row,status){
  if(!['需人工核对','已系统自动匹配但存疑','仅金额匹配'].includes(status))return status
  if(row.target)return row.registered_link?linkedPending:recommendedPending
  if(row.proof_recommended)return recommendedPending
  if(row.payer_review||row.recheck_conflict||row.possible_income||row.unverified_amount||['户名识别不一致','再次提取结果冲突'].includes(row.review_kind))return '识别异常，待核实'
  if(row.no_projects||row.reason?.includes('系统中没有该客户的项目'))return '客户无项目'
  return selectionPending
}
export const stateChildren={
  [selectionPending]:[...Object.keys(reviewHints),'其他情况'],
  [recommendedPending]:['同金额多个结算单元','已匹配但存在疑点','其他情况'],
  '识别异常，待核实':['户名识别不一致','再次提取结果冲突','收入或金额存疑','其他情况'],
  '人工已核对':['人工关联已有付款','人工匹配应收项目'],
  [registrationState]:['系统已成功核对',linkedPending,selectionPending,'人工已核对']
}
export const childKey=(parent,child)=>parent+' / '+child
export function registrationResult(row,status){
  if(row.archived_override||row.excluded||row.recheck_conflict)return ''
  if(row.registered_link && row.target)return status
  return row.registration_checked&&!row.target && [selectionPending,'需人工核对'].includes(status)?status:''
}
export function reviewStateKeys(row,status,kind){
  const keys=new Set([status])
  if([selectionPending,recommendedPending,'需人工核对','识别异常，待核实'].includes(status)){
    const reason=kind==='近似匹配'?'近似匹配':row.mask_priority?'星号户名待确认':row.reason?.includes('整百金额')?'整百金额':
      row.registration_checked&&!row.target?'已有付款登记待核实':reviewHints[kind]?kind:'其他情况'
    keys.add(childKey(status,stateChildren[status]&&!stateChildren[status].includes(reason)?'其他情况':reason))
  }
  if(status==='人工已核对')keys.add(childKey(status,row.registered_link?'人工关联已有付款':'人工匹配应收项目'))
  const result=registrationResult(row,status)
  if(result&&(row.registration_checked||status!=='人工已核对'||row.history?.some(h=>h.registration_checked||
      (h.registered_link&&!h.reviewer&&!h.resolution?.includes('人工核对'))))){
    keys.add(registrationState)
    keys.add(childKey(registrationState,result))
  }
  return keys
}
