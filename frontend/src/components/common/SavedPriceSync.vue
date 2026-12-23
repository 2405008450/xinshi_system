<template>
  <template v-if="active">
    <DraggableFormDialog v-model="visible" append-to-body title="单价已保存 · 是否同步其他订单？"
      width="min(620px, calc(100vw - 32px))" top="5vh" class="saved-price-sync" :close-on-click-modal="false" @closed="finish">
      <p>{{ active.order.orderNo }} · 本次调整 {{ active.ids.length }} 条单价。可选择一个范围，或仅保留本次保存。</p>
      <el-alert type="warning" :closable="false" title="同步到过往订单，会影响过去的对账单和付款情况，建议先考虑影响再进行同步。" />
      <div class="choices">
        <label v-for="option in options" :key="option.value">
          <input type="radio" v-model="choice" :value="option.value" />{{ option.label }}
        </label>
      </div>
      <PriceSyncPeriods v-if="chooseMonths" ref="picker" :choice="choice" :month="active.order.billingMonth" />
      <p v-if="choice && choice!=='project_children'">只同步所选月份，不追加其他月份的订单。</p>
      <small>只同步本次修改的单价。项目子类型、语种方向、统计口径、计量单位、计价数量和币种均须一致。</small>
      <template #footer>
        <el-button @click="visible=false">不同步其他订单</el-button>
        <el-button type="primary" :disabled="!choice || (chooseMonths && !picker?.months?.length)" @click="preview">预览同步范围</el-button>
      </template>
    </DraggableFormDialog>
    <SyncSameMonthPrices ref="dialog" preview-only :project-id="active.root" :order-id="active.order.id"
      :version="active.version" :month="active.order.billingMonth" :client-id="active.order.clientId"
      :source-order-no="active.order.orderNo" :edited-price-ids="active.ids" @synced="synced" />
  </template>
</template>
<script setup>
import { computed,ref } from 'vue'
import { ElMessage } from 'element-plus'
import PriceSyncPeriods from './PriceSyncPeriods.vue'
import SyncSameMonthPrices from './SyncSameMonthPrices.vue'
const emit=defineEmits(['synced'])
const active=ref(null),visible=ref(false),choice=ref(''),picker=ref(null),dialog=ref(null)
const queue=[]
const chooseMonths=computed(()=>['current_year','past_years'].includes(choice.value))
const options=computed(()=>{
  const order=active.value.order
  const items=[]
  if(order.children?.length)items.push({value:'project_children',label:'同步到本订单下的各级同方向子订单'})
  if(order.clientId && order.billingMonth)items.push(
    {value:'same_month',label:'同步到同客户本订单所在月同方向订单（'+order.billingMonth+'）'},
    {value:'previous_month',label:'同步到同客户本订单所在月的上个月同方向订单'},
    {value:'current_year',label:'同步到同客户今年同方向订单'},
    {value:'past_years',label:'同步到同客户往年同方向订单'})
  return items
})
function show(result,order){
  const change=result.priceChange
  for(const message of change?.warnings||[])ElMessage.warning(message)
  if(!change?.priceIds?.length || !order)return
  if(!order.children?.length && !(order.clientId && order.billingMonth))return
  queue.push({root:result.item.id,version:result.version,order,ids:change.priceIds})
  if(!active.value)finish()
}
function finish(){
  choice.value=''
  active.value=queue.shift()||null
  visible.value=!!active.value
}
function preview(){
  const child=choice.value==='project_children'
  dialog.value.open(child?'project_children':'same_month',child?'same_month':choice.value,chooseMonths.value?picker.value.months:[])
}
function synced(){visible.value=false;emit('synced')}
defineExpose({show})
</script>
<style scoped>
.choices{display:grid;gap:12px;margin:16px 0}
label{display:flex;align-items:center;gap:6px;cursor:pointer}
small{color:var(--el-text-color-regular)}
:global(.saved-price-sync){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.saved-price-sync .el-dialog__body){min-height:0;overflow-y:auto}
:global(.saved-price-sync .el-dialog__header),:global(.saved-price-sync .el-dialog__footer){flex-shrink:0}
</style>
