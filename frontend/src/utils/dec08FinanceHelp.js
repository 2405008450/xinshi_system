import {dec08InvoiceHelp} from './dec08InvoiceHelp.js'
import {dec08StatementAlignmentHelp} from './dec08StatementAlignmentHelp.js'
import {dec08FinanceIntegrationHelp} from './dec08FinanceIntegrationHelp.js'
const shot=(name,caption)=>({src:`/help/20261208/${name}.png`,alt:caption,caption:`${caption}（真实组件、演示数据，点击放大）`})

export const recruitmentSourceHelp={id:'recruitment-custom-resume-source',group:'招聘与候选人',title:'在新增、编辑候选人时自定义简历来源',images:[shot('resume-source-editor','候选人编辑窗口中的简历来源'),shot('resume-source-custom','自定义添加来源：保存并选用')],steps:[
 '在简历人选跟进情况表点击新增候选人或编辑，展开简历来源下拉，选择自定义添加。',
 '填写1～100字的来源名称，点击保存并选用。新来源保存到共用名单，同时选入当前候选人表单；候选人其他修改仍需点击表单保存。',
 '已有同名来源会复用，不重复建立。点击取消或添加失败时保留原选择，可再次添加；来源名称为空时不能保存。',
]}

export const recruitmentLinkedSalaryHelp={id:'recruitment-salary-pricing',group:'招聘与财务',title:'按已入职候选人薪资自动分组计费',images:[shot('salary-groups','薪资类型分组：金额自动引用，倍数可修改'),shot('salary-person-period','同一候选人选择月薪或年薪，只计费一次'),shot('salary-candidate-window','点击姓名打开原候选人跟进窗口，保存薪资'),shot('salary-finance-count','财务主表按薪资类型显示单价和人数'),shot('salary-group-candidates','点击人数只查看该薪资组对应的人选')],steps:[
 '先到简历人选跟进情况表，在候选人下方展开月薪／年薪，填写金额、货币并保存薪资。月薪、年薪分别登记，不自动按12个月换算。',
 '只计已填写实际入职日期或状态为已入职的人选。未入职人选不进入当前薪资倍数计费；没有符合条件的人选时提示先登记入职资料。',
 '进入价格与付款，选择薪资倍数。系统按薪资类型、金额、货币和倍数自动分组，显示薪资类型1、2等；薪资和人数为灰底引用字段，各组倍数可分别填写。相同薪资的人选可合并计数，不同货币分别合计。',
 '同一候选人同时填了月薪和年薪时，在姓名旁选择本次采用哪一种；每人只计费一次。也可通过组内月薪／年薪选项调整该组口径，缺少所选薪资时先补填。',
 '点击姓名打开候选人跟进窗口，修改后点击保存薪资，当前计价区重新读取薪资并更新分组及金额。财务主表点击人数，可查看该组对应的人选；不会跳离财务页面。',
 '每人单价＝所选薪资×倍数，每组小计＝每人单价×该组入职人数。按当前含税／不含税口径计费，保存并记录后核对主表、对账单和开票金额。零薪资或零倍数有效；未填写与0不同。',
],paragraphs:['固定金额模式保留原有方式。旧项目未建立候选人关联的历史收费保持兼容读取；建立候选人关联后按上述已入职人选资料派生，不把候选人姓名、实际薪资或标识同步到客户参考价库。']}

export const dec08FinanceHelp=[
 ...dec08InvoiceHelp,
 ...dec08StatementAlignmentHelp,
 ...dec08FinanceIntegrationHelp,
 {id:'finance-mode-exclusive-actions',group:'财务入口',title:'按结算模式显示特殊结算或普通单据入口',images:[shot('finance-menu-translation-individual','笔译普通结算行菜单'),shot('finance-menu-translation-special','笔译特殊结算行菜单'),shot('finance-menu-interpretation-individual','口译普通结算行菜单'),shot('finance-menu-interpretation-special','口译特殊结算行菜单'),shot('finance-menu-annotation-individual','标注普通结算行菜单'),shot('finance-menu-annotation-special','标注特殊结算行菜单'),shot('finance-menu-recruitment-individual','招聘普通结算行菜单'),shot('finance-menu-recruitment-special','招聘特殊结算行菜单')],steps:[
  '在四类项目财务主表的对应行点击操作。普通模式提供对账单和发票／开票需求，不显示特殊结算。',
  '实际生效模式为特殊结算时，该行只显示特殊结算入口，不再并列普通价格与付款、对账单、发票入口；付款在特殊结算窗口维护。随母订单结算的项目按继承后的实际模式判断。',
  '进入特殊结算后维护单据与付款；点击发票按钮打开统一发票弹窗，默认筛选特殊结算，可清除或更改筛选。页面顶部用于查看多个项目的统一管理入口仍保留，不受单行模式互斥影响。',
 ]},
 {id:'statement-customer-project-invoice',group:'对账与开票',title:'在对账单的客户项目行直接打开发票',images:[shot('statement-invoice-entry-translation','笔译客户项目：右侧操作列发票按钮'),shot('statement-invoice-window-translation','笔译对应项目的发票开具窗口'),shot('statement-invoice-entry-interpretation','口译客户项目：价格与付款旁的发票按钮'),shot('statement-invoice-window-interpretation','口译对应项目的开票窗口'),shot('statement-invoice-entry-annotation','标注客户项目发票入口'),shot('statement-invoice-window-annotation','标注对应项目的开票窗口'),shot('statement-invoice-entry-recruitment','招聘客户项目发票入口'),shot('statement-invoice-window-recruitment','招聘对应项目的开票窗口')],steps:[
  '展开对账单窗口的客户项目或子客户项目区域，在对应行右侧操作列点击发票。该按钮独立于字段设置，不必先勾选报价单／对账单／发票栏目。',
  '系统打开该项目实际结算范围的开票窗口，保留原对账单页面、客户和月份范围。随母订单结算时使用实际计费母订单，合并结算沿用其开票汇总规则。',
  '核对项目、客户、含税开票金额及开票需求后再保存。特殊结算仍使用其独立开票规则；查看和修改受原有权限控制。关闭开票窗口后继续处理原对账单。',
 ]},
 {id:'recruitment-statement-salary-rows',group:'招聘与对账',title:'招聘对账单：需求日期、职位名称与入职人数／计价方式',images:[shot('salary-statement','招聘对账单预览：按月薪／年薪类型分行'),shot('salary-special-statement','招聘特殊结算预览使用相同栏目')],paragraphs:[
  '招聘普通对账单、特殊结算及对应预览、放大编辑和导出，栏目名称统一为需求日期、职位名称、入职人数／计价方式。职位名称引用招聘项目登记的职位。',
  '不同薪资类型分成不同的行，显示本组入职人数、月薪×倍数或年薪×倍数、对应每人单价及小计。Excel、PDF和预览使用同一分行数据；跨货币不直接相加。',
  '修改候选人薪资或计费类型后先保存并核对；已经生成且保留快照的单据，应重新生成后再核对新分组，历史版本保留原生成内容。',
 ]},
 {id:'business-finance-tax-total-column',group:'财务主表',title:'标注、招聘的单价、总价与价格窗口同步',images:[shot('latest-inline-price-annotation','标注主表直接编辑客户单价'),shot('latest-inline-price-window-annotation','标注价格窗口读取对应税价'),shot('latest-inline-price-recruitment','招聘固定金额明细'),shot('latest-amount-recruitment','招聘总价与项目金额')],paragraphs:['客户单价细化已改名客户单价，主表内直接维护明细；对应数量在工作量统计列填写。主表与价格与付款窗口使用同一收费记录，自动保存完成后同步显示。含税和不含税总价合并为总价／项目金额区域，切换只控制展示，不改变实际计费口径。']},
 {id:'business-invoice-notification-module',group:'开票通知',title:'标注、招聘开票通知按实际项目类型显示',paragraphs:['开票需求发送、收到、开票完成及发票收讫的标题，分别显示口译、标注或招聘，不再把标注／招聘统称为口译。打开通知后仍核对客户、账单月份、订单及处理内容。','旧通知按关联需求的实际模块修正展示，不因此重写历史通知或重复发送开票需求。']},
]
