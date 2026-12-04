import {ref,toValue,watch,onBeforeUnmount} from 'vue'
import api from '@/api'

export function useDelegatedInvoiceAccess(enabled) {
  const allowed=ref(false)
  let controller
  watch(()=>!!toValue(enabled),async visible=>{
    controller?.abort();allowed.value=false
    if(!visible)return
    const request=controller=new AbortController()
    try{const data=await api.get('/finance-delegated-invoices/capability',{signal:request.signal});if(!request.signal.aborted)allowed.value=data.allowed===true}catch{/* 未取得服务端授权时不展示入口 */}
  },{immediate:true})
  onBeforeUnmount(()=>controller?.abort())
  return allowed
}
