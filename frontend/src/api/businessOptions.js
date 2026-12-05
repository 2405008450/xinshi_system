import api from './index'
import {getCachedOptions,invalidateOptionCache} from '@/utils/optionCache'
const actor=()=>localStorage.getItem('user_id')||''
const migrations=new Map()
export const legacyBusinessOptionKey=(kind,user)=>kind==='payment_account'?`payment-account-options:${user}`:`consultation_failure_reasons:${user}`
export const cleanLegacyOptions=(value,max)=>Array.isArray(value)?[...new Set(value.filter(name=>typeof name==='string'&&name.trim()&&name.trim().length<=max&&!/[\x00-\x1f]/.test(name)&&name!=='__add_payment_account__').map(name=>name.trim()))].slice(0,200):[]
export function notifyBusinessOptions(kind){invalidateOptionCache(`business-options:${kind}`);window.dispatchEvent(new CustomEvent('business-options-changed',{detail:{kind,user:actor()}}));channel?.postMessage({kind,user:actor()})}
let channel
if(typeof window!=='undefined'&&typeof BroadcastChannel!=='undefined'){channel=new BroadcastChannel('xinshi-business-options');channel.onmessage=event=>{if(event.data?.user===actor()){invalidateOptionCache(`business-options:${event.data.kind}`);window.dispatchEvent(new CustomEvent('business-options-changed',{detail:event.data}))}}}
export async function getBusinessOptions(kind,{force=false,includeInactive=false,signal}={}){
 if(force)invalidateOptionCache(`business-options:${kind}`)
 return getCachedOptions(`business-options:${kind}:${includeInactive}`,()=>api.get(`/business-options/${kind}`,{params:{include_inactive:includeInactive},timeout:20000}),{signal})
}
export async function migrateLegacyBusinessOptions(kind,canAdd){
 const user=actor();if(!user)return
 const key=legacyBusinessOptionKey(kind,user),id=`${user}:${kind}`
 let names=[];try{names=cleanLegacyOptions(JSON.parse(localStorage.getItem(key)||'[]'),kind==='payment_account'?50:100)}catch{return}
 if(!names.length)return
 if(!canAdd)throw new Error('本机仍有自定义选项待同步；当前账号无新增权限，原内容已保留')
 if(!migrations.has(id))migrations.set(id,(async()=>{
  if(actor()!==user)return
  await api.post(`/business-options/${kind}/import`,{names:names.map(name=>({name}))},{timeout:30000})
  if(actor()!==user)return
  let latest=[];try{latest=cleanLegacyOptions(JSON.parse(localStorage.getItem(key)||'[]'),kind==='payment_account'?50:100)}catch{return}
  const remaining=latest.filter(name=>!names.includes(name));if(remaining.length)localStorage.setItem(key,JSON.stringify(remaining));else localStorage.removeItem(key)
  notifyBusinessOptions(kind)
 })().finally(()=>migrations.delete(id)))
 await migrations.get(id)
}
export async function addBusinessOption(kind,name){const value=await api.post(`/business-options/${kind}`,{name});notifyBusinessOptions(kind);return value}
export async function changeBusinessOption(kind,row,active){const value=await api.patch(`/business-options/${kind}/${row.id}`,{revision:row.revision,active});notifyBusinessOptions(kind);return value}
export const getBusinessOptionHistory=(kind,id)=>api.get(`/business-options/${kind}/${id}/history`)
