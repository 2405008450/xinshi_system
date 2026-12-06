const shot=(name,caption)=>({src:`/help/20261205/${name}.png`,alt:caption,caption})
export const invoiceWorkspaceHelp={id:'invoice-workspace-status',group:'发票开具',title:'项目状态筛选与开具入口',images:[shot('invoice-project-status-defaults','口译发票项目状态默认五项，可多选、清空，重置恢复默认'),shot('delegated-invoice-issue','代开发票列表点击开具，打开原有代开表单'),...['translation','interpretation','annotation','recruitment'].map((module,index)=>shot('statement-tools-'+module,['笔译','口译','标注','招聘'][index]+'生成后的对账单移除重复预览入口，保留修改、账期与导出'))],paragraphs:[
 '发票窗口标题为发票开具，操作列点击开具打开本项目的开票表单；代开发票列表的操作入口也显示开具。',
 '口译项目状态默认勾选已成交待执行、进行中、已部分取消、已结束、已结款。同一状态字段多选按任一匹配，其他条件同时满足；清空表示全部状态，重置恢复五项。笔译、标注、招聘可按自身项目状态目录多选。',
 '含税开票金额读取项目财务数据中的含税总价，与财务主表、价格与付款共用收费数据。修改收费后保存，并重新查询发票列表查看更新金额；含税金额未完整填写时显示待填写，不以零替代。',
 '代开发票是独立登记的代开项目，其开票金额在代开表单中填写。',
 '生成后的单据下方直接显示对账单，移除单内工具栏重复的对账单预览按钮。客户项目区域的生成前预览仍可使用；预览不会生成或保存新对账单。',
]}
