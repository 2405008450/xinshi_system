const shot=(name,caption)=>({src:`/help/20261210/${name}.png`,alt:caption,caption:caption+'（实际组件、演示数据，点击放大）'})

export const chatWindowResizeHelp={
 id:'chat-window-free-resize',group:'收藏与窗口',title:'聊天窗口四边与四角缩放，包括小窗',
 paragraphs:[
  '普通聊天窗口和小窗均可拖动上、下、左、右边缘调整大小，也可拖动四角同时调整宽高。靠近边缘时鼠标变为缩放箭头；拖动标题栏空白处则移动窗口。',
  '工作区右侧和底部的缩放边框位于聊天内容之上，输入框或正文不会遮住缩放入口。调整后可继续查看会话列表、聊天内容和操作按钮；窗口不能被缩放到浏览器视口之外。',
  '平铺的小窗也可以拖动边缘；开始调整大小后退出平铺，成为可自由移动、缩放的窗口。需重新平铺时，使用多窗入口选择小窗或中窗平铺。最大化时请先点击还原，再拖动缩放。',
  '总结页使用紧凑标题栏，标题与右上角控制按钮保持完整显示；窄屏标题栏同样避免文字向上溢出。窗口外框缩放与左右区域分隔线调整是不同操作，后者用于分配会话目录和聊天内容的宽度。'
 ],images:[shot('chat-free-resize-workspace','普通聊天工作区与可拖动的窗口边缘'),shot('chat-free-resize-small','小窗模式的边缘缩放'),shot('chat-free-resize-small-expanded','小窗调整宽高后的显示'),shot('chat-summary-header','总结页完整显示的标题与窗口控制')]
}

export const summaryDetailReferencesHelp={
 id:'summary-detail-collapse-references',group:'通知与协作',title:'总结详情统一布局、默认折叠与查看引用',
 paragraphs:[
  '入口：会话导航 → 总结 → 点击总结内容打开总结详情。长内容和短内容采用同一布局，字段标签保留固定宽度，避免被挤成逐字竖排；内容中的换行、链接和截图沿用原有展示与访问权限。',
  '打开详情时先显示内容和查看引用。“具体分类及其他信息”默认折叠，点击展开后可查看具体分类、跟进人、预定完成时间、实际进度、需同步部门和人员、通知对象、查看权限、类别、提出人、来源、备注、保存人及时间等信息。存在历史任务时也在此区域查看。',
  '关闭后重新打开详情，附加信息重新恢复折叠；展开或折叠不会修改总结记录，也不会改变通知或查看权限。',
  '点击内容下方的查看引用，打开与聊天窗口相同的消息引用关系视图，查看原消息及相关引用、回复分支。点击引用对象可突出显示对应节点；点击定位可回到相应会话消息。',
  '手工新增的总结没有来源消息，查看引用呈禁用状态。来源已删除或当前账号无权查看原会话时，系统会显示具体提示；能够查看总结不代表自动取得原会话的访问权限。'
 ],images:[shot('summary-detail-collapsed','总结详情初始状态：内容、查看引用与折叠入口'),shot('summary-detail-expanded','展开后的统一双列信息布局'),shot('summary-detail-short','短内容记录同样使用固定标签宽度'),shot('summary-detail-references','与聊天窗口相同的原消息及引用关系视图')]
}

export const summaryClassificationHelp={
 id:'summary-specific-classification',group:'通知与协作',title:'总结如何选用或新增具体分类',
 steps:[
  '新增或编辑总结时，点击「类别」右侧的「具体分类」。输入关键词可查找当前账号有权查看的总结中用过的分类。',
  '相同分类只列一次，括号里列出保存人。选择「客户回访（演示甲、演示乙）」后，只保存「客户回访」，不会把这两人加入通知名单。',
  '没有合适的分类时，输入新名称，点击下方同名选项，再保存总结。需要重新选择时，点框内的清除按钮。',
 ],images:[
  {src:'/help/20261212/summary-classification-list.png',alt:'具体分类下拉列表',caption:'同名分类合并显示，括号内为保存人（演示数据）。'},
  {src:'/help/20261212/summary-classification-create.png',alt:'输入新分类名称',caption:'点击输入框下方的「供应商交接」确认新分类（演示数据）。'},
 ],
}
export const dec10ChatSummaryHelp=[chatWindowResizeHelp,summaryDetailReferencesHelp,summaryClassificationHelp]
export function dec10ChatSummaryModuleHelp(path='',title=''){
 return /workbench|chat|resource.*development|总结|会话|沟通/.test(path+' '+title)?dec10ChatSummaryHelp:[]
}
