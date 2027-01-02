import { chatIconsHelp, talentPagesHelp } from './jan03OperationsHelp.js'
import { receiptQueueHelp, proofReviewHelp, incomingCandidatesHelp, incomingNotifyHelp } from './jan02OperationsHelp.js'
import { windowPerformanceHelp } from './windowPerformanceHelp.js'
import { fullReceiptsHelp, parentChargeHelp, reportDetailsHelp } from './jan01OperationsHelp.js'
import { chat31, incoming31, reports31 } from './dec31OperationsHelp.js'
import { ledger29, process29, development29, developmentLinks29, forwarding29 } from './dec29OperationsHelp.js'
import { thread25, audience25, talent25, clear25, lunch25 } from './dec25OperationsHelp.js'
import { proofDec25 } from './paymentProofHelp.js'
import { payerDec24, threadDec24, reviewDec24 } from './dec24OperationsHelp.js'
import { selectConfirmationHelp } from './selectConfirmationHelp.js'
import {priceDec23,clientPriceDec23,pictureDec23} from './dec23OperationsHelp.js'
import {chatDec22,financeDec22,reviewDec22} from './dec22OperationsHelp.js'
import {departmentHelp,incomingStatusHelp,projectChatFinanceHelp} from './dec21OperationsHelp.js'
import {dec20ModuleHelp} from './dec20OperationsHelp.js'
import {dec17ModuleHelp} from './dec17OperationsHelp.js'
import {dec16ModuleHelp} from './dec16OperationsHelp.js'
import {dec15LaterModuleHelp} from './dec15LaterHelp.js'
import {dec15ModuleHelp} from './dec15OperationsHelp.js'
import {dec14OperationsModuleHelp} from './dec14OperationsHelp.js'
import {dec14ModuleHelp} from './dec14CollaborationHelp.js'
import {customerFollowUpHelpSections} from './customerFollowUpHelp.js'
import {dec12ModuleHelp} from './dec12ProjectHelp.js'
import {meetingWorkbenchHelpSections} from './meetingWorkbenchHelp.js'
import {dec10ChatSummaryModuleHelp} from './dec10ChatSummaryHelp.js'
import {offboardingModuleHelp} from './offboardingHelp.js'
import {dec10RefinementHelp} from './dec10FinanceRefinementsHelp.js'
import {pricingScopeModuleHelp} from './dec08PricingScopeHelp.js'
import {mentionRefreshHelp,chatMentionReplyHelp,annotationUnifiedChatHelp} from './dec08LateHelp.js'
import {translationExtractionModesHelp} from './dec08TranslationHelp.js'
import {recruitmentSourceHelp} from './dec08FinanceHelp.js'
import {dec05RegressionHelp} from './dec05RegressionHelp.js'
import {customerRegionsHelp,oralInvoiceAlignmentHelp,statementToolbarAlignmentHelp,interpreterCostSummaryHelp} from './dec06EveningHelp.js'
import {technicalManagementHelpSections,annotationMaterialCountHelp} from './technicalManagementHelp.js'
import {annotationEvaluationHelp,annotationQuickDirectionsHelp,annotationTranscriptionHelp} from './annotationQuickDirectionsHelp.js'
import {dec02AfternoonModuleHelp} from './dec02AfternoonHelp.js'
import {interpretationFreshStatusHelp} from './dec04AfternoonHelp.js'
import {alignedModuleHelp} from './financeAlignedHelp.js'
import {recruitmentSalaryHelpSection,translationDeadlineHelpSection} from './nov30HelpContent.js'
import {dec01ModuleHelp} from './dec01HelpContent.js'
import {collapsibleHintsHelp} from './collapsibleHintsHelp.js'
import {filterSessionHelp} from './filterSessionHelp.js'
import {projectDateHelp} from './projectDateHelp.js'
import {aiFileHelp} from './aiFileHelp.js'
import {customerTypeHelp} from './customerTypeHelp.js'
import {windowGeometryHelp} from './windowGeometryHelp.js'
import {hiddenNavigationHelp} from './hiddenNavigationHelp.js'
import {projectConsultationHelp,interpretationEntryCleanupHelp} from './projectConsultationHelp.js'
import {paginationHelpSection,consultationFollowUpHelpSection,consultationAnalysisHelpSection,chatShiftHelpSection,chatAcknowledgementHelpSection,selectedMentionHelpSection,invoiceTaxHelpSection,interpreterPricingHelpSection} from './nov30HelpContent.js'
// 模块帮助按完整业务流程组织，不以某次版本变更作为章节。
export const moduleHelpProfiles=[
 {match:/development-details/,title:'开发/AI项目',purpose:'登记客户委托的开发与 AI 服务，按任务记录进度，按合同计费。',topics:[['从订单跟进','通过项目行的跟进追加任务进度，在财务中维护收费明细。']]},
 {match:/workbench|schedule|work-schedule/,title:'工作台与排班',purpose:'工作台集中查看本人任务、任务思考、班次与考勤、工作报告及有权查看的他人报告。先确认当前账号、日期和选中的业务标签。',topics:[['任务与状态','今日任务按安排日期及本人归属展示。项目类型、状态与搜索条件共同限定列表；今日安排记录是否今日进行及预计还需时间，状态汇报用于待进行、进行中和已进行任务的操作登记。'],['任务推进与报告','待进行、进行中及已进行任务属于执行状态，不等于工作报告已提交。按实际操作填写、移动任务；加入工作报告后核对具体内容、工作量及实际耗时。'],['班次和考勤','在排班与考勤中分别查看班次、打卡、补卡／跨日、请假、加班及统计。选定日期或周期后检查班次和打卡明细；只有有权管理他人的账号才能查询他人记录。'],['报告与查看','本人工作报告按选定日期记录；草稿自动保存，确认报告才正式提交。查看他人报告受查看规则限制，可按日期、部门、人员检索并查看详情及沟通。']]},
 {match:/translation|interpretation|annotation|recruitment-details|\/other$/,title:'项目管理',purpose:'项目模块维护客户订单及其执行过程。先区分笔译、口译、标注、招聘等项目类型；母订单、子订单、安排和工作量为相关记录，不能混作同一统计口径。',topics:[['建立项目','从本页新增入口录入客户、项目名称、业务方向、时间及要求；订单号由系统规则生成。客户应从已有档案选择，新客户先在咨询或客户管理登记。'],['执行与人员','在项目详情、安排或进度入口维护具体任务、负责人、执行人员、状态与节点。调整归属、进度和取消状态按界面要求补充原因；不同项目类型的必填要求分别校验。'],['文件和工作量','工作量、文件路径、客户要求及备注按各自字段记录。可以查看或复制路径并不代表当前机器具有共享文件访问权限；实际文件读取仍按环境及权限检查。'],['沟通与协作','项目会话用于讨论及业务动态。收藏、置顶、个人目录不改变项目权限；从会话填写工作报告时核对自动带入的项目、订单和客户。'],['统计与结算','查询或统计先确认日期依据、项目层级、状态及币种。客户明细与图表须沿用同一范围；结算、对账、开票和收款在财务流程中分别处理。']]},
 {match:/clients|client-contacts|subsidiary-clients|consultations/,title:'客户与咨询',purpose:'咨询记录业务线索及接待过程，客户管理维护客户与子客户的统一档案。客户名是关联身份，不能用每次不同的自由文字代替已有客户。',topics:[['咨询受理与转交','在新咨询中填写客户、需求、负责人及沟通情况。形成项目、转交他人或补充进度时核对关联对象，避免重复创建客户或把咨询编号当订单号。'],['客户档案','客户列表可搜索全称、简称及界面声明的关联字段。新增或编辑客户时分区维护联系人、归属、业务领域、状态及结算资料；子客户与所属客户的关系要保持正确。'],['客户过程','从客户简称或详情入口查看历史业务及相关记录。名称修改、客户关系和删除记录按对应管理入口检查；资料编辑成功后重新核对关联项目。'],['外勤与报告','客户类外勤关联客户，填写外勤类型、时间、地点、陪同人、照片和补充说明。加入工作报告会带入适用内容，剩余字段仍须按实际工作补充。']]},
 {match:/finance|invoice|statement/,title:'财务与对账',purpose:'财务模块按客户、项目和结算对象管理价格、对账、单据、发票及收付款。不同币种、订单层级和资金性质必须分别核对。',topics:[['核对业务范围','先确认项目类型、客户／子客户、客户经理、状态、日期与币种。查询或汇总范围变化后，重新检查所选项目与总额。'],['价格与结算','在价格及结算信息中核对单位、数量、单价、税费、调整金额和总价；结算对象、账期及单据要求来自对应客户设置，不能仅凭客户名称推断。'],['对账单','按当前对象及项目范围生成或维护对账单，核对项目明细及金额后再执行确认、导出或后续操作。对账不等于付款或开票。'],['发票与收付款','开票资料、发票附件、进账、付款及匹配是独立记录。保存前核对抬头、币种、金额和对应项目；不要把未付款客户跟进当作已收款。'],['权限与审计','查看、编辑、财务设置及权限管理分别受控。变更原因、单据和修改记录用于核对；帮助不会授权转账、开票或权限调整。']]},
 {match:/talent|translator|interpreter|annotator|supplier|resource|\/teams/,title:'人才与资源',purpose:'资源模块包括人才档案、能力分类、开拓、渠道、团队、推荐及重复核对。档案身份、能力、联系进度和具体项目安排是不同记录。',topics:[['人才登记与能力','新增或编辑时核对姓名、联系方式、语种、语言对、能力及档案来源；不能把姓名相同或邮箱相同直接视为同一人。能力列表依赖人才档案，避免在多个列表重复建人。'],['开拓与渠道','开拓任务按负责人、渠道、账号及状态推进，登记实际联系情况和资源需求。渠道或账号的使用记录不替代人才本身的资料。'],['导入与核重','先预览来源表、字段映射及语种识别，再审查重复候选与字段差异；不能仅凭同名或同邮箱覆盖档案。导入结果和来源说明应保留。'],['项目配合','人才或团队用于项目安排时仍需核对人员要求、可用时间、评价及报价；进入档案或收藏不代表已被安排到项目。']]},
 {match:/hr-management|\/users|\/departments/,title:'人事管理',purpose:'人事管理分为组织架构、排班、考勤、KPI、薪酬、招聘、入职及离职等业务页签，各项数据与操作受独立权限限制。',topics:[['组织与人员','维护部门、岗位、在职状态及人员归属前核对组织关系；人事资料与账号权限并不等同，不能因能查看人员就推定能授权。'],['排班与考勤','先选人员／部门和日期周期，再查看排班、上下班打卡、补卡、请假和加班明细。每日记录与周期统计应使用同一筛选范围；统计不能代替原始打卡时间。'],['招聘与入离职','招聘管理记录内部岗位及候选人进展，区别于客户招聘项目；入职与离职按对应表单维护日期、状态和所需手续。'],['KPI与薪酬','按页面提供的考核周期和人员查询，核对指标、来源及调整记录；薪酬数据、计算和确认权限不能由帮助或普通查看入口代替。']]},
 {match:/technology-management|development-feedback/,title:'技术开发与反馈',purpose:'技术管理维护开发任务、层级关系、安排人与执行人、进度、反馈及工作报告关联。开发反馈描述问题或需求，开发任务用于安排与执行。',topics:[['建立与安排任务','新增任务填写名称、具体任务、安排人、执行人及必要的时间要求，保存后生成任务编号。任务名称和人员不是长期工作分类。'],['任务层级','父任务、下级任务及分页用于组织执行计划；移动或调整顺序前核对目标位置，避免把不同任务误合并。'],['进度与反馈','在进度入口登记实际完成比例、内容及调整原因；通过反馈或历史记录核对问题与处理过程。编辑任务基本信息不等于已提交工作报告。'],['报告关联','选择开发工作后搜索已有技术任务，或在新增开发任务表单自行填写并保存生成编号；报告带入编号、名称及具体任务。未完成任务使用预计耗时，不计入实际工时。']]},
 {match:/administration|procurement/,title:'行政与内部管理',purpose:'内部管理维护办公室、办公设备及采购等对象，先区分对象基础资料与申请、安排或处置记录。',topics:[['基础资料','从本页可用的新增／编辑入口维护对象名称、所属位置、负责人及必要的状态说明，系统编号按页面规则生成。'],['业务处理','设备使用、办公室安排、采购或状态变化以实际显示的业务入口为准；保存前核对对象、时间、人员及附件，不能把一条备注当作已完成审批。'],['查阅与跟踪','结合列表、详情和历史记录核对资料。尚未开放的功能以页面提示为准，不因帮助中提到业务概念就视为已经上线。']]},
 {match:/roles|permissions|mail-settings|audits|system/,title:'系统设置与审计',purpose:'系统设置维护访问规则、角色、配置及审计等管理对象。查看设置不等于获准调整，所有写入操作仍按当前账号权限检查。',topics:[['配置范围','编辑前确认具体对象和生效范围；个人设置、部门规则与全公司设置影响不同。编号、自动字段及历史日志按系统生成值核对。'],['授权与接收范围','角色、查看范围及消息接收规则分别维护；先核对接收人和被查看人员范围，再保存。收藏、会话参与及帮助不会扩大权限。'],['审计与历史','按人员、时间、业务类型和关键词查询审计记录；日志用于追溯，不能直接替代业务编辑或撤回。日期时间按系统UTC+8口径展示。']]},
 {match:/profile/,title:'个人中心',purpose:'个人中心用于查看或维护当前账号允许调整的资料与个人设置，不能在此假设可修改他人资料或公司级规则。',topics:[['资料与设置','先核对当前账号，按界面可编辑字段维护资料及个人偏好；自动生成和锁定字段不直接填写。'],['保存与账号安全','修改后按页面的保存／确认入口处理并核对结果。密码、账号安全或授权相关操作仅通过相应专门入口完成。']]},
 {match:/dashboard|data-analysis/,title:'数据分析',purpose:'分析页面按查询范围呈现业务指标、图表及明细。日期依据、状态、部门、负责人、业务类型和币种都会影响结果。',topics:[['设定口径','先选择统计周期和业务范围，区分接单、创建、完成或收付款等日期依据；不同口径的数据不宜直接比较。'],['阅读图表','图表用于概览，点击页面支持的图形或明细入口继续核对记录；无数据不等于业务值一定为零，需先检查筛选及权限。'],['比较与导出','比较前确认各周期、层级及币种一致；导出按当前可用入口和筛选范围执行，不把母子订单重复加总。']]},
 {match:/company-management/,title:'公司管理',purpose:'公司管理汇集公司级业务入口及制度信息；具体功能从当前页签进入，权限、保存及后续处理由对应业务模块控制。',topics:[['模块与页签','先切换需要的业务页签，再核对页面标题和查询范围；当前页签的操作不自动作用于其他模块。'],['业务资料','查看或维护制度、说明、反馈及业务对象时，按对应字段和状态处理。已发布内容、草稿和反馈处理结果应分别核对。']]},
 {match:/.*/,title:'当前模块',purpose:'通过当前页面的标签、查询栏、表格、详情和操作入口完成该模块业务。只对界面已经提供且当前账号有权使用的能力操作。',topics:[['完整操作流程','先确认所在业务页面或页签，查询并定位对象，再查看详情或进入新增／编辑；核对数据后保存并检查结果及历史记录。'],['未开放功能','页面标注待开发、暂时不用、无权或禁用时，以该提示为准；帮助不代表这些能力已经开放。']]}
]

export function helpProfile(path){
 // 财务、系统授权路径可能同时包含项目类型名称，应先按所在业务模块判断。
 if(/roles|permissions|mail-settings|audits/.test(path||''))return moduleHelpProfiles.find(p=>p.title==='系统设置与审计')
 if(/finance|invoice|statement/.test(path||''))return moduleHelpProfiles.find(p=>p.title==='财务与对账')
 return moduleHelpProfiles.find(profile=>profile.match.test(path||''))
}
export function buildModuleHelp(path,title,context={}){
 const currentTitle=(title||'')+' '+(context.currentTabs||[]).join(' ')
 const special=[
  {match:/需求通知|发布需求|需求派发|发圈|小红书|发帖/,title:'发布需求与处理回执',purpose:'先核对需求、接收和执行情况，执行回执与工作报告分别保存。',topics:[['确认与执行','确认已收到后，选择实际发布平台并填写具体处理情况或链接，再提交处理回执；发帖需登记实际说明。'],['添加工作报告','点击执行＋添加到工作报告，回执成功后打开报告编辑窗口；已处理通知右下角也可点击填写工作报告。自动带入项目支持与质控／社交媒体协助下的发朋友圈、发圈（+公众号）、发小红书或发帖，以及可用项目信息和执行说明；工作量、单位和实际耗时由本人填写，确认报告才正式提交。'],['重复与已确认报告','同一执行回执已加入本日报告时不重复添加。已确认报告须先点击修改一次，并遵守仅一次修改保存限制。']]},
  {match:/工作报告|未完成任务|休息时间|晚餐|日报|自定义分类/,title:'工作报告',purpose:'工作报告记录所选日期的实际工作、未完成任务、休息声明及补充说明。草稿、正式确认及一次修改分别处理，预计耗时不计入实际工时。',topics:[['填写与正式确认','按实际填写任务明细，类型及项目关联与统计字段分别维护；类型支持跨级多关键词搜索和个人常用；一级只选预设，二级必填，三级、四级选填，自定义仅本人可用。保留完整路径，逐级汇总不重复计上级时间。先完成单元格校验，再确认休息时间；确认报告后核对系统保存和发送结果。'],['未完成任务','在补充说明之前展开未完成任务，可自行填写或复制上方五个业务字段；无需工作量及单位，预计耗时使用专门档位，独立保存及导出。'],['查看与沟通','按有权查看的人员、部门和日期读取报告，核对打卡、实际耗时及休息统计。行政与财务部还可在晚餐时间统计按周、月查看每人用餐次数、累计时间及每日明细；实际用餐记录不重复抵扣加班。逐项沟通、接收范围、修改记录和导出按各自入口处理。']]},
  {match:/会议/,title:'会议管理',purpose:'会议管理记录会议主题、时间、参与范围、通知及回执。会议记录、讨论会话及个人工作报告是不同业务对象。',topics:[['建立与参与范围','新增会议核对主题、日期时间、地点或线上方式及参与部门／人员。系统编号由规则生成，保存前检查通知范围及补充资料。'],['通知与回执','按会议状态及回执入口查看参与情况、处理变更或取消。接收到通知不等于已确认参加；不要用重复创建会议代替更新原记录。'],['查询与跟进','用日期、状态和关键词定位会议，查看详情及人员记录。会议实际工作需要进入工作报告时，仍按实际内容和耗时登记。']]},
  {match:/外勤/,title:'外勤管理',purpose:'外勤记录外出业务、时间地点、陪同人及打卡照片。客户类外勤同时关联客户档案，不能仅用自由文字替代客户身份。',topics:[['类型与地点时间','选择客户拜访、投标／陪标、行政、银行等实际外勤类型，填写开始及结束时间、地点、陪同人、照片和补充说明。'],['客户与人员','客户类外勤选择已有客户，需要新客户时从客户管理的新增入口先登记；陪同人从公司人员中选择，核对实际参加人员。'],['查询与工作报告','在外勤列表或客户管理的外勤管理页签查阅。加入工作报告后核对带入内容并补填实际工作；外勤时段与项目工时不得重复累计。']]},
  {match:/排班|班次/,title:'排班与班次',purpose:'班次管理用于安排人员在指定日期的工作时间，区分班次规则、人员排班及实际打卡。',topics:[['查询人员与周期','先选择月份或日期范围，再按人员和部门定位。班次安排中的人员搜索用于快速显示对应人的安排。'],['班次安排','新增或编辑时核对人员、日期、班次及时间段；换班、调休和请假按各自入口处理，不把修改班次当作补打卡。'],['核对考勤','安排完成后查看对应日期的班次和打卡明细。上下班打卡是实际记录，排班时间不能替代实际打卡时间。']]},
  {match:/考勤|打卡|补卡|请假|加班|调休|年假|居家办公/,title:'考勤与休假',purpose:'考勤按班次和实际打卡核对出勤、迟到、请假及加班；个人申请、补卡与统计是不同环节。',topics:[['原始每日记录','先核对人员和日期，查看班次、上班打卡、下班打卡及分段记录。缺卡或跨日通过对应补卡／跨日入口处理，不直接假定为全天缺勤。'],['申请与处理','请假、调休、居家办公及补卡按对应表单填写时间、原因和必要说明，核对处理状态；保存申请不等于已经获批。'],['周期统计','选择周或月并检查部门／人员范围，核对迟到、加班、请假及抵扣来源。行政与财务部可展开晚餐时间统计，查看报告中登记的实际用餐次数和时长；现有打卡固定20分钟晚餐抵扣规则保持不变。查看他人记录需相应权限，统计摘要不能替代每日打卡明细。']]}
 ].find(p=>p.match.test(currentTitle))
 const contextualPath=/开发任务|技术任务|技术开发/.test(currentTitle)?'/technology-management/development'
  :/发票|对账|收款|付款|财务|结算/.test(currentTitle)?'/finance-management/translation'
  :/新增客户|编辑客户|客户详情|新咨询/.test(currentTitle)?'/clients'
  :/新增译员|编辑译员|人才档案|登记新译员|资源需求|新增渠道|编辑渠道/.test(currentTitle)?'/resource-management/talents':path
 const profile=special||helpProfile(contextualPath)
 const sections=[{id:'overview',group:'模块说明',title:`${title||profile.title}：用途与流程`,images:[{src:'/help/20261129/module-help-entry.png',width:1484,height:68,alt:'页面帮助入口',caption:'通用入口示意（演示页面）：页面顶栏的页面帮助按钮，内容随当前模块和页签变化。'},{src:'/help/20261129/module-dialog-help.png',width:928,height:108,alt:'表单弹窗帮助入口',caption:'模块主表单在标题下保留“帮助”。操作小窗在正文顶部提供默认收起的“使用说明”。'}],paragraphs:[profile.purpose,...(context.currentTabs?.length?['当前选中页签：'+context.currentTabs.join('／')+'。']:[])]},...profile.topics.map(([name,text],i)=>({id:'flow-'+i,group:'主要功能',title:name,paragraphs:[text]}))]
 if(context.tabs?.length)sections.push({id:'tabs',group:'当前界面入口',title:'业务页签与区域',paragraphs:['以下名称直接读取当前页面的页签，不读取业务记录内容。切换页签后重新打开帮助，可查看该小模块的当前入口。'],steps:context.tabs})
 if(context.buttons?.length)sections.push({id:'buttons',group:'当前界面入口',title:'按钮与操作位置',paragraphs:['以下为当前页面或表单实际显示的按钮。列表级操作在查询栏或标题操作区，单条处理入口位于记录操作区；弹窗的提交、取消操作通常位于底部。'],steps:context.buttons})
 if(context.fields?.length)sections.push({id:'fields',group:'填写与保存',title:'当前表单字段',paragraphs:['以下字段名称来自当前表单标签。必填项以界面规则及红色校验为准；灰底自动字段供查看或复制，白底可填写。页签或类型切换后，按当前可见字段补充。'],steps:context.fields})
 sections.push(
 {id:'search',group:'查询与查看',title:'搜索、筛选与分页',paragraphs:['文本搜索采用多关键词模糊匹配：按空格分词，各词均须命中，顺序不限。停顿400毫秒自动查询；支持的页面也可回车或点击查询。清空恢复业务默认范围。','多个条件同时限制结果。高级筛选中的条件关闭后仍可生效；需要解除时使用清空或重置。页码、列表与总数应在同一筛选范围下核对。']},
 {id:'form',group:'填写与保存',title:'新增、编辑与校验',paragraphs:['从本页实际提供的新增或编辑入口填写；长表单可在内容区滚动，主要操作保留在底部。支持字段定位的表单可在标题搜索字段名称。','保存前核对日期、对象、类型及关联资料。校验失败时按字段红框和红字修改，系统会定位首个错误；关闭前留意未保存或草稿状态。只有明确显示自动保存的表单才按其草稿规则恢复。']},
 {id:'detail',group:'查询与查看',title:'详情、字段设置与导出',paragraphs:['列表优先显示常用字段；有查看详情入口时按需展开完整资料。字段设置只控制本人列表显示，不修改原始业务数据或其他人的配置。','导出前核对当前筛选、所选范围及页面提示。项目路径可查看或复制，不等于文件已成功读取；本机或共享目录权限仍须单独满足。']},
 {id:'permissions',group:'权限与操作边界',title:'权限、删除与结果核对',paragraphs:['查询、查看、编辑、删除、导出和配置可能分别授权。入口不显示或禁用时不能靠更换筛选或打开帮助绕过权限。','支持删除管理的列表应先进入删除模式、选择并确认。删除与清空表单不是同一操作；执行前核对对象及是否可恢复。保存后核对结果提示和业务状态，不把草稿、本地显示或按钮点击当作已经提交成功。']})
 sections.push(paginationHelpSection)
 if(/consultations/.test(path)||/新咨询/.test(currentTitle))sections.push(translationExtractionModesHelp,consultationFollowUpHelpSection,consultationAnalysisHelpSection)
 if(/data-analysis/.test(path)&&!/consultations/.test(path))sections.push(consultationAnalysisHelpSection)
 if(/会话|消息|沟通/.test(currentTitle)||/chat/.test(path))sections.push(chatShiftHelpSection,chatAcknowledgementHelpSection,selectedMentionHelpSection)
 if(/发票|开票/.test(currentTitle)&&!/finance|statement/.test(path))sections.push(invoiceTaxHelpSection)
 if(/口译/.test(currentTitle)&&!/interpretation/.test(path))sections.push(interpreterPricingHelpSection)
 if(/annotation|标注项目|小语种转写报告/.test(path+currentTitle)&&!/finance|invoice|statement/.test(path))sections.push(annotationQuickDirectionsHelp,annotationEvaluationHelp,annotationTranscriptionHelp)
 if(/chat|会话|聊天/.test(path+currentTitle))sections.push(...technicalManagementHelpSections.filter(section=>section.id==='chat-development-subtask'))
 if(/recruitment/.test(path)||/招聘/.test(currentTitle))sections.push(...(/finance|invoice|statement|对账|发票|价格与付/.test(path+currentTitle)?[]:[recruitmentSalaryHelpSection]),recruitmentSourceHelp)
 if(/会话|消息|沟通/.test(currentTitle)||/chat/.test(path))sections.push(translationDeadlineHelpSection)
 const allSections=[windowPerformanceHelp,
 ...(/talent-overview|人才概览/.test(path+currentTitle)?[talentPagesHelp]:[]),
 ...(/chat|会话|聊天/.test(path+currentTitle)?[chatIconsHelp]:[]),
  ...(/finance|incoming|payment|财务|进账|付款/.test(path+currentTitle) ? [receiptQueueHelp, proofReviewHelp, incomingCandidatesHelp, incomingNotifyHelp] :
     /chat|会话|聊天/.test(path+currentTitle) ? [incomingNotifyHelp] : []),
 ...(/work-report|daily-report|工作报告/.test(path+currentTitle)?[reportDetailsHelp,reports31]:[]),
 ...(/finance-management|incoming|进账|付款/.test(path+currentTitle)?[incoming31]:[]),
 ...(/chat|会话|聊天/.test(path+currentTitle)?[chat31]:[]),
 ...(/development-details|开发\/AI项目/.test(path+currentTitle)?[development29,developmentLinks29]:[]),
 ...(/clients|consultations|work-report|finance-management\/development|新咨询|客户合同|工作报告/.test(path+currentTitle)?[developmentLinks29]:[]),
 ...(/finance-management|查账|追账|财务流程查询/.test(path+currentTitle)?[ledger29,process29]:[]),
 ...(/chat|incoming|会话|聊天|转发消息|进账/.test(path+currentTitle)?[forwarding29]:[]),
 ...(/finance|incoming|payment|translation|interpretation|annotation|recruitment|development-details|财务|进账|付款|笔译|口译|标注|招聘/.test(path+currentTitle)?[fullReceiptsHelp,parentChargeHelp,proofDec25]:[]),
 ...(/chat|finance|incoming|会话|聊天|进账|财务/.test(path+currentTitle)?[thread25]:[]),
 ...(/chat|resource|project|summary|会话|聊天|项目|总结/.test(path+currentTitle)?[audience25]:[]),
 ...(/interpretation|口译/.test(path+currentTitle)?[talent25,clear25]:/talent|resource|人才|译员/.test(path+currentTitle)?[talent25]:[]),
 ...(/work-report|daily-report|工作报告/.test(path+currentTitle)?[lunch25]:[]),
 selectConfirmationHelp,
 ...(/finance|incoming|chat|财务|进账|查账|聊天|会话/.test(path+currentTitle)?[reviewDec24,payerDec24,threadDec24]:[]),
 ...(/chat|聊天|会话|translation|annotation|interpretation|recruitment|笔译项目|口译项目|标注项目|招聘项目/.test(path+currentTitle)?[projectChatFinanceHelp]:[]),
 ...(/attendance|schedule|leave|report|chat|考勤|请假|工作报告|会话|聊天/.test(path+currentTitle)?[pictureDec23]:[]),
 ...(/finance|财务|查账|进账|invoice|发票/.test(path+currentTitle)?[...financeDec22,incomingStatusHelp]:/chat|聊天|会话/.test(path+currentTitle)?[reviewDec22]:/translation|笔译项目/.test(path+currentTitle)?[priceDec23]:/clients|客户管理|编辑客户/.test(path+currentTitle)?[clientPriceDec23]:[]),
 ...(/chat|聊天|会话|translation|annotation|笔译项目|标注项目/.test(path+currentTitle)?[chatDec22]:[]),
 ...(/chat|聊天|会话|translation|annotation|笔译项目|标注项目/.test(path+currentTitle)?[departmentHelp]:[]),
 ...dec20ModuleHelp(path,currentTitle),...dec17ModuleHelp(path,currentTitle),...dec16ModuleHelp(path,currentTitle),...dec15LaterModuleHelp(path,currentTitle),...dec15ModuleHelp(path,currentTitle),...dec14OperationsModuleHelp(path,currentTitle),...dec14ModuleHelp(path,currentTitle),...offboardingModuleHelp(path,currentTitle,context),...(/clients|客户跟进|填写跟进/.test(path+currentTitle)?customerFollowUpHelpSections:[]),...(/workbench|schedule|工作台|工作报告/.test(path+currentTitle)?meetingWorkbenchHelpSections.filter(section=>['received-average-dec19','received-toolbar-dec19','reports-period-order','reports-type-details'].includes(section.id)):[]),...(/workbench|schedule|attendance|考勤|年假/.test(path+currentTitle)?meetingWorkbenchHelpSections.filter(section=>section.id==='annual-all-departments-pagination'):[]),...dec10ChatSummaryModuleHelp(path,currentTitle),...dec12ModuleHelp(path,currentTitle),...dec10RefinementHelp(path,currentTitle),...pricingScopeModuleHelp(path,currentTitle),...(/chat|会话|聊天/.test(path+currentTitle)?[mentionRefreshHelp,chatMentionReplyHelp,annotationUnifiedChatHelp]:/annotation|标注/.test(path+currentTitle)?[annotationUnifiedChatHelp]:[]),...(/clients|subsidiary-clients|translation|interpretation|annotation|recruitment/.test(path)?[customerRegionsHelp]:[]),...(/finance|invoice|statement|interpretation/.test(path)||/发票|特殊结算|对账单/.test(currentTitle)?[oralInvoiceAlignmentHelp,statementToolbarAlignmentHelp]:[]),...(/interpretation|口译/.test(path+currentTitle)?[interpreterCostSummaryHelp]:[]),...(/translation|interpretation|annotation|recruitment|consultations/.test(path)?[projectConsultationHelp]:[]),...(/interpretation|口译/.test(path+currentTitle)?[interpretationEntryCleanupHelp]:[]),...(/technology-management|技术管理|技术开发|模型与Agent|其他研究与测试/.test(path+currentTitle)?technicalManagementHelpSections:[]),...(/annotation|标注项目/.test(path+currentTitle)?[annotationMaterialCountHelp]:[]),hiddenNavigationHelp,windowGeometryHelp,...dec05RegressionHelp(path,currentTitle),...(/interpretation|口译/.test(path+currentTitle)?[interpretationFreshStatusHelp]:[]),...(/translation|interpretation|annotation|recruitment|clients|consultations|subsidiary-clients/.test(path)?[customerTypeHelp]:[]),aiFileHelp,...(/translation|interpretation|annotation|recruitment|project/.test(path)||/笔译|口译|标注|招聘/.test(currentTitle)?[projectDateHelp]:[]),filterSessionHelp,collapsibleHintsHelp,...alignedModuleHelp(path,currentTitle),...dec02AfternoonModuleHelp(path,currentTitle),...dec01ModuleHelp(path,currentTitle).filter(section=>section.id!==collapsibleHintsHelp.id),...sections]
 const seen=new Set()
 return allSections.filter(section=>{
  if(seen.has(section.id))return false
  seen.add(section.id)
  return true
 })
}
