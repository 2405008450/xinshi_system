<template>
  <DraggableFormDialog v-model="visible" append-to-body destroy-on-close class="client-order-sync"
    :title="label+'参考价已保存 · 同步已有订单'" width="min(940px, calc(100vw - 32px))" top="5vh"
    :before-close="close" :close-on-click-modal="false" :show-close="!busy" @closed="emit('closed')">
    <p>{{ data.client?.name }} · 本次新增或修改 {{ data.changedRateIds.length }} 条单价。关闭窗口可仅保存参考价。</p>
    <el-alert title="同步可能影响已付款订单和过往对账单，请先核实范围。" type="warning" :closable="false" />
    <template v-if="!preview">
      <div class="choices">
        <label v-for="(text,key) in periods" :key="key">
          <input v-model="period" type="radio" :value="key" :disabled="busy" />
          {{ key==='all'?'全部同步（所有月份）':'同步同'+label+text+'同语种订单' }}
        </label>
      </div>
      <PriceSyncPeriods v-if="chooseMonths" :key="period" ref="picker" :choice="period" customer-mode :month="data.currentMonth" />
      <p>本月为 {{ data.currentMonth }}，按香港时间和订单账单月份筛选。仅同步项目子类型、语种方向、统计口径、计量单位、币种和计价数量均匹配的订单。</p>
    </template>
    <template v-else>
      <p>{{ preview.months.join('、') || '所有月份' }} · {{ count }} 个订单，共 {{ preview.targets.length }} 条单价</p>
      <el-table :data="preview.targets" max-height="390" empty-text="没有需要改价的匹配订单">
        <el-table-column prop="month" label="账单月份" width="105" />
        <el-table-column prop="orderNo" label="订单号" min-width="155" />
        <el-table-column label="计价条件" min-width="180"><template #default="{row}">
          {{ row.projectSubtype }} · {{ row.languagePair }} · {{ basisLabel(row.metric) }}
        </template></el-table-column>
        <el-table-column label="当前单价" min-width="146"><template #default="{row}">{{ price(row,'before') }}</template></el-table-column>
        <el-table-column label="同步后单价" min-width="146"><template #default="{row}">{{ price(row,'after') }}</template></el-table-column>
      </el-table>
    </template>
    <el-alert v-if="error" :title="error" type="error" :closable="false"/>
    <template #footer>
      <el-button :disabled="busy" @click="visible=false">不同步，关闭</el-button>
      <el-button v-if="preview" :disabled="busy" @click="preview=null;error=''">重选范围</el-button>
      <el-button type="primary" :loading="busy" :disabled="preview?!count:!period||(chooseMonths&&!picker?.months?.length)"
        @click="submit">{{ preview?'确认同步 '+count+' 个订单':'预览同步范围' }}</el-button>
    </template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed,ref} from 'vue'
import {ElMessage} from 'element-plus'
import PriceSyncPeriods from './PriceSyncPeriods.vue'
import {syncCustomerOrders} from '@/api/translationCustomerFinance'
import {basisLabel} from '@/utils/translationQuantityBasis'
import {taxPriceSummary} from '@/utils/taxPrices'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({data:Object,clientId:String,subId:String})
const emit=defineEmits(['closed','synced'])
const visible=ref(true),busy=ref(false),error=ref(''),period=ref(''),preview=ref(null),picker=ref()
const label=computed(()=>props.subId?'子客户':'客户')
const periods={same_month:'本月',previous_month:'上月',current_year:'今年',past_years:'往年',all:'全部'}
const chooseMonths=computed(()=>['current_year','past_years'].includes(period.value))
const count=computed(()=>new Set(preview.value?.targets.map(t=>t.orderId)).size)
function price(row,key){
  return taxPriceSummary(row[key+'Tax'],row.currency,row.unitSize,false)||
    (row[key]==null?'未填写':row.currency+' '+row[key]+' / '+row.unitSize)
}
function close(done){if(!busy.value)done()}
async function submit(){
  if(busy.value)return
  busy.value=true
  error.value=''
  const applying=!!preview.value
  try{
    const result=await syncCustomerOrders(props.clientId,props.subId,{
      version:props.data.version,rate_ids:props.data.changedRateIds,period:period.value,
      months:chooseMonths.value?(preview.value?.months||picker.value.months):[],token:preview.value?.token
    })
    if(!applying){preview.value=result;return}
    visible.value=false
    ElMessage.success('已同步 '+result.updatedOrders+' 个订单')
    emit('synced')
  }catch(e){
    error.value=applying&&!e.response?'未收到同步结果，请重新预览并核实订单。':getLocalizedErrorMessage(e,'请重新预览')
    if(applying)preview.value=null
  }finally{busy.value=false}
}
</script>
<style scoped>
.choices{display:grid;gap:12px;margin:16px 0}
label{cursor:pointer}
:global(.client-order-sync){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.client-order-sync .el-dialog__body){min-height:0;overflow:auto}
:global(.client-order-sync .el-dialog__footer),:global(.client-order-sync .el-dialog__header){flex-shrink:0}
</style>
