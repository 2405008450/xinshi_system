import {getCurrentInstance,nextTick,onBeforeUnmount,onScopeDispose,ref,watch} from 'vue'
import {chatDraftKey,readChatDraft,writeChatDraft} from '@/utils/chatDrafts'
import {readCloudDraft,queueCloudDraft,clearCloudDraft,cloudDraftStatus} from '@/utils/cloudDrafts'
import {chooseDraft} from '@/utils/draftRecovery'
import {draftBusinessNow} from '@/utils/autoDraftStore'
// 发送失败重试标识属于本机待发流程；跨设备只恢复可继续编辑的消息内容。
function cloudPayload(data){const {retryPayload,sendRequestId,sendFingerprint,retryDeadline,...editable}=data;return editable}
export function useChatDraft(scope,snapshot,restore){
  const owner=localStorage.getItem('user_id')||'anonymous',error=ref(''),saved=ref(false),syncStatus=ref({error:''})
  let key='',restoring=false,timer,disposed=false,version=0,modified=false
  function persist(target=key){clearTimeout(timer);if(!target||restoring||disposed||!modified||(localStorage.getItem('user_id')||'anonymous')!==owner)return;try{const data={...snapshot(),savedAt:draftBusinessNow()};saved.value=writeChatDraft(localStorage,target,data);if(saved.value)queueCloudDraft('chat',target,cloudPayload(data));else clearCloudDraft('chat',target);error.value='';modified=false}catch{error.value='草稿保存失败，请先保留内容再关闭'}}
  watch(scope,async([kind,id])=>{persist();const current=++version;restoring=true;modified=false;key=id?chatDraftKey(owner,kind,id):'';await nextTick();if(disposed||current!==version)return;const target=key,data=key?readChatDraft(localStorage,key):null;restore(data||{content:''});saved.value=!!data;restoring=false
    if(!target||owner==='anonymous')return
    syncStatus.value=cloudDraftStatus('chat',target)
    const initial=JSON.stringify(snapshot())
    try{const remote=await readCloudDraft('chat',target);if(disposed||current!==version||(localStorage.getItem('user_id')||'anonymous')!==owner||JSON.stringify(snapshot())!==initial)return
      const selected=chooseDraft(data,remote);restoring=true;restore(selected||{content:''});saved.value=!!selected
      if(selected){writeChatDraft(localStorage,target,selected);if(selected===data)queueCloudDraft('chat',target,cloudPayload(data))}else localStorage.removeItem(target)
      restoring=false
    }catch{if(current===version)error.value='云端草稿读取失败，本机内容已保留'}finally{if(current===version)restoring=false}
  },{immediate:true,flush:'sync'})
  watch(()=>syncStatus.value.error,value=>{if(value)error.value=value})
  watch(snapshot,()=>{if(!restoring){modified=true;saved.value=false;clearTimeout(timer);timer=setTimeout(()=>persist(),300)}},{deep:true,flush:'sync'})
  const flush=()=>persist()
  const visibility=()=>{if(document.visibilityState==='hidden')persist()}
  window.addEventListener('beforeunload',flush);document.addEventListener('visibilitychange',visibility)
  if(getCurrentInstance())onBeforeUnmount(()=>{persist();disposed=true;clearTimeout(timer)})
  onScopeDispose(()=>{if(!disposed)persist();disposed=true;version++;clearTimeout(timer);window.removeEventListener('beforeunload',flush);document.removeEventListener('visibilitychange',visibility)})
  return {error,saved,flush,persistNow:()=>{modified=true;persist()}}
}
