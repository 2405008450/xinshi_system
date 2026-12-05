import {ref,onBeforeUnmount,onMounted} from 'vue'
import {getBusinessOptions,migrateLegacyBusinessOptions,addBusinessOption} from '@/api/businessOptions'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
export function useBusinessOptions(kind){
 const items=ref([]),loading=ref(false),error=ref(''),canAdd=ref(false),canManage=ref(false)
 let sequence=0,disposed=false,controller
 const actor=()=>localStorage.getItem('user_id')||''
 async function load(force=false){const seq=++sequence,user=actor();controller?.abort();const request=controller=new AbortController();loading.value=true;error.value=''
  try{let data=await getBusinessOptions(kind,{force,signal:request.signal});if(disposed||seq!==sequence||actor()!==user)return;canAdd.value=data.can_add;canManage.value=data.can_manage;items.value=data.items
   await migrateLegacyBusinessOptions(kind,data.can_add);if(disposed||seq!==sequence||actor()!==user)return
   data=await getBusinessOptions(kind,{signal:request.signal});if(seq===sequence&&actor()===user)items.value=data.items
  }catch(e){if(!request.signal.aborted&&seq===sequence)error.value=getLocalizedErrorMessage(e,e.message||'共用选项加载失败')}finally{if(seq===sequence)loading.value=false}}
 async function add(name){const user=actor(),row=await addBusinessOption(kind,name);if(disposed||actor()!==user)throw new Error('账号已变化，请重新打开窗口');await load(true);return row}
 function changed(event){if(event.detail?.kind===kind&&event.detail?.user===actor())void load()}
 onMounted(()=>{void load();window.addEventListener('business-options-changed',changed)})
 onBeforeUnmount(()=>{disposed=true;sequence++;controller?.abort();window.removeEventListener('business-options-changed',changed)})
 return {items,loading,error,canAdd,canManage,load,add}
}
