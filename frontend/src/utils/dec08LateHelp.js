const shot=(name,caption)=>({src:`/help/20261208/${name}.png`,alt:caption,caption:`${caption}（实际组件、演示数据，点击放大）`})

const managerModules = {translation: '笔译', interpretation: '口译', annotation: '标注', recruitment: '招聘'}
const managerViews = {main: '财务主表', quotation: '报价单', statement: '对账单', special: '特殊结算', invoice: '发票', audit: '查账追账'}
export function financeManagerShot(module, view) {
  const title = managerModules[module] + managerViews[view]
  return {
    src: `/help/20261212/finance-manager-${module}-${view}-either.png`,
    alt: title + '的三种客户经理筛选口径',
    caption: title + '中选中「客户主负责人或项目登记经理」，点击确定后按任一身份匹配（演示数据）',
  }
}

export const financeManagerLoadingHelp={id:'dec08-finance-manager-loading',group:'客户经理筛选',title:'客户经理弹窗：指定人员、归属口径及加载重试',steps:[
'在财务主表或单据窗口点击客户经理，选择本人、不指定人或指定客户经理；指定时在人员框搜索并多选，核对仅客户主负责人、仅项目登记经理或任一身份匹配的口径后点击确定。',
'人员候选正在读取时显示加载中，失败时点击重新加载。尚未选定指定人员时不能提交筛选；取消会保留原有范围。',
'列表请求与人员候选是两个独立请求，重试时先确认经理范围。关键词停止输入400毫秒查询，回车和查询按钮可立即触发，清空立即恢复；旧响应不会覆盖新结果。',
],images:['annotation','recruitment'].map(module=>financeManagerShot(module,'invoice'))}

export const mentionRefreshHelp={id:'chat-mention-manual-refresh',group:'消息与提醒',title:'刷新 @我 和未读数字',steps:[
  '打开消息，在标题右侧找到收藏夹星标左边的圆形箭头。点击“刷新@我信息”，重新获取提及列表、发送人数量及会话未读数字。',
  '按钮恢复可用后，打开对应会话核对新消息。刷新本身不会将消息标为已读。',
],images:[{src:'/help/20261213/chat-refresh.png',alt:'消息标题和收藏夹之间的刷新按钮',caption:'点击圆形箭头刷新提及（演示数据）'}]}

export const chatMentionReplyHelp={id:'dec08-chat-reply-clears-one-mention',group:'消息与提醒',title:'引用回复成功后，只清除对应一条未读 @ 提醒',steps:[
 '在需要回复的那一条 @ 消息下点击引用。核对输入框上方的回复人和原消息摘要，避免引用到另一条事项。',
 '输入回复内容后点击发送。只有发送成功，才立即清除被引用消息对应的一条未读 @ 提醒；其他 @ 消息继续保留。发送失败或仍在发送中，不提前消除该条提醒。',
 '点击取消引用只会取消本次引用，不清除原消息的提醒。普通回复文字没有关联原消息时，也不把其他未处理的 @ 一并清除。',
],paragraphs:['对应提醒数字会先在当前界面更新，再与服务端会话列表核对；迟到的旧列表不会把刚处理的提醒重新加回来。清除这条提醒不会推进其他消息的阅读位置，也不等于已回复全部事项。此规则用于项目会话及讨论会话中的引用回复。'],images:[shot('chat-mention-reply-entry','在具体 @ 消息下点击引用'),shot('chat-mention-reply-compose','核对引用摘要并填写回复'),shot('chat-mention-reply-sent','发送成功后保留原引用关系')]}

export const annotationUnifiedChatHelp={id:'dec08-annotation-one-project-chat',group:'通知与协作',title:'标注保存并发送会话：概览、邮件通知复用项目会话',steps:[
 '在标注新增／编辑窗口核对项目资料、通知范围和需提及人员，再使用保存并发送会话或（紧急）项目预告知。表单保存成功后才继续发送，失败时按提示处理，不反复创建项目。',
 '标注项目概览和邮件联动通知统一发送到该订单原生项目会话，不再另建一套同名讨论群。再次发送同一订单概览时，继续使用同一个项目会话。',
 '进入该订单的项目会话查看概览或后续通知，并核对订单号。发送概览不等于对方已经阅读；需回执时继续使用收到或引用回复。',
],paragraphs:['历史已经产生的重复讨论群及消息保留，不自动删除或搬移。通知范围与提及人员沿用发送时的选择及原有权限，不能仅凭群名称判断是否是当前订单的项目会话。'],images:[shot('annotation-delivery-chat','标注编辑表单：保存并发送会话及通知人员'),shot('annotation-delivery-urgent','同一表单的紧急项目预告知入口')]}
