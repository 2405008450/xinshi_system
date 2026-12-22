import {dec02ModuleHelp,consultationSaveRecoveryHelp} from './dec02HelpContent.js'
import {followupHelpFor} from './dec01FollowupHelp.js'
// 图像使用真实组件与隔离演示数据，不包含客户或账号的实际业务记录。
const image=(name,caption)=>({src:`/help/20261201/${name}.png`,alt:caption,caption:caption+'（当前组件，演示数据；点击放大）'})

export const consultationTranslationHelp={id:'consultation-translation-orders',group:'咨询与正式建项',title:'笔译咨询：路径提取、临时母子订单与确认建项',images:[consultationSaveRecoveryHelp.images[0],image('consultation-folder-draft','新增（临时）母子订单：按层级检查临时编号、名称与汇总'),image('consultation-quotation','填写报价明细、合计及备注：应用后随咨询内容保存'),image('consultation-confirmation','咨询状态已确认→保存→确认建项：核对专业要求、特殊要求和发送按钮'),image('consultation-converted','已转换咨询：查看临时编号与正式笔译订单对应记录')],steps:[
  '新咨询选择笔译项目后，在笔译订单资料区域选择“新增（临时）母订单”或“新增（临时）母子订单”。客户联系人必填，联系方式选填；咨询方式可选择微信。',
  '两个临时订单选项卡都可选 A 或 B。A 提取文件名、份数、页数和字数，可按需计入 Excel 隐藏内容或备注、页眉页脚等额外内容。B 只取文件名、份数和页数，两个字数选项置灰。读取文件夹时还会保留目录层级。',
  '单个文件请填写原文路径，点击“提取文件名与工作量”，核对自动填入的项目名称和统计。多文件请用“新增（临时）母子订单”读取路径，核对预览后再应用。点击“清空提取内容”会保留路径。咨询尚未确认时可先保存未完成的临时资料。',
  '临时母订单编号形如 EQ/TP-261201-001，子订单在其后增加 .001 等层级。本机文件首次读取需在系统窗口中授权，UNC 共享路径由服务器按权限读取。',
  '客户类型随客户或子客户带入；是否需对账单核对当前默认值后可调整。客户要求、报价明细及备注、原文路径和层级信息随本次确认资料进入邮件／会话预览。',
  '单文件方式填写项目名称或提取到文件名即可；文件夹方式需填写路径并提取至少两个文件名。完成必填项后，把咨询状态调整为已确认并保存，未标星字段可暂不填写。在确认窗口核对内容，选择确认建项、发送邮件、发送会话或同时发送；会话补充@只调整本次提醒对象。',
  '正式创建后保留临时与正式编号的转换记录。临时编号不等于正式TP订单；不要重复确认或用手工改编号代替转换。邮件／会话以发送结果为准，保存草稿不等于发送。',
]}

export const translationMotherHelp={id:'translation-mother-entry-dec01',group:'母子订单与文件',title:'新增母订单：原文路径、提取与保存',images:[image('translation-mother-entry','新增母订单：核对真实文件名、原文路径与保存入口'),image('consultation-folder-draft','从文件夹核对母子层级；咨询临时订单与正式订单分别处理')],paragraphs:[
  '直接新增母订单与咨询确认转笔译是不同入口。直接新增时核对客户联系人、真实文件名（保留扩展名）、项目子类型、翻译方向、客户类型、接单及交稿时间、专业／特殊要求、原文路径和适用的工作量；无要求应按字段要求填写“无”。',
  '选择 A 提取文件名、份数、页数和字数，或 B 只取文件名、份数和页数。点击“提取文件名与工作量”后，唯一文件的完整名称会填入必填的“项目名称”，仍可人工修改。如果目录有多个文件或子文件夹，请使用“新增母子订单”。',
  '点击保存或保存并发送，原文路径随项目提交到项目文件的原文路径。若提示项目已保存但路径组未完成，应重新进入项目核对路径组，不能因主项目保存成功就忽略该提示。',
  '母订单已有原始来稿后再拆分时，按系统提供的母子订单核对流程处理。对账单是单据快照；项目改成子订单汇总不代表旧单据所有行已自动重新计算，仍须核对单据是否重复列母子订单、所选工作量口径与待补项。',
]}

export const statementMaterialsHelp={id:'statement-materials-dec01',group:'对账单与开票',title:'对账单主体、收款账户与印章更新',images:[image('statement-materials-entry','财务管理→对账单→选择主体／更新账户与印章'),image('statement-subject-choice','对账单主体：简称、全称对应同一组已保存的账户与印章')],steps:[
  '在有权限的正式环境进入财务管理→设置，公司开户资料在收款账户管理→公司账户信息维护，印章在公司印章管理→公司公章维护，Logo在公司Logo维护。广州总公司、深圳分公司、上海分公司各自与对应全称使用同一主体绑定。',
  '对账单沿用生成时的资料快照。设置中已保存，不代表已有单据立即变化；已有单据选择对账单主体，或点击更新账户/印章，确认应用该主体最新资料。',
  '再次生成会补入整组为空的账户和印章；已经单独填写的资料保留，不用空设置强行覆盖。操作后检查单据预览和修改记录。',
  '更新账户/印章针对公司主体资料，不是重新计算订单价格、工作量或清除旧母订单行。遇到待补，分别核对计费口径、工作量和当前母子结构后处理。',
]}

export const statementPendingHelp={id:'statement-pending-reasons',group:'对账单与开票',title:'对账单显示待补：红字原因与检查步骤',images:[image('statement-pending-reasons','对账单旁的红字提示：逐行缺项、旧快照与母子结构检查')],steps:[
 '打开财务管理的对账单工作区，有待补金额的单据上方显示红字说明，最大化查看时同样显示。先按提示订单号核对本单的单价、工作量或固定金额。正常零金额及不重复计入合计的母订单参考行不会被当作缺项。',
 '有工作量却待补时，核对选用的统计维度和指标。例如客户统计与我司统计、中朝字数与字符数是不同栏位，不能因为其他栏已有数量就认为所选计价口径完整。',
 '若项目已经补齐而本单仍待补，检查是否保留了生成时的旧单据快照；若后来新增或拆分了子订单，检查是否仍保留原母订单行。红字只提示可能原因，不表示系统已实时比对或自动修复订单。',
 '点击查看其他可能原因与检查方法可展开细节。根据核对结果处理单据与项目，并检查母子订单是否重复计费；更新账户／印章不会重算金额或清除旧母订单行。',
 '待补不是零金额，合计仅包含已登记金额。红字属于系统操作提示，不写入客户备注，也不进入下载或打印的对账单正文；对外发送前仍要检查单据是否完整。',
]}

export const linkedClockCorrectionHelp={id:'attendance-linked-correction',group:'排班与考勤',title:'漏打上班卡时，如何补下班卡及顺延时间',images:[image('attendance-linked-correction-options','补下班打卡→选择原上班记录：可选待行政确认的补上班申请'),image('attendance-linked-correction-form','选择待确认上班申请后，填写实际下班及下次上班时间并提交')],steps:[
 '在工作台→补卡与跨日记录，先提交补上班申请，填写实际应补上班时间及原因，并上传至少一张有效证据截图；只填文字不能提交。申请尚未审批时，不会产生正式打卡记录。',
 '打开补下班打卡，选择原上班记录。下拉框现在包含“补上班申请（待行政确认）”，按原考勤日期、打卡组次和实际上班时间选择；看不到刚提交的申请时点击刷新记录后再打开。',
 '填写实际应补下班时间、下次／第二天上班时间（顺延时间）、原因及其他必选声明。上班与下班申请分别提交；选择待确认申请并不使上班卡提前生效。',
 '行政与财务部在考勤管理→补卡与跨日记录，先确认补上班，再确认对应补下班；反过来会提示先确认上班。确认后才更新考勤和后续上班基准，仍保留15分钟宽限。',
 '关联的上班申请撤回或正式记录随后改变时，原下班申请不能直接覆盖。请撤回旧的下班申请、刷新，重新核对并选择有效的记录或新申请后提交。不能选择其他人的申请或其他日期／组次。',
]}

export function dec01ModuleHelp(path='',title=''){
  const result=[]
  if(/consultations|新咨询|咨询确认/.test(path+' '+title))result.push(consultationTranslationHelp)
  if(/translation/.test(path)&&!/finance/.test(path))result.push(translationMotherHelp)
  if(/finance|statement|财务|对账单/.test(path+' '+title))result.push(statementMaterialsHelp,statementPendingHelp)
  if(/attendance|workbench|scheduling|补卡|考勤|工作台/.test(path+' '+title))result.push(linkedClockCorrectionHelp)
  return [...result,...followupHelpFor(path,title),...dec02ModuleHelp(path,title)]
}
