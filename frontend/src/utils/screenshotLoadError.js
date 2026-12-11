export function screenshotLoadError(error) {
  const status=Number(error?.response?.status||error?.status)
  const raw=error?.detail??error?.response?.data?.detail
  const detail=typeof raw==='string'?raw:''
  if(status===410)return detail||'附件已超过保留期'
  if(status===404){
    if(detail.includes('会话消息不存在'))return '消息暂未同步，请重试'
    if(detail.includes('截图不属于该消息'))return '截图与消息未匹配，请重新打开消息'
    return '附件不存在或已被删除'
  }
  return detail||'附件暂时加载失败，请重试'
}
