import {computed,ref,shallowRef,watch,onBeforeUnmount,nextTick,provide} from 'vue'
import {ElMessage} from 'element-plus'
import {hasPermission} from '@/utils/permission'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'

export const comparisonContext=Symbol('incomingComparison')
export function useIncomingComparison(props){
  const data=shallowRef(null),loading=ref(false),error=ref('')
  const stale=ref(false)
  const entry=shallowRef(null)
  function openComparison(detail,shortcut){
    entry.value={detail,shortcut}
    const row=props.row
    load(!data.value&&!row.comparison_ref&&(row.amount||row.ocr_income)?'current':'saved')
  }
  function closeComparison(){entry.value=null}
  const price=shallowRef(null)
  let priceKey=0
  async function openPrice(order){
    const canWrite=hasPermission('projects:write')
    const translation=order.module==='translation',oral=order.module==='interpretation'
    if(translation&&!canWrite)return ElMessage.warning('当前账号没有编辑笔译价格与付款的权限')
    const key=++priceKey
    try{
      const component=translation?await import('@/views/project/translation/CustomerFinance.vue')
        :oral?await import('./InterpretationFinanceEditor.vue'):await import('@/views/project/BusinessFinance.vue')
      if(key!==priceKey)return
      const options=translation?{editorOnly:true}:oral?{targetId:order.id,canWrite,hideTrigger:true}
        :{editorOnly:true,moduleOverride:order.module,editorRow:order}
      // 动态窗口真正挂载后再打开。父组件重绘也会触发函数 ref，每次右键只打开一次。
      let opened=false
      async function bindEditor(instance){
        if(!instance||opened||key!==priceKey)return
        opened=true
        await nextTick()
        if(key!==priceKey)return
        try{
          if(translation)await instance.editPaymentProject(order)
          if(oral)await instance.open()
        }catch(e){
          if(key===priceKey)ElMessage.error(getLocalizedErrorMessage(e,'价格与付款加载失败'))
        }
      }
      price.value={key,component:component.default,options,bindEditor}
    }catch(e){
      if(key===priceKey)ElMessage.error(getLocalizedErrorMessage(e,'价格与付款加载失败'))
    }
  }
  let request,orderRequest
  const version=computed(()=>props.row.comparison_ref||props.row.processed_at||'')
  watch(()=>[props.row.receipt,props.row.image,props.row.line,props.row.manager_id,version.value].join('/'),()=>{
    request?.abort()
    orderRequest=undefined
    priceKey++
    closeComparison()
    price.value=null
    loading.value=false
    data.value=null
    stale.value=false
    error.value=''
  })
  onBeforeUnmount(()=>{priceKey++;request?.abort()})
  function queryDetails(mode,signal){
    const {receipt,image,line,manager_id}=props.row
    return api.get('/incoming-assignments/'+receipt+'/'+image+'/'+line+'/comparison',
      {params:{version:version.value,manager_id,mode},signal,retry:false,timeout:360000})
  }
  function loadOrders(){
    if(!orderRequest){
      const {signal}=request
      orderRequest=queryDetails('orders',signal).then(result=>{
        if(!signal.aborted&&data.value)data.value.order_details=result.order_details||{}
        return result.order_details
      }).catch(e=>{
        if(!signal.aborted)orderRequest=undefined
        throw e
      })
    }
    return orderRequest
  }
  async function load(mode='saved'){
    if(loading.value||data.value&&mode==='saved')return
    request?.abort()
    orderRequest=undefined
    const {signal}=request=new AbortController()
    loading.value=true
    stale.value=false
    error.value=''
    try{
      const response=await queryDetails(mode,signal)
      if(!signal.aborted)data.value=response
    }catch(e){
      if(signal.aborted)return
      if((e.response?.status??e.status)===409)stale.value=true
      else error.value=getLocalizedErrorMessage(e,'核对明细加载失败')
    }finally{if(!signal.aborted)loading.value=false}
  }
  provide(comparisonContext,{props,data,loading,error,stale,openComparison,closeComparison,load,loadOrders,openPrice})
  return {price,entry}
}
