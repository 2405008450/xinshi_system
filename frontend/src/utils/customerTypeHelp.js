import { CUSTOMER_TYPE_GUIDANCE, CUSTOMER_TYPE_RELATIONS } from './customerTypes.js'

export const customerTypeHelp = {
  id: 'customer-type-options', group: '客户资料', title: '客户类型的选项区别与关联',
  paragraphs: [
    '客户类型填写框下方提供“客户类型：选项区别与关联说明”，默认折叠，点击展开/收起。客户管理的母客户和子客户、新咨询的临时笔译订单、笔译项目新增/编辑窗口均使用同一份说明。其他项目需要维护客户类型时，从客户管理入口修改对应客户档案。',
    ...CUSTOMER_TYPE_GUIDANCE.map(item => `${item.type}：${item.description}`),
    ...CUSTOMER_TYPE_RELATIONS,
  ],
  images: [
    {src:'/help/20261203/customer-type-hint-collapsed.png',alt:'客户类型填写框下方的折叠说明',caption:'填写框下方默认折叠，保留表单空间（演示数据）。'},
    {src:'/help/20261203/customer-type-hint-expanded.png',alt:'展开客户类型选项区别与关联说明',caption:'点击展开后查看六类选项的区别、交叉关系及档案关联（演示数据）。'},
  ],
}
