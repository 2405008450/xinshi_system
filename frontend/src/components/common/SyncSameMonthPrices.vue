<template>
  <div>
    <div v-if="!previewOnly" class="price-sync-scopes">
      <el-button :disabled="disabled || loading || !month || !clientId" @click="open('same_month')">{{sameMonthLabel}}</el-button>
      <PriceSyncPeriods :key="'client'+orderId+month" label="客户" :month="month" :disabled="disabled || loading || !clientId" @preview="(period,months)=>open('same_month',period,months)" />
      <el-button v-if="subClientId" :disabled="disabled || loading || !month" @click="open('same_sub_client_month')">{{subClientLabel}}</el-button>
      <PriceSyncPeriods v-if="subClientId" :key="'sub'+orderId+subClientId+month" label="子客户" :month="month" :disabled="disabled || loading" @preview="(period,months)=>open('same_sub_client_month',period,months)" />
      <el-button v-if="!hideChildSync" :disabled="disabled || loading || !projectId || !orderId" @click="open('project_children')">{{childButtonLabel}}</el-button>
      <small v-if="syncCount" class="sync-count">已同步 {{syncCount}} 次</small>
    </div>
    <DraggableFormDialog v-model="visible" append-to-body class="same-month-price-dialog" width="min(1100px, calc(100vw - 32px))" top="5vh" :title="syncButtonLabel" :close-on-click-modal="false" :before-close="close">
      <div v-loading="loading">
        <CustomerTranslationRates v-if="clientId && !previewOnly" :client-id="clientId" :can-write="canWriteClients" button-label="查看／编辑客户笔译报价" @saved="open(scope,selectedPeriod,selectedMonths)" />
        <el-alert v-if="previewOnly" type="warning" :closable="false" title="同步到过往订单，会影响过去的对账单和付款情况，建议先考虑影响再进行同步。" />
        <el-alert v-if="error" :title="error" type="error" :closable="false">
          <template v-if="error === missingUnitMessage" #default>
            关闭本窗口，按下方路径进入来源订单的「统计口径」。为每条要同步的单价选定具体口径，例如「客户统计（字数）」或「我司统计（页数）」。使用「自动选择」时，系统需要从已填的客户统计或我司统计中确定唯一口径。
          </template>
        </el-alert>
        <div v-if="!previewOnly" class="sync-entry-guide">
          <strong>单价同步入口</strong>
          <ul>
            <li>财务管理 → 笔译 → 找到来源订单 → 操作列「更多操作」 → 价格与付款 → 同步单价 → {{syncButtonLabel}}。</li>
            <li>财务管理 → 笔译 → 找到来源订单 → 单价列 → 参考价／同步 → {{syncButtonLabel}}。</li>
          </ul>
          <p v-if="error === missingUnitMessage">填写统计口径：在「价格与付款」中进入「语种单价」→ 对应单价 →「统计口径」；也可在列表「单价」列点击对应单价的「设置」→「统计口径」。修改后重新打开同步窗口，核对匹配订单，再点击「确认同步」。</p>
          <p v-else>核对下方的匹配订单，再点击「确认同步」。</p>
        </div>
        <p>{{`将${sourceOrder}的单价同步至${destination}。匹配 ${preview?.targets?.length || 0} 个订单。`}}</p>
        <CollapsibleHint><p>项目子类型、语种方向、实际计量单位、统计口径、币种和单价对应数量均匹配才会同步。客户统计与我司统计不能互相同步。各订单的工作量、调整金额和说明保留。</p></CollapsibleHint>
        <el-table :data="preview?.targets||[]" border max-height="400"><el-table-column v-if="!childScope" prop="billingMonth" label="账单月份" width="110" /><el-table-column prop="orderNo" label="订单号" min-width="180" /><el-table-column prop="projectName" label="项目名称" min-width="180" /><el-table-column prop="languagePair" label="语种方向" min-width="130" /><el-table-column label="当前单价" min-width="220"><template #default="{row}"><p v-for="price in row.before" :key="price.id">{{text(price)}}</p></template></el-table-column><el-table-column label="将同步为" min-width="220"><template #default="{row}"><p v-for="(price,index) in row.prices" :key="index">{{text(price)}}</p></template></el-table-column></el-table>
        <el-alert v-if="preview?.skipped?.length" type="warning" :closable="false" :title="`${preview.skipped.length} 个订单不匹配，已跳过`" /><p v-for="item in preview?.skipped||[]" :key="item.orderNo">{{item.orderNo}}：{{item.reason}}</p>
      </div><template #footer><el-button :disabled="saving" @click="close()">取消</el-button><el-button type="primary" :disabled="loading||!!error||!preview?.targets?.length" :loading="saving" @click="apply">确认同步 {{preview?.targets?.length||0}} 个订单</el-button></template>
    </DraggableFormDialog>
  </div>
</template>
<script setup>
import {formatFinanceUnitPrice} from '@/utils/financeAmountDisplay'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,ref,watch,onBeforeUnmount} from 'vue'
import CustomerTranslationRates from './CustomerTranslationRates.vue'
import PriceSyncPeriods from './PriceSyncPeriods.vue'
import {hasPermission} from '@/utils/permission'
import {ElMessage} from 'element-plus'
import {previewSameMonthPrices,applySameMonthPrices,getSameMonthPriceSyncStatus} from '@/api/translationCustomerFinance'
import {basisLabel} from '@/utils/translationQuantityBasis'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({projectId:String,orderId:String,sourceOrderNo:String,version:String,month:String,clientId:String,subClientId:String,disabled:Boolean,prepare:Function,hideChildSync:Boolean,previewOnly:Boolean,editedPriceIds:Array})
const emit=defineEmits(['synced'])
const canWriteClients=hasPermission('clients:write')
const visible=ref(false),loading=ref(false),saving=ref(false),preview=ref(null),error=ref('')
const scope=ref('same_month')
const childScope=computed(()=>scope.value==='project_children')
const childButtonLabel='同步到本订单同语种同单位的各级子订单…'
const sameMonthLabel='同步同客户同月同语种订单'
const subClientLabel='同步同子客户同月同语种订单'
const subClientScope=computed(()=>scope.value==='same_sub_client_month')
const selectedPeriod=ref('same_month'),selectedMonths=ref([])
const syncButtonLabel=computed(()=>{
  if(props.previewOnly)return '确认本次调价的同步范围'
  if(childScope.value)return childButtonLabel
  const period={previous_month:'上月',current_year:'今年',past_years:'往年'}[selectedPeriod.value]
  if(!period)return subClientScope.value?subClientLabel:sameMonthLabel
  return '同步同'+(subClientScope.value?'子客户':'客户')+period+'同语种订单'
})
const missingUnitMessage='请先明确单价的计量单位后再同步'
const sourceOrder=computed(()=>props.sourceOrderNo ? `订单 ${props.sourceOrderNo}` : '当前订单')
const destination=computed(()=>childScope.value
  ? '该订单下匹配的各级子订单'
  : `${subClientScope.value ? preview.value?.subClientName || '同一子客户' : preview.value?.clientName || '同一客户'}在 ${preview.value?.months?.join('、') || '所选'} 账单月份内匹配的订单`)
const syncCount=ref(0)
let statusSequence=0
watch(()=>[props.projectId,props.orderId],async()=>{const current=++statusSequence;syncCount.value=0;if(!props.projectId||!props.orderId)return;try{const data=await getSameMonthPriceSyncStatus(props.projectId,props.orderId);if(current===statusSequence)syncCount.value=data.syncCount||0}catch{}},{immediate:true})
onBeforeUnmount(()=>{statusSequence++})
let request
const text=price=>`${price.projectSubtype || '未填子类型'} · ${price.languagePair} · ${price.currency} ${formatFinanceUnitPrice(price.amount,'translation','—',props.clientId)} / ${price.unitSize} · ${basisLabel(price.metric)}`
async function open(nextScope,period='same_month',months=[]){
  if(props.disabled||loading.value||saving.value)return
  const initialMonth=props.month
  scope.value=nextScope
  selectedPeriod.value=period
  selectedMonths.value=[...months]
  preview.value=null
  loading.value=true
  try{
    const prepared=props.prepare?await props.prepare():null
    if(prepared===false)return
    request={...(prepared||{order_id:props.orderId,version:props.version,billing_month:props.month}),scope:nextScope,period,months:[...months]}
    if(!childScope.value && initialMonth!==request.billing_month){ElMessage.warning('来源订单账单月份已变化，请重新选月');return}
    if(props.previewOnly)request.edited_price_ids=props.editedPriceIds
    if(childScope.value)delete request.billing_month
    preview.value=null;error.value='';visible.value=true
    const result=await previewSameMonthPrices(props.projectId,request)
    if(period!=='same_month' && !result.months?.length){error.value='当前服务尚未支持跨月同步，请更新后重试';return}
    preview.value=result
  }catch(e){error.value=getLocalizedErrorMessage(e,'匹配订单预览失败');visible.value=true}
  finally{loading.value=false}
}
function close(done){if(saving.value||loading.value)return;if(typeof done==='function')done();else visible.value=false}
async function apply(){
  if(saving.value||loading.value||!preview.value?.token)return
  saving.value=true
  error.value=''
  try{
    const data=await applySameMonthPrices(props.projectId,{...request,token:preview.value.token})
    syncCount.value=data.syncCount||syncCount.value+1
    ElMessage.success(`已将${sourceOrder.value}的单价同步至${destination.value}，共 ${data.updatedOrders} 个`)
    visible.value=false
    window.dispatchEvent(new CustomEvent('translation-finance-changed',{detail:childScope.value?{projectId:props.projectId}:{clientId:props.clientId}}))
    emit('synced')
  }catch(e){error.value=getLocalizedErrorMessage(e,'同步失败，请重新预览')}
  finally{saving.value=false}
}
defineExpose({open})
</script>
<style scoped>
.price-sync-scopes{display:flex;align-items:center;flex-wrap:wrap;gap:8px}.price-sync-scopes :deep(.el-button){margin-left:0;max-width:100%;height:auto;min-height:32px;white-space:normal;text-align:left}
.sync-entry-guide { margin: 12px 0; padding: 12px 16px; background: var(--el-fill-color-light); line-height: 1.6; }
.sync-entry-guide ul { margin: 4px 0; padding-inline-start: 20px; }
.sync-entry-guide p { margin: 4px 0 0; }
.sync-count{display:inline-block;margin:0 0 0 6px;padding:0 5px;border-radius:8px;background:var(--el-color-success-light-8);color:var(--el-color-success);font-size:11px;line-height:18px}
small{display:block;font-size:12px;color:#64748b;margin-top:6px}:global(.same-month-price-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.same-month-price-dialog .el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.same-month-price-dialog .el-dialog__header),:global(.same-month-price-dialog .el-dialog__footer){flex-shrink:0}:global(.same-month-price-dialog .el-dialog__footer){border-top:1px solid #dbe3ec;background:#f8fafc}
</style>
