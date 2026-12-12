import {financeManagerLoadingHelp,financeManagerShot} from './dec08LateHelp.js'
const modules=['translation','interpretation','annotation','recruitment']
const names=['笔译','口译','标注','招聘']
const shot=(name,caption)=>({src:`/help/20261208/${name}.png`,alt:caption,caption:`${caption}（实际组件、演示数据，点击放大）`})
const four=(name,caption)=>modules.map((module,index)=>shot(`${name}-${module}`,`${names[index]}：${caption}`))

export const dec08FinanceIntegrationHelp=[
 financeManagerLoadingHelp,
 {id:'dec08-finance-table-layout',group:'财务主表',title:'新版财务主表：字段顺序、客户单据与订单详情',paragraphs:[
  '四类财务主表将客户简称及客户经理／项目登记经理提前到订单号之后，随后显示项目名称、状态、语言方向、计价方式、结算模式、客户单据、账单月份、客户单价、工作量统计、总价／项目金额、内部／客户说明、付款和操作。标注另保留客户单价（初步）作为报价来源。字段设置可恢复默认字段组合；已自行选择的栏目仍保留。',
  '口译、标注、招聘点击蓝色订单号打开详情小窗；不再需要独立的查看详情列。小窗内可核对两种经理、语言方向、单据需求、金额及付款，长内容在小窗内滚动。序号跨页连续。',
  '招聘语言方向读取项目管理登记的外语／翻译方向，可同时显示单语种和翻译方向。招聘不再保留客户单价（项目管理）列，财务收费在客户单价列维护，工作量统计以人数展示。',
  '口译、标注、招聘客户单据采用与笔译相同的报价单、对账单需求勾选和发票口径选择；修改后保存到对应项目收费记录。是否需要单据与是否已经生成、开具单据是不同信息。',
  '内部／客户说明保留文字及截图、文件入口；粘贴截图的操作提示默认折叠。笔译只有一个翻译方向时，不再在客户单价上方重复显示方向标题；多个方向仍分别显示。',
 ],images:[shot('latest-translation-columns','笔译主表前部字段'),shot('latest-translation-columns-right','笔译客户单价、工作量与金额'),shot('latest-interpretation-columns','口译主表新顺序'),shot('latest-interpretation-order-detail','点击口译订单号查看详情'),shot('latest-interpretation-documents','口译客户单据直接填写'),shot('annotation-finance-columns','标注主表新顺序及报价来源'),shot('annotation-finance-order-detail','标注订单详情'),shot('recruitment-finance-columns','招聘语言方向及人数列'),shot('recruitment-finance-order-detail','招聘订单号详情')]},
 {id:'dec08-finance-inline-prices',group:'价格与付款',title:'标注、招聘直接在主表维护客户单价与工作量',steps:[
  '在客户单价列直接填写收费明细，可增加或移除明细、选择类型、货币、单位及含税／不含税单价。无需先打开价格与付款窗口。明细内不再重复填写总价；对应数量放在工作量统计列。',
  '标注在工作量统计列填写各明细的验收工作量。单价与数量使用同一份收费记录，离开输入框或选择后自动保存，价格窗口新增明细与主表双向读取同一结果。',
  '招聘薪资倍数从已入职候选人薪资分组自动带出。薪资金额和人数为灰底引用值；可以选择月薪／年薪并修改倍数。点击姓名进入候选人窗口，点击人数查看该组人选。同一候选人只采用一种薪资计费一次。',
  '实际单价、单位、货币或数量变化后，重新按当前明细计算；原明细上的旧小计覆盖不再遮住新计算。项目层的折扣和调整后金额仍需另行核对。',
  '保存失败或其他人同时修改时保留当前输入并提示，不用旧响应覆盖新输入。确认放弃本次输入并重新读取后，才以服务器记录替换。打开其他收费窗口前会先等待当前保存完成。',
 ],images:[shot('latest-inline-price-annotation','标注客户单价内嵌编辑与新增明细'),shot('latest-inline-workload-annotation','标注对应验收工作量'),shot('latest-inline-price-window-annotation','价格窗口读取主表保存后的税价'),shot('latest-inline-price-recruitment','招聘固定金额明细'),shot('latest-inline-workload-recruitment','招聘人数工作量'),shot('latest-inline-price-window-recruitment','招聘价格窗口与主表同步'),shot('latest-inline-salary-recruitment','招聘薪资类型及候选人'),shot('latest-inline-people-recruitment','薪资组对应入职人数')]},
 {id:'dec08-finance-combined-amounts',group:'金额与统计',title:'总价／项目金额合并展示，区分计费金额与统计金额',paragraphs:[
  '原来并排的含税总价、不含税总价和项目金额改为一个总价／项目金额区域。上方选择显示含税或不含税，下方查看自动计算金额及对应折扣、调整后金额，底部保留项目金额。缺少单价或数量时显示待计算或待补，不将空值当成0。',
  '打开订单时，只有一边填了金额就先显示这一边，0 也算已填写。两边都有金额或都未填写时，已设置计费口径的窗口按该口径显示。可在「总价选项卡及项目金额联动」查看示例。',
  '显示含税／不含税只切换查看口径，不修改单价、发票需求或实际计费口径。两种税价的折扣及手工调整分别保存；不同货币分别显示，不能直接相加。',
  '项目计费金额用于按当前结算及计费口径核对付款；数据统计中的项目金额沿用统计口径。查看统计金额时仍可区分含税与不含税，不用付款金额代替统计金额。',
  '财务主表、价格与付款、合并费用汇总、对账项目明细、查账、付款及营收订单明细等使用相同的金额展示结构。数据统计表格合并税价栏后，金额筛选、排序和点击明细跟随当前所选显示口径。',
 ],images:[...four('latest-amount','总价／项目金额与税价切换'),shot('latest-statistics-amount','数据统计金额栏切换含税／不含税')]},
 {id:'dec08-finance-direct-pricing',group:'计价方式',title:'在主表直接切换工作量、固定收费与子订单汇总',steps:[
  '口译、标注、招聘与笔译一样，在计价方式字段直接选择工作量、固定收费或子订单汇总。涉及已有收费资料时先查看切换提示并确认。没有可汇总子订单时，不能选择子订单汇总。',
  '工作量按单价乘数量计算。招聘按招聘方式展示人数：薪资倍数按已入职候选人分组，固定金额按当前固定收费记录处理，不套用笔译字数。',
  '固定收费按填写金额计费，不再乘人数或其他工作量，也不自动叠加子订单金额。子订单汇总则读取子订单收费结果，不能把两种模式的金额重复计入。',
  '切换后核对客户单价、工作量、总价及结算范围。历史生成的单据保留原快照，不能用主表模式变化代替重新生成单据。',
 ],images:['interpretation','annotation','recruitment'].flatMap((module,index)=>[shot(`latest-pricing-mode-${module}`,`${names[index+1]}主表计价方式选择`),shot(`latest-pricing-confirm-${module}`,`${names[index+1]}切换计价方式确认`)])},
 {id:'dec08-finance-payment-tabs',group:'付款登记',title:'标注、招聘付款情况随结算模式显示',paragraphs:[
  '逐笔独立结算在价格与付款的本订单情况页登记付款。多单合并结算和子客户合并结算在第二个对应合并结算页查看费用汇总、订单明细和付款情况。',
  '登记定金、全款等付款信息前，核对该结算范围及其计费合计；全款或尾款使用同一汇总金额核对。正在编辑的合并付款不会因主表刷新而被旧结果覆盖。保存后主表与价格窗口读取同一付款记录。',
  '特殊结算的付款在特殊结算窗口维护，项目行不再另开普通价格与付款，避免同时在两个结算范围登记。',
 ],images:['annotation','recruitment'].flatMap((module,index)=>['individual','monthly','sub_client'].map((mode,i)=>shot(`latest-payment-${module}-${mode}`,`${names[index+2]}${['逐笔独立结算','多单合并结算','子客户合并结算'][i]}付款区域`)))},
 {id:'dec08-special-settlement-regions',group:'特殊结算',title:'特殊结算：客户项目内展示对账单，付款另设区域',steps:[
  '特殊结算窗口展开客户项目，先筛选或勾选项目、设置账单月份，再预览或生成对账单。生成的对账单展示在该客户项目区域内，与普通对账单窗口的区域结构一致。',
  '付款情况位于客户项目区域下方，单独用边框区分。收起项目区域不影响查看付款；保存付款前核对当前客户、月份和原始计费合计。四类项目采用相同布局。',
  '在特殊结算管理标题旁或客户区域点击发票，以弹窗打开与财务顶部相同的发票窗口，默认筛选特殊结算。可清除筛选或改为普通结算，其他查询功能相同，不跳转页面。',
  '特殊结算项目行只提供特殊结算，和普通价格与付款、对账单、发票入口相互排斥。普通结算行不提供特殊结算。页面顶部的跨项目管理入口仍保留。',
 ],images:[...four('latest-special-projects','客户项目与对账单展示'),...four('latest-special-payment','独立边框的付款情况'),...['translation','interpretation','annotation','recruitment'].map((module,index)=>({src:`/help/20261211/special-${module}-invoice-filter.png`,alt:names[index]+'统一发票窗口的特殊结算筛选',caption:'统一发票弹窗：默认筛选特殊结算，可清除（演示数据）'}))]},
 {id:'dec08-business-quotation-entry',group:'报价单与发票',title:'标注、招聘顶部报价单与四类发票入口',paragraphs:[
  '四类财务主表顶部原开具按钮统一命名为发票。标注、招聘顶部新增报价单入口，可按本项目实际收费明细预览、生成并管理报价单，不套用笔译的字数或翻译方向计费。',
  '标注报价单使用标注类型、单位、单价及验收数量；招聘使用固定金额或候选人薪资倍数、人数组合。报价单保留独立版本快照，重新生成前核对客户、货币、税价及数量。未填写金额仍需补齐，不能把缺失值当作0。',
 ],images:[shot('latest-quotation-annotation','标注报价单窗口'),shot('latest-quotation-recruitment','招聘报价单窗口')]},
 {id:'dec08-finance-process-filter',group:'查账追账',title:'查账、追账与财务流程：列顺序、筛选排序及稀疏虚线',paragraphs:[
  '查账与追账默认将客户经理放在序号后的第二列。追账增加计价／结算字段，可按与查账相同的方式核对结算模式及计价来源。已有默认字段顺序会升级；自行配置的字段仍可在字段设置调整。',
  '财务流程各业务字段表头增加筛选和排序。单价条件可选含税已填、不含税已填、全部已填、未填写；含税和不含税分别检查，金额0视为已填写。多条价格或子订单需要相应口径全部完整，不能仅一条填了就判断整单已填。',
  '同一客户内部的结算单元之间使用更稀疏的虚线，线段之间留较大空白；不同客户之间保留实线。查账、追账、财务流程及四类项目一致，不将所有表格边界改成虚线。',
 ],images:[...four('latest-process-price-filter','财务流程单价口径筛选'),shot('latest-border-audit','查账第二列客户经理与同客户虚线'),shot('latest-border-collection','追账计价／结算及稀疏虚线'),shot('latest-border-process','财务流程表头筛选排序')]},
 {id:'dec08-finance-manager-roles',group:'客户经理',title:'客户经理与项目登记经理的区别和筛选关系',paragraphs:[
  '主表客户经理指客户主负责人；项目登记经理指项目记录中的登记经理。客户主负责人和项目登记经理可能相同，也可能不同；列名统一为客户经理／项目登记经理，有两位时同时展示。',
  '按客户主负责人（含非客户主负责人登记的项目）表示按客户归属查找，同时包含其他人登记给该客户的项目。非客户主负责人不是另一种独立人员角色；例如客户主负责人是甲、项目登记经理是乙，乙登记的该项目仍在甲的客户归属范围内。',
  '仅项目登记经理按项目登记归属查找；客户主负责人或项目登记经理表示任一身份匹配，同一项目不重复。三种筛选只控制显示，不修改实际归属。财务查询窗口保留客户经理按钮，下面提示“客户经理默认为客户主负责人”，不再重复显示客户主负责人名单。',
 ],images:[financeManagerShot('translation','main')]},
 {id:'dec08-price-window-layout-history',group:'价格与付款',title:'价格窗口布局与默认折叠调整记录',paragraphs:[
  '四类项目价格窗口中，账单月份／账期信息移到计价方式上方；计价方式放在结算模式的下方。先核对结算范围和账期，再填写单价及工作量。',
  '项目没有关联子客户时不显示空的子客户结算设置；有关联时按对应子客户显示设置，不将客户及子客户的参数混用。',
  '笔译价格窗口调整记录默认折叠；口译、标注、招聘点击“修改记录”打开独立财务修改记录窗口，展开每条记录对照修改前后内容。',
 ],images:[...four('latest-price-layout','账期、结算模式和计价方式布局'),...['interpretation','annotation','recruitment'].map((module,index)=>shot(`latest-history-collapsed-${module}`,`${names[index+1]}调整记录默认折叠`))]},
]
