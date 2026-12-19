export const financeRoom='内部财务群'
export function showFinanceThread(room,id,noticeId=''){
  window.dispatchEvent(new CustomEvent('incoming-thread-open',{detail:{room,id,noticeId}}))
}
export async function openFinanceThread(result,noticeId=''){
  const {useProjectChatDock}=await import('@/composables/useProjectChatDock')
  useProjectChatDock().openChat({projectId:result.room,projectType:'discussion',title:financeRoom,messageId:String(result.message),threadNoticeId:noticeId,syncSidebar:true})
  showFinanceThread(result.room,String(result.message),noticeId)
}
