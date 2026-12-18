const image=(name,caption)=>({src:`/help/20261206/${name}.png`,alt:caption,caption:caption+'（演示数据）'})

export const customerRegionsHelp={id:'customer-and-sub-client-regions',group:'客户资料',title:'客户／子客户基本信息、联系人和地域',
 paragraphs:[
  '客户与子客户的基本信息分别放在带边框的区域内，默认展开；编号、类型、简称、全称、两级领域、状态和开始合作时间集中填写。点击标题可收起。',
  '新老客户、客户联系人、客户地域（含子客户地域）均默认折叠，各有独立区域，点击标题展开；重新打开窗口恢复折叠。地域可填写国家、省份、地级市、区县、详细地址并查看完整地址，字段搜索可自动展开定位。子客户管理移到母客户编辑窗口基本信息右侧的独立选项卡。',
  '子客户窗口使用子客户简称、子客户全称、子客户类型和子客户联系人等名称，避免与母客户字段混淆；项目窗口中简称在左、全称在右。',
  '四类项目可选择已有子客户，或填写新子客户简称与选填全称。保存项目时关联或创建当前客户下的子客户；先选择母客户，再填写子客户。财务主表的子客户简称独立展示。',
 ],images:[image('client-basic-regions','客户基本信息默认展开'),image('client-contact-region','客户联系人与客户地域分区'),image('sub-client-basic-regions','子客户基本信息与独立字段名称'),image('sub-client-contact-region','子客户联系人与地域区域')]}

export const oralInvoiceAlignmentHelp={id:'oral-invoice-settlement-modes',group:'发票与结算',title:'口译发票：独立、多单合并及子客户合并',
 steps:[
  '在口译财务操作中点击“发票”，打开“发票开具”。独立结算直接显示是否需发票、项目计费金额、发票状态、说明和附件；客户开票信息默认折叠。',
  '多单合并及子客户合并先显示本期需开票项目的含税合计。每个项目一行显示订单号、项目名称、状态和金额；点击该行展开当前项目的发票表单，可同时展开多项。',
  '展开项目后查看口译组合单价与计价明细，登记状态、附件和备注并点击“保存发票”。只保存这一项目，不把它的状态或附件覆盖到其他合并项目。',
  '拖入发票附件后，需开票项目自动设为已开票并保存。点击“删除发票”会移除附件、保留文字备注，并将需开票项目改为未开票；修改记录保留原内容。无需开票时状态禁用。',
  '修改尚未保存时，关闭整个窗口会逐项检查已展开的编辑区。发送开票需求前先保存各项目的修改；需求和回执沿用现有开票流程。',
 ],images:['individual','monthly','sub_client'].map((mode,index)=>image('oral-invoice-'+mode,['口译独立结算发票表单','口译多单合并：金额汇总与逐项目开具','口译子客户合并：展开项目并保存发票'][index]))}

export const statementToolbarAlignmentHelp={id:'statement-generation-toolbar-layout',group:'对账与结算',title:'对账单生成工具栏与显示设置',
 paragraphs:[
  '客户项目上方第一行集中放项目月份、重置、查看历史对账单及合并月份。第二行放账单月份、选择账期、对账单预览、生成／再次生成、查看历史版本和显示设置。',
  '在生成按钮旁的「显示设置」选择客户名称、子客户和显示栏目。小数位数在客户档案的「财务信息 → 客户财务设置」中调整，预览、打印和导出同步使用。重复的“客户名 · 月份 · 结算模式”标题已移除。',
  '口译、标注、招聘使用同一工具栏；口译的方向、组合单价和工作量继续按口译规则填写。普通、特殊结算导出只允许当前结算范围中的有效对账单。',
  '特殊结算窗口不再设独立发票页；点击管理标题旁的发票按钮，以弹窗打开统一发票窗口，默认筛选特殊结算，筛选可清除。关闭前核对未保存的单据、付款和发票修改。',
 ],images:[...['interpretation','annotation','recruitment'].map((module,index)=>image('statement-toolbar-'+module,['口译对账单三行工具栏','标注对账单三行工具栏','招聘对账单三行工具栏'][index])),image('statement-toolbar-settings-interpretation','生成按钮旁打开显示设置')]}

export const interpreterCostSummaryHelp={id:'interpreter-assignment-cost-summary',group:'口译安排',title:'译员费用小计与全部译员费用合计',
 paragraphs:[
  '每位译员下方的费用小计包含该译员所有组合单价和加班费；安排底部的全部译员费用合计累加各人小计，加班费不重复计算。',
  '不含税、含税分别汇总，不同货币分别显示。修改单价、数量、加班费或删除译员后实时重算；未填写金额显示待补，不把未知金额当作零。',
 ],images:[image('interpreter-cost-summary','全部译员费用合计，按币种和含税／不含税分别汇总'),image('interpreter-cost-summary-mobile','小屏下查看译员费用合计')]}
