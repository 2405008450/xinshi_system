const image=(name,caption)=>({src:`/help/20261202/${name}.jpg`,alt:caption,caption:`${caption}（当前组件，演示数据；点击放大）`})

export const morningConsultationHelp={id:'dec02-consultation-directions',title:'临时订单显示方向并按方向拆单',images:[image('consultation-direction-orders','母订单与各翻译方向子订单')],steps:[
 '在新咨询填写多个翻译方向后，下方临时订单表同时显示母订单及翻译方向，并按方向拆出子订单。',
 '子订单本身填写多个方向时，继续拆为对应方向的子子订单。核对每行订单号、文件名、方向及工作量后再确认建项。',
 '调整方向的排列顺序时，已填工作量跟随原方向保留，避免错配到另一个方向。',
]}
export const morningFinanceHelp={id:'dec02-common-statement-settings',title:'四类项目共用公司资料与月份合并',images:[{src:'/help/20261204/collection-account-groups.png',alt:'三个公司账户分组',caption:'财务设置→收款账户管理→公司账户信息（演示数据）'}],paragraphs:[
 '财务管理→设置中，公司账户信息、公章和Logo分别在收款账户管理、公司印章管理、公司Logo维护。三个主体分别展开或点击按钮切换，不用下拉。四类项目沿用相同主体的数据绑定；原对账单设置入口保留为空。',
 '新生成账单读取对应主体的设置；已有账单不会因为本次改动被批量修改，需要时在单据中使用更新账户/印章。William 本机仅显示说明，账户与印章维护仍在正式系统进行。',
 '笔译对账单已有合并月份入口；招聘可选择多个月份及至少两份有效账单，再合并月份／所选账单。合并后保留原单历史，避免把原单与新合并单重复结算。',
]}
export const morningProjectContextHelp={id:'dec02-project-conversation-fields',title:'项目带入会话的资料与当前详情',paragraphs:[
 '笔译、口译、标注、招聘项目发送到会话时，同时带入服务内容、客户单号／项目标识及已填写的子客户信息；子客户联系人联系方式继续遵循原有权限，不因发送会话而扩大可见范围。',
 '历史消息保留发送时的资料。需要查看当前项目字段时，点击会话左上角项目详情；这与回看历史发送内容分别用于核对当前资料和当时记录。',
]}
export const morningDevelopmentHelp={id:'dec02-development-report-draft',title:'资源开拓日报保存到工作报告草稿',images:[image('development-report-draft','填写工作时间、完成情况后保存到所选日期的工作报告草稿')],steps:[
 '打开资源开拓的工作报告，核对日期、开拓人员和工作时间段，填写完成情况及说明，点击保存到工作报告草稿。',
 '保存后在相同日期的工作报告中查看。重复保存更新同一条开拓汇总，保留其他手填任务，不重复追加。保存草稿不等于确认或发送报告。',
 '“登记成功”统计所选人员当天已保存的开拓记录。“已添加微信或企微”只统计其中跟进状态为“已添加”的记录。同一条记录两个渠道都已添加也只计一次。',
 '若该日期工作报告已确认或发送，会提示每日工作已保存，但不覆盖原报告。',
]}
export const morningDepartmentHelp={id:'dec02-workbench-department-order',title:'工作台列表按部门与人员排列',images:[image('workbench-departments','先按部门分组，再显示部门内人员；分页保留相同顺序')],paragraphs:[
 '工作台相关工作报告与人员统计列表先按部门排列，部门内按人员排列；切换分页继续沿用相同顺序。未分配部门的人员以相应分组显示。',
 '聊天中的排班与考勤团队概览可按部门筛选。同一人员同一班次及时段合并显示适用日期，每页可选10、20、50条。',
]}
export const morningAttendanceHelp={id:'dec02-attendance-amendments',title:'四类考勤申请的一次修改与完整历史',images:[image('attendance-amend-records','申请记录显示剩余机会、修改一次和查看详情'),image('attendance-amend-editor','核对时间与事由后确认修改并保留记录'),image('attendance-amend-history','查看修改前后内容、修改人和时间'),image('temporary-shift-amend','临时调班恢复正式排班也计入唯一修改机会')],steps:[
 '延迟上班、请假、调休提交后，可在相应申请记录中点击修改一次。记录显示剩余1次或已使用；成功保存后不能再次修改。取消或保存失败不会消耗机会。',
 '修改窗口中核对时间及申请事由，点击确认修改并保留记录。系统重新核算相关考勤；调休会重新检查可用额度，并先释放原申请自己的预留额度。调休修改仍需在电脑版操作。',
 '点击记录中的查看详情，可以核对原申请、修改后的时间和事由，以及修改人和修改时间；行政查看入口保留查看资格，不授予代替本人修改的能力。',
 '临时调班首次确认后还可修改一次，恢复当前正式排班也消耗这一次机会。本日调整记录保留原班次、调整后班次、调整原因、人员和时间。只重算本人当日相关考勤，原始打卡记录保留，不更改长期排班。',
]}
export const morningSections=[morningConsultationHelp,morningFinanceHelp,morningProjectContextHelp,morningDevelopmentHelp,morningDepartmentHelp,morningAttendanceHelp]
export function morningHelpFor(path='',title=''){
 const value=path+' '+title,sections=[]
 if(/consultation|咨询/.test(value))sections.push(morningConsultationHelp)
 if(/finance|statement|财务|对账单/.test(value))sections.push(morningFinanceHelp)
 if(/project|项目|chat|会话|沟通/.test(value))sections.push(morningProjectContextHelp)
 if(/resource|开拓|workbench|工作台|工作报告/.test(value))sections.push(morningDevelopmentHelp,morningDepartmentHelp)
 if(/attendance|workbench|考勤|排班|请假|调休|延迟上班|调班|工作台/.test(value))sections.push(morningAttendanceHelp)
 return sections
}
