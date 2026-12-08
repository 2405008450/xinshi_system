import {annotationFinanceTableHelp} from './annotationFinanceTableHelp.js'
import {statisticsDualTaxHelp} from './statisticsDualTaxHelp.js'
import {financeCustomerBorderHelp} from './financeCustomerBorderHelp.js'
import {currencyRateHelp} from './currencyRateHelp.js'
import {financeAuditPeriodHelp} from './financeAuditPeriodHelp.js'
import {customerPrimaryManagerHelp} from './customerPrimaryManagerHelp.js'
import {financeManagerDepartmentHelp} from './financeManagerDepartmentHelp.js'
import {invoiceWorkspaceHelp} from './invoiceWorkspaceHelp.js'
const shot=(name,caption)=>({src:'/help/20261205/'+name+'.png',alt:caption,caption:caption+'（实际组件、演示数据）'})
export const financialWindowControlsHelp={id:'finance-display-window-controls',group:'对账与结算',title:'显示设置与结算模式说明',images:[shot('statement-display-window-controls','客户显示设置的标题栏与窗口控制'),...['translation','interpretation','annotation','recruitment'].map((module,index)=>shot('settlement-hints-visible-'+module,['笔译','口译','标注','招聘'][index]+'价格与付款：四种结算模式说明直接显示'))],paragraphs:[
 '在当前客户内点击显示设置。拖动顶部标题栏可调整位置，右上角可最小化、最大化或关闭；重新打开恢复预设位置。客户名称、单据信息、栏目和金额位数继续只影响当前客户。',
 '四类项目的价格与付款窗口中，逐笔独立结算、多单合并结算、子客户合并结算和特殊结算的说明直接显示在对应选项下方，无需点击操作提示展开。子客户未关联时仍按原规则禁用该选项，说明保持可见。',
]}
export const chatRecoveryWindowHelp={id:'chat-recovery-window-controls',group:'会话与提醒',title:'多翻译方向及返回前台后的消息刷新',images:[shot('chat-direction-window-controls','在全部翻译方向窗口查看多方向并关闭')],paragraphs:[
 '笔译会话标题显示首个翻译方向；点击后方的数量可打开全部翻译方向。窗口顶部有标题和关闭按钮，也可拖动、最小化或最大化，不改变项目资料。',
 '从后台返回时，如果旧会话列表请求仍挂起，系统取消旧请求并重新读取；迟到的旧结果不会覆盖新的未读数量。没有挂起请求且资料仍新鲜时继续合并、节流刷新，避免反复切换制造重复请求。',
 '暂时繁忙时保留当前列表并有限重试；持续失败显示会话目录加载失败或刷新失败，可点击重新加载。普通消息、提及和业务通知仍按原提醒规则处理。',
]}
const modules=['translation','interpretation','annotation','recruitment']
const labels=['笔译','口译','标注','招聘']
const fourShots=(prefix,caption)=>modules.map((module,index)=>shot(prefix+'-'+module,labels[index]+caption))
export const financeLedgerFiltersHelp={id:'finance-ledger-advanced-and-orders',group:'查账追款',title:'查账与追账：字段设置、筛选排序及分页',images:[{src:'/help/20261206/finance-search-single-row.png',alt:'财务主表单行查询条件',caption:'关键词、账单月份、客户经理及查询按钮同一行；窄屏横向滚动（演示数据）'},...fourShots('audit-table','查账：子客户、结算单元和金额对齐'),...fourShots('audit-fields','右侧字段设置：勾选显示字段并调整左右顺序'),...fourShots('notes-collapsed','查账／追账说明默认只显示一个订单'),...fourShots('notes-expanded','展开其余订单后查看说明'),...fourShots('collection-table','追账：结算金额与跟进次数合并展示'),...fourShots('subtotals-collapsed','财务主表金额小计默认折叠')],paragraphs:[
 '财务主表的关键词、账单月份、显示账期、客户经理及查询操作合并到同一行；窄窗口可横向滚动查看其余条件，勾选显示账期后仍保持单行。',
 '查账默认依次显示序号、客户经理、客户简称、子客户、计价/结算、对账单/合并/项目等字段。总价/项目计费金额沿用原有字段并放在付款状态之前；结算模式在计价方式之前。查账与追账不再单列订单号，财务流程查询仍显示实际订单号。',
 '同一客户内部的子客户、对账单/合并/项目和金额用灰色虚线逐项对齐，不同客户之间使用实线。一张有效对账单涉及多个子客户时只列一次，子客户栏列出涉及的子客户，金额显示整单金额，避免重复累计。',
 '需对账单的客户显示所选账期内的有效对账单；第一账期在范围内且未包含在任何有效对账单的项目也会显示，并标注提示，超过两个默认折叠。特殊结算按需对账单处理。子客户合并、多单合并可展开项目；独立项目直接显示。没有子客户时沿用相同规则。',
 '点击对账单可打开对应单据，点击项目或价格与付款会在当前查账追账窗口上方打开价格弹窗；特殊结算项目改为打开特殊结算，关闭后继续查看原列表。四类项目一致。',
 '追账依次显示序号、客户经理、客户简称、子客户、计价/结算、对账单/合并/项目、总价/项目计费金额、付款状态、客户实际付款（各期累计）、付款差额（累计实付－应付）、说明、跟进次数、各跟进人次数和操作。跟进次数按客户累计，同一客户的多个结算单元会显示相同次数。',
 '字段设置可控制显示、隐藏及左右顺序；也可拖动表头。查账的账单月份／账期、填写情况默认隐藏。配置按模块和当前用户保存，恢复默认可还原。序号、操作等结构列始终保留。',
 '各业务字段表头提供筛选与排序；多个字段同时生效。付款状态支持多选。已部分付款包括定金与进度款；已付款（含部分）还包含全款；已付全款（仅有差额）只匹配确认全款但实付与应付有差额的记录，已付全款（含有差额）同时包含无差额和有差额的全款记录。进度款并不要求先付定金。',
 '项目搜索框位于表格上方左侧，右侧提供字段设置。说明列默认只显示第一个订单号及其说明；点击展开其余×个订单可查看其他订单，再点击收起其他订单恢复。查账与追账采用相同规则。客户金额小计默认折叠，点击标题查看明细。匹配客户、项目、结算单元、付款分类及开票金额与原金额小计统一放到表格下方，默认折叠；展开查看详情，币种分别统计，金额待补时显示不完整提示。',
 '系统列表可选每页10／20／50条。切换每页条数会校正页码并使用同一筛选条件加载数据；序号连续，例如每页20条时第二页从21开始。',
]}
export const financeProcessCompletenessHelp={id:'finance-process-completeness',group:'查账追款',title:'财务流程：查缺、统计口径与子订单定位',images:[...fourShots('process-filters','财务流程查询：常用条件和账单月份常驻'),...fourShots('process-advanced-conditions','高级筛选：单位、口径、翻译方向及单据设置'),...fourShots('process-children-expanded','展开后显示真实子订单资料'),...fourShots('process-missing-children','点击未填写数量查看并修改子订单'),...fourShots('process-units-none','计量单位完全不符的子订单'),...fourShots('process-statistics-partial','统计口径部分相符及修改入口')],paragraphs:[
 '财务流程查询区常驻客户经理、客户简称／项目、工作量、单价、有效对账单及账单月份。选用计量单位、同级统计口径、翻译方向、报价单需求、对账单需求和发票（是否含税）收在高级筛选内；点击确定生效，按钮显示启用数量。关闭保留已生效条件；清空高级条件只清除这六项，保留常用条件及账单月份。多个条件按同时满足查询。',
 '报价单、对账单的填写情况判断是否需要该单据的设置是否已填写；明确选择不需要也算已填写。发票相关填写情况判断含税／不含税计费设置是否已填写，不按是否已开票判断。',
 '母订单自身已有汇总数据时，仍检查下级子订单。只要有未填写，显示对应的子订单数量；点击可查看订单号、名称及缺少内容，并打开该子订单的填写表单。展开列表会显示各级真实子订单，填写保存后刷新状态。',
 '工作量一致性分别检查选用的计量单位及同级子订单登记的统计口径。集合完全一致为全部相符；存在共同口径但集合不同为部分相符；没有共同口径为完全不符。不同层级分别比较，未填写按缺项处理。',
 '完全不符和部分相符可分别筛选，点击相应提示能查看具体子订单及各自的单位或口径，并点击修改；不将不同母订单或不同层级的子订单混在一起比较。',
]}
export const additionalServicePricesHelp={id:'additional-service-prices',group:'价格与付款',title:'整理单价、排版单价与数量调整',images:[{src:'/help/20261206/translation-additional-fees-collapsed.png',alt:'笔译整理与排版费用默认折叠',caption:'笔译价格与付款：默认折叠，点击展开（演示数据）'},{src:'/help/20261206/translation-additional-fees-expanded.png',alt:'笔译费用展开',caption:'展开后可填写整理与排版单价、调整计费数量（演示数据）'},{src:'/help/20261206/additional-fees-manual-translation.png',alt:'笔译人工计费数量',caption:'财务主表的笔译费用小窗（演示数据）'}],paragraphs:[
 '仅笔译项目的价格与付款表单和财务主表单价区域保留整理单价、排版单价；口译、标注和招聘不再提供这两类单价入口。主表点击整理单价／排版单价打开填写小窗，保存后刷新当前项目。',
 '每项可填写单价金额、单位与货币；单位可选份／页，默认页，货币默认CNY。含税与不含税单价分别填写，不自动推算税率或换算货币；未填写的费用不计入。',
 '数量自动取当前订单工作量中对应的页数／份数，客户统计优先，无则采用我司统计。每项默认自动取量，也可将取量方式改为人工调整，填写独立计费数量；整理和排版可分别调整，不改订单工作量。切回自动取量后跟随最新工作量。零数量按零计算，缺少数量显示数量待补，不当作零费用。',
 '每项小计为单价乘对应数量，并按币种计入项目总价。子订单费用先计入本单，再随母订单正常汇总；不同币种分别累计。原有最终金额调整和折扣仍按原规则生效，整理、排版单价不覆盖翻译参考单价。',
 '返点人可选客户／子客户联系人，也可自行填写。返点选择已部分支付并登记已支付金额后，自动显示剩余未支付金额；按相同币种计算。',
]}
export const statementClassificationLayoutHelp={id:'statement-client-classification-layout',group:'对账与结算',title:'客户分类与拖动说明的位置',images:[{src:'/help/20261206/settlement-mode-switch-notice.png',alt:'切换结算模式后列出需重新生成的有效对账单',caption:'切换结算模式后列出需重新生成的有效对账单（演示数据）'},{src:'/help/20261206/settlement-mode-red-statements.png',alt:'有效与废除对账单显示结算模式变更红色提示',caption:'有效与废除对账单显示结算模式变更红色提示（演示数据）'},{"src": "/help/20261206/oral-special-workspace.png", "alt": "口译特殊结算工作区及项目筛选、字段设置", "caption": "口译特殊结算工作区及项目筛选、字段设置（演示数据）"},{"src": "/help/20261206/oral-special-inline-editor.png", "alt": "口译特殊结算复用笔译的放大编辑，保存仅修改本单", "caption": "口译特殊结算复用笔译的放大编辑，保存仅修改本单（演示数据）"},{"src": "/help/20261206/oral-special-invoices.png", "alt": "特殊结算发票页签按对账单登记与筛选", "caption": "特殊结算发票页签按对账单登记与筛选（演示数据）"},{"src": "/help/20261206/oral-special-invoice-editor.png", "alt": "选择开票需求、主体、状态及附件，原发票只读保留", "caption": "选择开票需求、主体、状态及附件，原发票只读保留（演示数据）"},{"src": "/help/20261206/oral-finance-menu-0.png", "alt": "特殊结算行统一显示特殊结算和修改记录", "caption": "特殊结算行统一显示特殊结算和修改记录（演示数据）"},{"src": "/help/20261206/oral-finance-menu-1.png", "alt": "口译普通财务操作菜单与笔译一致：价格与付款、对账单、发票、修改记录", "caption": "口译普通财务操作菜单与笔译一致：价格与付款、对账单、发票、修改记录（演示数据）"},...['options','selected'].map(kind=>({src:'/help/20261206/special-company-account-'+kind+'.png',alt:'笔译特殊结算收款账户',caption:'特殊结算可选择广州、深圳、上海公司主体或个人收款账户，选择后带入开户行、账户名和账号（演示数据）'})),...['translation','interpretation','annotation','recruitment'].map((module,index)=>shot('statement-classification-'+module,['笔译','口译','标注','招聘'][index]+'客户分类下方的说明和独立重置按钮')),shot('statement-default-settled','口译项目状态默认勾选已结款，重置恢复五项')],paragraphs:[
 '口译普通财务行操作与笔译一致：价格与付款、对账单、发票、修改记录；不再显示报价单操作，也不加子客户或合并结算前缀。特殊结算行显示特殊结算、修改记录，窗口分为特殊结算与特殊结算发票两个页签。标题栏客户经理按钮可选择本人、全部或指定多人，沿用客户部／销售部配置及主负责客户经理规则。',
 '笔译切换结算模式时，若项目已在有效对账单内，保存后会列出对应单据并提示重新生成。已生成的有效、废除及历史版本单据会显示红色提示，Excel、PDF也保留该提示；切换后新生成的单据不显示生成前的旧变更提示。旧单据的项目与金额不会因模式切换而自动重排。',
 '特殊结算客户项目区支持项目状态与关键词筛选、项目勾选、字段设置、预览和生成。单据展示区支持放大编辑、项目移除与恢复、历史版本、全部下载Excel、PDF及全部打印。放大编辑与笔译复用同一组件，只有本单快照改变，项目收费和普通发票不回写。',
 '特殊结算发票金额来自选定的特殊结算对账单，不使用项目主表金额替代。开具可登记是否需发票、开票主体、状态、附件，并查看原发票。开票需求保存对应账单和金额快照，回执发票登记回对应账单；单据废除或金额变化时须重新核对。',
 '笔译特殊结算的收款账户信息包含广州、深圳、上海三个公司主体及原有个人账户。点击请选择公司或个人收款信息，选择已完善的账户；需要更换时点击更换收款账户信息。账户资料来自财务设置，保存为该张对账单的快照，预览、Excel和PDF使用同一账户，不改变账单抬头或公司主体。公司账户资料未完善时不可选择，正式OA以外仍遵循原有资料访问限制。',
 '拖动客户的操作说明放在客户分类按钮正下方，便于核对需对账单／无需对账单的含义；并列打开与重置按钮之间留有间距。四类项目采用相同排列，小屏幕自动换行。',
 '口译对账单的项目状态默认勾选已成交待执行、进行中、已部分取消、已结束、已结款。可手动取消，清空表示全部状态，重置恢复这五项。其他项目类型原有包含已结款的查询范围保持有效。',
 '客户项目按生效后的结算设置归组：继承客户或子客户设置的项目，即使尚未单独保存完整的价格与付款资料，也应纳入同一结算范围。清空项目状态筛选后，同一子客户、同一项目月份、同一结算模式的项目均显示；系统不会为显示列表而修改项目原有财务数据。',
 '点击并列打开可同时查看两类客户；重置沿用本窗口原有的条件恢复规则。特殊结算仍显示独立结算说明，单内修改不回写普通项目收费。',
]}
export const interpretationCombinationLayoutHelp={id:'interpretation-combination-layout',group:'价格与付款',title:'口译组合单价：添加、分组标题与边框',images:[...['monthly','sub_client'].map(mode=>({src:'/help/20261206/oral-merged-payments-'+mode+'.png',alt:'口译合并结算费用及付款',caption:'费用汇总、合并订单明细和付款情况分区；支持全款、定金、中期款、尾款及付款修改记录（演示数据）'})),...['interpretation','annotation','recruitment'].flatMap(module=>['monthly','sub_client'].map(mode=>({src:'/help/20261206/settlement-tab-'+module+'-'+mode+'.png',alt:({interpretation:'口译',annotation:'标注',recruitment:'招聘'})[module]+'合并结算选项卡',caption:'多单／子客户合并模式显示对应页签，并加载该项目的结算范围（演示数据）'}))),...['monthly','sub_client','special'].map(mode=>({src:'/help/20261206/oral-settlement-tab-'+mode+'.png',alt:'口译结算选项卡',caption:'本订单情况旁显示对应结算模式，并在页签内查看（演示数据）'})),shot('interpretation-combinations-empty','组合单价区域与加班费采用同样边框，添加按钮在说明上方'),shot('interpretation-combinations-single','只有一组时，口译方向上方直接显示加粗的组合单价'),shot('interpretation-combinations-multiple','多个组合按组合单价1、2、3依次编号'),shot('combination-grand-total-hidden','只有一个组合填有税价时不显示合计框'),shot('combination-grand-total-card','两个组合均填写税价后显示加粗标题与独立合计边框'),shot('interpretation-arrangement-new','新增口译项目的译员组合单价、加班费独立加框'),shot('interpretation-arrangement-edit','编辑口译项目使用相同边框和组合标题，填写后自动计算小计')],paragraphs:[
 '口译子客户合并结算在价格与付款窗口显示第二个子客户合并结算页签，依次展示费用汇总、订单汇总含税／不含税总价、单据需求与计费口径核对、合并结算订单明细及付款情况。财务主表和已保存项目的编辑窗口均可查看这些区域；新增项目及未保存的收费修改需先保存。缺少计费金额时列出具体订单，点击可打开价格与付款补填；明细中的操作也可打开对应订单。继承子客户设置的项目按实际生效模式和账期参与汇总。',
 '在口译财务主表或价格与付款窗口主动切换结算模式后，该选择会明确保存，重新打开时不会被客户默认模式覆盖；未主动改变的继承设置继续随客户设置生效。',
 '口译、标注、招聘价格与付款窗口均按当前结算模式显示多单合并结算或子客户合并结算选项卡；切换可查看对应范围的项目、账单和付款情况。逐笔独立结算不显示第二个结算页签，未保存修改时先保存再加载结算范围。',
 '口译价格与付款中，选择多单合并结算、子客户合并结算或特殊结算后，本订单情况旁显示对应选项卡；可在页签内查看该模式的项目、账单及付款。逐笔独立结算只显示本订单情况。新增项目或有未保存修改时，先保存再查看结算范围。',
 '口译多单合并和子客户合并页签按笔译的结构展示费用汇总、合并结算订单明细、付款情况。含税、不含税和项目计费金额分别按币种汇总；金额不完整时提示待补。付款区域复用统一登记组件，支持全款、定金、中期款、尾款、付款凭证和付款修改记录。',
 '口译付款保存到对应的有效对账单；同一账期有多张有效对账单时，先选择付款对应对账单。没有有效对账单时，先通过打开对账单窗口生成，再登记付款。付款修改未保存时，离开页签、关闭窗口或切换付款对账单均有提醒。',
 '口译新增和编辑项目的译员安排区域同步直接显示组合单价，组合单价和加班费分别加框，使用相同的添加按钮、组标题编号、小计与不同组合合计规则。',
 '口译价格与付款中的组合单价区域用独立边框显示。添加组合单价按钮加粗并放在操作说明上方；点击后填写口译方向及单价、单位、工作量。',
 '仅有一个组合时标题为组合单价；增加第二个后，两组自动显示为组合单价1、组合单价2，继续增加依次编号。标题加粗并位于口译方向上方；删除组合后按当前顺序重新编号，只剩一个时恢复组合单价。',
 '同方向的月、周、天、半天、小时等单价仍通过新增不同单位单价填写，不会因此增加新的组合标题；计算与调整规则保持原样。',
 '不同组合单价合计用与加班费一致的独立边框，顶部标题加粗。只有存在至少两个组合，且至少两个不同组合分别填写了含税或不含税单价时才显示；同一组合填多个单位单价仍只算一个组合。0属于已填写，清空单价或移除组合后不再满足条件时自动隐藏。',
 '不含税和含税分别按各组合单价乘数量汇总，不同货币独立合计。组合内设置的折扣或调整先计入组合结果，右侧仍可填写合计层的折扣或调整后价格。',
]}
export function dec05RegressionHelp(path,title=''){
 const text=path+' '+title
 return [...(/annotation|标注/.test(text)?[annotationFinanceTableHelp]:[]),...(/设置|workbench|project|finance|统计/.test(text)?[currencyRateHelp]:[]),...(/统计|project/.test(text)?[statisticsDualTaxHelp]:[]),...(/finance|对账|价格|结算|查账|追账/.test(text)?[financeCustomerBorderHelp,financialWindowControlsHelp,financeLedgerFiltersHelp,financeProcessCompletenessHelp,additionalServicePricesHelp,interpretationCombinationLayoutHelp,statementClassificationLayoutHelp,invoiceWorkspaceHelp,financeAuditPeriodHelp,financeManagerDepartmentHelp,customerPrimaryManagerHelp]:[]),...(/chat|会话|聊天|消息/.test(text)?[chatRecoveryWindowHelp]:[])]
}
