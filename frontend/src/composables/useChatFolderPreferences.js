import { normalizeMineStatuses } from '@/utils/chatMineStatuses'
import {effectScope,ref,watch} from 'vue'
import {normalizeFolderDays} from '@/utils/chatFolderPreferences'

const accounts=new Map()
export function useChatFolderPreferences(){
 const key=`xinshi.chatFolderLayout.${localStorage.getItem('user_id')||'anonymous'}`
 if(!accounts.has(key)){
  let saved={}
  try{saved=JSON.parse(localStorage.getItem(key)||'{}')||{}}catch{/* 沿用默认配置。 */}
  const syncHiddenGroups=ref(saved.syncHiddenGroups !== false)
  const mineStatuses=ref(normalizeMineStatuses(saved.mineStatuses))
  const hiddenRootIds=ref(Array.isArray(saved.hiddenRootIds)?saved.hiddenRootIds.filter(id=>typeof id==='string'):[])
  const dateFolderDays=ref(Object.fromEntries(Object.entries(saved.dateFolderDays&&typeof saved.dateFolderDays==='object'?saved.dateFolderDays:{}).map(([id,days])=>[id,normalizeFolderDays(days)])))
  // 目录切换至设置时可能卸载；持久化监听须独立于首次调用组件。
  effectScope(true).run(()=>watch([hiddenRootIds,dateFolderDays,mineStatuses,syncHiddenGroups],()=>{
   try{
    let layout={}
    try{layout=JSON.parse(localStorage.getItem(key)||'{}')||{}}catch{/* 仅替换无效配置。 */}
    localStorage.setItem(key,JSON.stringify({...layout,syncHiddenGroups:syncHiddenGroups.value,mineStatuses:mineStatuses.value,hiddenRootIds:hiddenRootIds.value,dateFolderDays:dateFolderDays.value}))
   }catch{/* 存储不可用时，本次设置仍即时生效。 */}
  },{deep:true,flush:'sync'}))
  accounts.set(key,{hiddenRootIds,dateFolderDays,mineStatuses,syncHiddenGroups})
 }
 return accounts.get(key)
}
