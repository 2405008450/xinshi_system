export const financeCustomerBorderHelp={id:'finance-customer-border-lines',group:'查账与追账',title:'客户分组：内部虚线、客户之间实线',images:[
  ...['translation','interpretation','annotation','recruitment'].map((module,index)=>({src:`/help/20261206/customer-borders-audit-${module}.png`,alt:['笔译','口译','标注','招聘'][index]+'查账客户分隔线',caption:'同一客户的多行用灰色虚线，不同客户之间用实线；合并客户字段的底边也保持实线（演示数据）'})),
  {src:'/help/20261206/customer-borders-collection-translation.png',alt:'追账客户分隔线',caption:'追账复用相同边框规则，客户内部虚线、客户边界实线（演示数据）'},
  ...['translation','interpretation','annotation','recruitment'].map((module,index)=>({src:`/help/20261206/customer-borders-process-${module}.png`,alt:['笔译','口译','标注','招聘'][index]+'财务流程客户分隔线',caption:'流程表按当前可见行识别客户，展开子订单后仍按客户边界区分线型（演示数据）'})),
],paragraphs:[
  '查账、追账、财务流程查询均按客户ID区分：相邻两行属于同一客户时用灰色虚线；客户之间及当前页末尾使用实线。不同客户即使同名，也不会被误认为同一组。',
  '合并客户、子客户单元格按实际跨越的末行判断底边；分页、筛选和子订单展开后按当前显示数据重新计算。未关联客户的独立记录之间保留实线。四类项目均适用。',
]}
