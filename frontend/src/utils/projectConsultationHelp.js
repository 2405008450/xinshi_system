export const projectConsultationHelp={
  id:'project-linked-consultation-dialog',group:'项目与咨询',title:'在项目窗口查看关联咨询',
  steps:[
    '在笔译、口译、标注或招聘项目窗口点击已关联的EQ咨询编号，在菜单中选择“查看关联咨询”。',
    '关联咨询详情在当前页面的独立弹窗中打开，显示咨询、客户、关联项目和跟进资料；不会跳到新咨询列表，也不会关闭项目窗口。',
    '点击“关闭”返回原项目窗口，继续填写未保存内容。加载失败时可在弹窗内重试；关闭后再次打开会重新读取咨询资料。',
  ],images:[{src:'/help/20261206/project-linked-consultation-dialog.png',alt:'项目窗口内打开关联咨询详情',caption:'查看关联咨询：详情弹窗覆盖在原项目窗口上，关闭后继续填写项目（演示数据）。'}],
}
export const interpretationEntryCleanupHelp={
  id:'interpretation-entry-fields',group:'项目录入',title:'口译项目：工作内容与需求发布',
  paragraphs:[
    '口译项目新增、编辑窗口已移除“口译内容”“发圈请求”“资源请求”三个旧填写项。项目的具体内容继续在工作内容及现有业务字段中维护。',
    '“需求发布”继续提供生成和人工修改，原“发圈请求”与它共用内容，因此去掉重复录入；列表字段设置中也统一显示为“需求发布”。',
    '人才资源需求继续通过已有的资源需求业务入口登记，不再使用被移除的“资源请求”文本框。移除旧入口不会删除历史业务数据。',
  ],
}
