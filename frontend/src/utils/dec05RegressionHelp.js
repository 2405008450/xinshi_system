const shot=(name,caption)=>({src:'/help/20261205/'+name+'.png',alt:caption,caption:caption+'（实际组件、演示数据）'})
export const financialWindowControlsHelp={id:'finance-display-window-controls',group:'对账与结算',title:'显示设置与结算模式说明',images:[shot('statement-display-window-controls','客户显示设置的标题栏与窗口控制'),shot('finance-settlement-hint','展开结算模式说明核对适用范围')],paragraphs:[
 '在当前客户内点击显示设置。拖动顶部标题栏可调整位置，右上角可最小化、最大化或关闭；重新打开恢复预设位置。客户名称、单据信息、栏目和金额位数继续只影响当前客户。',
 '价格与付款中的结算模式旁提供折叠说明，默认收起；点击操作提示可展开，核对逐笔、多单、子客户及特殊结算的含义。关闭说明不修改当前选择。口译、标注和招聘采用相同的说明组件。',
]}
export const chatRecoveryWindowHelp={id:'chat-recovery-window-controls',group:'会话与提醒',title:'多翻译方向及返回前台后的消息刷新',images:[shot('chat-direction-window-controls','在全部翻译方向窗口查看多方向并关闭')],paragraphs:[
 '笔译会话标题显示首个翻译方向；点击后方的数量可打开全部翻译方向。窗口顶部有标题和关闭按钮，也可拖动、最小化或最大化，不改变项目资料。',
 '从后台返回时，如果旧会话列表请求仍挂起，系统取消旧请求并重新读取；迟到的旧结果不会覆盖新的未读数量。没有挂起请求且资料仍新鲜时继续合并、节流刷新，避免反复切换制造重复请求。',
 '暂时繁忙时保留当前列表并有限重试；持续失败显示会话目录加载失败或刷新失败，可点击重新加载。普通消息、提及和业务通知仍按原提醒规则处理。',
]}
export function dec05RegressionHelp(path,title=''){
 const text=path+' '+title
 return [...(/finance|对账|价格|结算/.test(text)?[financialWindowControlsHelp]:[]),...(/chat|会话|聊天|消息/.test(text)?[chatRecoveryWindowHelp]:[])]
}
