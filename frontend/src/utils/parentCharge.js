import {ElMessageBox} from 'element-plus'

export async function confirmParentCharge(label){
  try{
    await ElMessageBox.confirm(label+' 有独立调整金额。保留后，子订单改价不会覆盖该金额。恢复汇总将清除该母单的含税和不含税调整金额，保留折扣。','子订单改价',{
      type:'warning',confirmButtonText:'保留母单调整',cancelButtonText:'恢复自动汇总',
      distinguishCancelAndClose:true,closeOnClickModal:false
    })
    return false
  }catch(action){
    if(action==='cancel')return true
    if(action==='close')return null
    throw action
  }
}

export async function parentChargeChoice(root,id){
  function path(node){
    if(node.id===id)return []
    for(const child of node.children||[]){
      const tail=path(child)
      if(tail)return [node,...tail]
    }
  }
  const reset=[]
  for(const node of (path(root)||[]).reverse()){
    if(!node.priceAggregate)break
    const adjustment=node.totalAdjustment
    if(adjustment?.inclTax==null&&adjustment?.exclTax==null)continue
    const clear=await confirmParentCharge(node.orderNo)
    if(clear==null)return null
    if(!clear)break
    reset.push(node.id)
  }
  return reset
}
