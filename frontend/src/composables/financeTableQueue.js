import {computed,reactive} from 'vue'
import {financeDraft,financeDraftFields,financePatchKeys,totalAdjustmentPatchKeys,financeFieldValue,sameFinanceField,copyFinanceValue} from '../utils/financeTableDraft.js'

function directions(row){
  return new Set(String(row.languagePair||'').split(/[；;，,、\n]+/).map(value=>value.trim()).filter(Boolean))
}

function checkPriceDirections(prices,previous,current){
  const choices=directions(current)
  const old=directions(previous)
  return prices.map(price=>{
    // 只有唯一方向的空白人工单价可以补全。旧金额不能自动套到新语种上。
    if(!price.languagePair&&!price.referenceId&&prices.length===1&&choices.size===1){
      return {...price,languagePair:[...choices][0]}
    }
    if((choices.size||old.has(price.languagePair))&&!choices.has(price.languagePair)){
      throw new Error('订单翻译方向已变更，当前方向为'+([...choices].join('、')||'未设置')+'。原单价未提交，请重新加载后核对。')
    }
    return price
  })
}

export function createFinanceTableEditing(onSaved, {debounce=false,afterBatch,parentChargeChoice,getCustomerFinanceProject,saveCustomerFinanceTable,getLocalizedErrorMessage}){
  const states=reactive(new Map()),waiting=new Set(), ready=new Set()
  let idleTimer, maxTimer, running, disposed=false
  const draftValue=(field,value,previous)=>field==='prices'?copyFinanceValue(value).map((price,index)=>({...price,_config:previous?.[index]?._config||false})):copyFinanceValue(value)
  function syncRow(row){
    let state=states.get(row.id)
    if(state?.row===row)return state
    const latest=financeDraft(row)
    if(!state){
      state=reactive({row,base:latest,draft:copyFinanceValue(latest),saving:false,inFlight:new Map(),error:'',pending:new Map()})
      states.set(row.id,state)
      return state
    }
    for(const field of financeDraftFields){
      if(state.inFlight.has(field))continue
      if(sameFinanceField(field,state.draft[field],state.base[field])){state.base[field]=copyFinanceValue(latest[field]);state.draft[field]=draftValue(field,latest[field],state.draft[field])}
      else if(!sameFinanceField(field,latest[field],state.base[field])&&!sameFinanceField(field,latest[field],state.draft[field]))state.error='此字段已在其他窗口更新；未保存内容已保留，请核对后重新加载或重试。'
    }
    state.row=row
    return state
  }
  const stateFor=row=>states.get(row.id)
  function syncRows(rows){for(const row of rows){syncRow(row);syncRows(row.children||[])}}
  const find=(node,id)=>node.id===id?node:(node.children||[]).map(child=>find(child,id)).find(Boolean)
  async function persist(state){
    if(!state.pending.size)return false
    // 重新编辑中的值还没完成校验，不能提交上一次失焦的旧值。
    const pending=new Map()
    for(const [field,change] of state.pending){
      if(!sameFinanceField(field,state.draft[field],change.value))continue
      if(!sameFinanceField(field,state.base[field],change.value))pending.set(field,change)
    }
    state.pending.clear()
    if(!pending.size)return false
    // 汇总模式的接口只接受单独的计价方式，说明等变更另行提交。
    const aggregate=pending.get('pricingMode')?.value==='aggregate'
    if(aggregate){
      for(const [field,change] of pending){
        if(field==='pricingMode')continue
        state.pending.set(field,change)
        pending.delete(field)
      }
    }
    state.inFlight=pending
    state.saving=true
    state.error=''
    try{
      const current=await getCustomerFinanceProject(state.row.rootId,{timeout:30000}),node=find(current.item,state.row.id)
      if(!node)throw new Error('订单已不存在，请刷新列表')
      const latest=financeDraft(node),patch={version:current.version,order_id:state.row.id}
      for(const [field,change] of pending){
        if(!sameFinanceField(field,state.draft[field],change.value)){
          pending.delete(field)
          continue
        }
        if(field==='prices'){
          const checked=checkPriceDirections(change.value,change.source,node)
          if(!sameFinanceField(field,checked,change.value)){
            change.value=checked
            state.draft.prices=copyFinanceValue(checked)
          }
        }
        if(sameFinanceField(field,latest[field],change.value))continue
        if(!sameFinanceField(field,latest[field],state.base[field]))throw new Error('该字段已被其他操作修改，请重新加载并核对后填写')
        const adjustmentKey=totalAdjustmentPatchKeys[field]
        if(adjustmentKey)(patch.total_adjustment??={})[adjustmentKey]=financeFieldValue(field,change.value)
        else patch[financePatchKeys[field]]=financeFieldValue(field,change.value)
      }
      if(!pending.size||disposed)return false
      if(parentChargeChoice && Object.keys(patch).some(k=>['pricing_mode','currency','prices','adjusted_total','adjusted_total_incl_tax','total_adjustment','billing_tax_mode'].includes(k))){
        const reset=await parentChargeChoice(current.item,state.row.id)
        if(disposed)return false
        if(reset==null)throw new Error('已取消保存，请核对母单调整金额')
        if(reset.length)patch.reset_parent_amounts=reset
      }
      let result=current
      if(Object.keys(patch).length>2){
        try{
          result=await saveCustomerFinanceTable(state.row.rootId,patch)
        }catch(error){
          const snapshot=error.financeSnapshot
          const order=snapshot?.item&&find(snapshot.item,state.row.id)
          if(!order)throw error
          const actual=financeDraft(order)
          for(const [field,change] of pending){
            if(!sameFinanceField(field,actual[field],change.value))throw error
          }
          result=snapshot
        }
      }
      const saved=financeDraft(find(result.item,state.row.id))
      for(const [field,change] of pending){
        state.base[field]=copyFinanceValue(saved[field])
        if(sameFinanceField(field,state.draft[field],change.value))state.draft[field]=draftValue(field,saved[field],state.draft[field])
      }
      // 切换模式后的金额清理由服务端执行，同步其他未编辑的单元格。
      if(pending.has('pricingMode'))for(const field of ['adjustedTotal','adjustedTotalInclTax','prices']){
        const dirty=!sameFinanceField(field,state.draft[field],state.base[field])
        state.base[field]=copyFinanceValue(saved[field])
        if(!dirty&&!state.pending.has(field))state.draft[field]=draftValue(field,saved[field],state.draft[field])
      }
      if(!disposed)await onSaved(result)
      if(aggregate&&state.pending.size&&!waiting.has(state))ready.add(state)
      return true
    }catch(error){state.error=getLocalizedErrorMessage(error,error.message||'自动保存失败，请重试');return false}
    finally{state.inFlight.clear();state.saving=false}
  }
  function clearTimers(){
    clearTimeout(idleTimer)
    clearTimeout(maxTimer)
    idleTimer=maxTimer=undefined
  }
  // waiting 仍在防抖，ready 已到期。新输入不会打断其他订单已经开始的保存。
  async function drain(){
    let saved=false
    while(ready.size&&!disposed){
      const state=ready.values().next().value
      ready.delete(state)
      saved=await persist(state)||saved
    }
    if(saved&&!disposed)await afterBatch?.()
  }
  function start(){
    clearTimers()
    for(const state of waiting)ready.add(state)
    waiting.clear()
    runReady()
  }
  function runReady(){
    if(!running&&ready.size&&!disposed){
      running=Promise.resolve().then(drain).finally(()=>{
        running=undefined
        if(ready.size)runReady()
      })
    }
  }
  function activity(){
    if(!waiting.size||!debounce)return
    clearTimeout(idleTimer)
    idleTimer=setTimeout(start,3000)
    maxTimer??=setTimeout(start,30000)
  }
  function queue(state,field){
    const value=state.draft[field]
    const baseline=state.inFlight.has(field)?state.inFlight.get(field).value:state.base[field]
    if(sameFinanceField(field,value,baseline)){
      state.pending.delete(field)
      if(!state.pending.size){
        waiting.delete(state)
        ready.delete(state)
        if(!waiting.size)clearTimers()
        if(!dirty(state))state.error=''
      }
      return
    }
    state.pending.set(field,{
      value:copyFinanceValue(value),
      source:field==='prices'?(state.pending.get(field)?.source??{languagePair:state.row.languagePair}):undefined,
    })
    ready.delete(state)
    waiting.add(state)
  }
  function dirty(state){
    return financeDraftFields.some(field=>!sameFinanceField(field,state.draft[field],state.base[field]))
  }
  function commit(row,field){
    queue(stateFor(row),field)
    if(debounce)activity()
    else start()
  }
  async function flush(){
    for(const state of states.values()){
      for(const field of financeDraftFields){
        if(state.inFlight.has(field)||state.pending.has(field)||!sameFinanceField(field,state.draft[field],state.base[field]))queue(state,field)
      }
    }
    start()
    while(running)await running
    return ![...states.values()].some(state=>state.error||dirty(state))
  }
  function hasChanges(){
    return [...states.values()].some(state=>state.saving||state.pending.size||state.error||dirty(state))
  }
  function discard(){
    clearTimers()
    waiting.clear()
    ready.clear()
    for(const state of states.values()){
      state.base=financeDraft(state.row)
      state.draft=copyFinanceValue(state.base)
      state.error=''
      state.pending.clear()
    }
  }
  function dispose(){
    disposed=true
    clearTimers()
    ready.clear()
    waiting.clear()
  }
  const status=computed(()=>{
    let pending=0,saving=0,failed=0
    for(const state of states.values()){
      if(state.saving)saving++
      else if(state.error)failed++
      else if(state.pending.size)pending++
    }
    return {pending,saving,failed}
  })
  return {stateFor,syncRows,commit,flush,discard,states,activity,status,dispose,hasChanges}
}
