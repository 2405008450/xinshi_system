// 图像使用真实组件与隔离演示数据，不包含客户或账号的实际业务记录。
const image=(name,caption)=>({src:`/help/20261201/${name}.png`,alt:caption,caption:caption+'（当前组件，演示数据；点击放大）'})

export const consultationTranslationHelp={id:'consultation-translation-orders',group:'咨询与正式建项',title:'笔译咨询：路径提取、临时母子订单与确认建项',images:[image('consultation-single-draft','新咨询→选择笔译项目→单文件临时订单：原文路径、文件名和工作量'),image('consultation-folder-draft','从文件夹创建临时母子订单：按层级检查临时编号、名称与汇总'),image('consultation-quotation','填写报价明细、合计及备注：应用后随咨询内容保存'),image('consultation-confirmation','咨询状态已确认→保存→确认建项：核对专业要求、特殊要求和发送按钮'),image('consultation-converted','已转换咨询：查看临时编号与正式笔译订单对应记录')],steps:[
  '新咨询选择笔译项目后，在笔译订单资料区域选择单文件或从文件夹创建临时母子订单。客户联系人必填，联系方式选填；咨询方式可选择微信。',
  '填写原文路径，点击提取文件名与工作量。提取后仍可人工修改文件名和工作量；只填路径不等于已经提取。咨询尚未确认时可先保存未完成的临时资料。',
  '临时母订单编号形如EQ/TP-261201-001，子订单在其后增加.001等层级。文件夹读取的数量与明细需核对；真实共享路径能否读取取决于当前电脑的共享权限。',
  '客户类型随客户或子客户带入；是否需对账单核对当前默认值后可调整。客户要求、报价明细及备注、原文路径和层级信息随本次确认资料进入邮件／会话预览。',
  '确认建项前完成所需提取和必填字段，再把咨询状态调整为已确认并保存。在确认窗口核对内容，选择确认建项、发送邮件、发送会话或同时发送；会话补充@只调整本次提醒对象。',
  '正式创建后保留临时与正式编号的转换记录。临时编号不等于正式TP订单；不要重复确认或用手工改编号代替转换。邮件／会话以发送结果为准，保存草稿不等于发送。',
]}

export const translationMotherHelp={id:'translation-mother-entry-dec01',group:'母子订单与文件',title:'新增母订单：原文路径、提取与保存',images:[image('translation-mother-entry','新增母订单：核对真实文件名、原文路径与保存入口'),image('consultation-folder-draft','从文件夹核对母子层级；咨询临时订单与正式订单分别处理')],paragraphs:[
  '直接新增母订单与咨询确认转笔译是不同入口。直接新增时核对客户联系人、真实文件名（保留扩展名）、服务内容、翻译方向、客户类型、接单及交稿时间、专业／特殊要求、原文路径和适用的工作量；无要求应按字段要求填写“无”。',
  '点击提取文件名与工作量成功后，名称可自动填入，仍允许人工修改。没有提取或提取失败时，不能把路径文字当作已经取得文件名、统计结果。',
  '点击保存或保存并发送，原文路径随项目提交到项目文件的原文路径。若提示项目已保存但路径组未完成，应重新进入项目核对路径组，不能因主项目保存成功就忽略该提示。',
  '母订单已有原始来稿后再拆分时，按系统提供的母子订单核对流程处理。对账单是单据快照；项目改成子订单汇总不代表旧单据所有行已自动重新计算，仍须核对单据是否重复列母子订单、所选工作量口径与待补项。',
]}

export const statementMaterialsHelp={id:'statement-materials-dec01',group:'对账单与开票',title:'对账单主体、收款账户与印章更新',images:[image('statement-materials-entry','财务管理→对账单→选择主体／更新账户与印章'),image('statement-subject-choice','对账单主体：简称、全称对应同一组已保存的账户与印章')],steps:[
  '在有权限的正式环境进入财务管理→设置→对账单设置·笔译，按公司主体维护收款账户和印章。广州总公司、深圳分公司、上海分公司与对应公司全称使用同一主体设置。',
  '对账单沿用生成时的资料快照。设置中已保存，不代表已有单据立即变化；已有单据选择对账单主体，或点击更新账户/印章，确认应用该主体最新资料。',
  '再次生成会补入整组为空的账户和印章；已经单独填写的资料保留，不用空设置强行覆盖。操作后检查单据预览和修改记录。',
  '更新账户/印章针对公司主体资料，不是重新计算订单价格、工作量或清除旧母订单行。遇到待补，分别核对计费口径、工作量和当前母子结构后处理。',
]}

export function dec01ModuleHelp(path='',title=''){
  const result=[]
  if(/consultations|新咨询|咨询确认/.test(path+' '+title))result.push(consultationTranslationHelp)
  if(/translation/.test(path)&&!/finance/.test(path))result.push(translationMotherHelp)
  if(/finance|statement|财务|对账单/.test(path+' '+title))result.push(statementMaterialsHelp)
  return result
}
