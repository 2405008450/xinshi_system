<template>
  <div class="customer-reference-rates">
    <el-button :disabled="!clientId" @click="open">{{buttonLabel}}</el-button><small v-if="!clientId">请先保存客户，再维护参考价</small>
    <DraggableFormDialog v-model="visible" append-to-body class="customer-reference-dialog" width="min(960px, calc(100vw - 32px))" top="5vh" :close-on-click-modal="false" :before-close="close">
      <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="subClientId ? '子客户语种参考价' : '客户语种参考价'" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
      <div ref="body" v-loading="loading||saving"><CollapsibleHint><p class="rate-sync-help">保存参考价后可选择月份并预览，确认后才更新匹配订单。操作时间、来源和变更前后的单价可在下方查看。</p></CollapsibleHint>
        <el-alert v-if="loadError" :title="loadError" type="error" :closable="false">
          <el-button link type="primary" :disabled="loading" @click="loadRates">重新加载</el-button>
        </el-alert>
        <el-alert v-if="saveError" :title="saveError" type="error" :closable="false" />
        <AppForm v-if="ready" ref="form" :model="draft" :disabled="!canWrite||saving||loading" label-position="top">
          <section v-if="draft.catalog" class="certificate-prices" data-dialog-field-search-label="证件翻译单价">
            <strong>证件翻译单价及 NAATI盖章单价 · 人民币（CNY）含税</strong>
            <p class="certificate-directions">
              <b>翻译方向</b>
              <span v-for="value in draft.catalog.directions" :key="value">{{ certificateDirection(value,true) }}</span>
            </p>
            <p>三个方向同价。财务主表按下列条件自动匹配单价。银行流水需手动选择版本，字数分档按我司原文字符数（不计空格）判断。</p>
            <table class="certificate-table" aria-label="证件翻译及 NAATI盖章含税单价">
              <thead><tr>
                <th scope="col">项目子类型</th>
                <th scope="col">文件类型二级</th>
                <th scope="col">统计口径（我司原文）</th>
                <th scope="col">含税单价（CNY）</th>
              </tr></thead>
              <tbody>
                <tr v-for="(rule,index) in draft.catalog.items" :key="rule.key" class="certificate-rule">
                  <td data-label="项目子类型">{{ rule.projectSubtype || '翻译' }}</td>
                  <td data-label="文件类型二级">
                    <span>{{ rule.category || '不限' }}<span v-if="rule.variant" class="certificate-variant"> · {{ rule.variant }}</span></span>
                  </td>
                  <td data-label="统计口径（我司原文）">{{ metricName(rule.metric.replace(/^company_/,'')) }}</td>
                  <td data-label="含税单价（CNY）">
                    <el-form-item :data-dialog-field-search-label="rule.key+'含税单价'"
                      :data-dialog-field-search-aliases="[rule.projectSubtype,rule.category,rule.variant,rule.currency].filter(Boolean).join('、')"
                      :prop="'catalog.items.'+index+'.amount'" :rules="canWrite?[{required:true,message:'请填写含税单价',trigger:'change'}]:[]">
                      <FinanceNumberInput module="translation" :client-id="clientId" kind="unit_price" v-if="canWrite" v-model="rule.amount" :aria-label="rule.key+'含税单价'" :min="0" :precision="4" :controls="false" />
                      <ReadonlyField v-else source="auto" :aria-label="rule.key+'含税单价'" :model-value="displayRate(rule.amount)" />
                      <span>元/{{ certificateUnit(rule) }}</span>
                    </el-form-item>
                  </td>
                </tr>
              </tbody>
            </table>
          </section>
          <CustomerTranslationPriceEditor :client-id="clientId" :certificate-client="!!draft.catalog" v-model="draft.prices" reference-mode :readonly="!canWrite" :disabled="saving" />
        </AppForm>
        <el-collapse v-model="expandedSections">
          <el-collapse-item :title="historyTotal === null ? '参考价修改记录' : `参考价修改记录（${historyTotal}）`" name="history">
            <div v-loading="historyLoading" class="reference-rate-history">
              <el-alert v-if="historyError" :title="historyError" type="error" :closable="false">
                <el-button link type="primary" @click="loadHistory">重新加载记录</el-button>
              </el-alert>
              <p v-else-if="historyTotal === 0">暂无修改记录</p>
              <el-collapse v-if="history.length">
                <el-collapse-item v-for="event in history" :key="event.id" :title="historyTitle(event)">
                  <div v-for="[label,items] in [['变更前',event.before],['变更后',event.after]]" :key="label">
                    <strong>{{ label }}</strong>
                    <p v-if="!items?.length">暂无单价</p>
                    <p v-for="(item,index) in items" :key="item.id||index">{{certificateDirection(item.languagePair,!!draft.catalog)}} · {{historyPrice(item)}} · {{basisLabel(item.metric)}}</p>
                  </div>
                </el-collapse-item>
              </el-collapse>
              <el-pagination v-if="historyTotal > 0" v-model:current-page="historyPage" v-model:page-size="listPageSize" :page-sizes="[10, 20, 50]"
                :total="historyTotal" layout="sizes, total, prev, pager, next" @current-change="loadHistory"  @size-change="historyPage=1;loadHistory()"/>
            </div>
          </el-collapse-item>
        </el-collapse>
      </div>
      <template #footer><el-button :disabled="saving" @click="close()">关闭</el-button><el-button v-if="canWrite" type="primary" :disabled="!ready||loading" :loading="saving" @click="save">保存参考价</el-button></template>
    </DraggableFormDialog>
    <CustomerOrderSync v-if="syncData&&visible" :data="syncData" :client-id="String(client)" :sub-id="subClientId"
      @closed="syncData=null" @synced="ordersSynced"/>
  </div>
</template>
<script setup>
import CustomerOrderSync from './CustomerOrderSync.vue'
import FinanceNumberInput from './FinanceNumberInput.vue'
import {formatFinanceUnitPrice} from '@/utils/financeAmountDisplay'
import ReadonlyField from './ReadonlyField.vue'
import {certificateUnit} from '@/utils/certificatePricing'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

const listPageSize = ref(10)
import {taxPriceForm,taxPriceSummary} from '@/utils/taxPrices'
import {ref,watch,onBeforeUnmount,onMounted} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import { certificateDirection } from '@/utils/translationCertificate'
import CustomerTranslationPriceEditor from './CustomerTranslationPriceEditor.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {getCustomerTranslationRates,saveCustomerTranslationRates,getCustomerTranslationRateHistory} from '@/api/translationCustomerFinance'
import {ratePayload,newCustomerRate} from '@/utils/customerTranslationRates'
import {basisLabel,metricName} from '@/utils/translationQuantityBasis'
import {formatBusinessDateTime as formatTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {connectInvoiceParties,notifyInvoiceParties,invoicePartiesEvent} from '@/api/invoiceParties'
const emit=defineEmits(['saved'])
const props=defineProps({subClientId:String,clientId:{type:[String,Number],default:''},canWrite:Boolean,openOnMount:Boolean,buttonLabel:{type:String,default:'客户语种单价'}})
const visible=ref(false),loading=ref(false),saving=ref(false),ready=ref(false),draft=ref({prices:[]}),history=ref([]),form=ref(),body=ref()
const loadError=ref(''),saveError=ref(''),historyError=ref(''),historyLoading=ref(false)
const historyTotal=ref(null),historyPage=ref(1),expandedSections=ref([])
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
let version='',original='[[],null]',client='',sequence=0
let rateRequest, historyRequest
const displayRate=value=>formatFinanceUnitPrice(value,'translation','—',props.clientId)
const certificateAmounts=()=>draft.value.catalog ? Object.fromEntries(draft.value.catalog.items.map(row=>[row.key,row.amount])) : undefined
const signature=()=>JSON.stringify([draft.value.prices.map(ratePayload),certificateAmounts()])
function apply(data){
  draft.value.catalog=data.certificateRates ? {...data.certificateRates,items:data.certificateRates.items.map(row=>({...row,amount:Number(row.amount)}))} : null
  version=data.version;ready.value=data.ready;draft.value.prices=data.items.map(row=>({...newCustomerRate(row.languagePair),...row,taxPrices:taxPriceForm(row.taxPrices),amount:Number(row.amount),unitSize:Number(row.unitSize)}));original=signature()}
function applyHistory(data){history.value=data.items||[];historyTotal.value=data.total??history.value.length}
const historyActions = {
  certificate_entry: '证件翻译及 NAATI盖章含税单价调整',
  manual_entry: '人工登记',
  manual_project_sync: '从项目人工同步参考价',
  automatic_project_sync: '项目单价自动同步客户资料',
  automatic_order_sync: '自动同步至项目',
  manual_order_sync: '人工同步至项目',
}
function historyTitle(event) {
  const action = historyActions[event.action] ?? (event.origin?.startsWith('sub:')
    ? '历史记录（同步方式未记录）'
    : {project:'项目同步',order_rates:'订单单价变更'}[event.origin] ?? '客户资料')
  return [formatTime(event.createdAt), action, event.orderNo, event.actorName,
    event.revision && `第${event.revision}版`].filter(Boolean).join(' · ')
}
function historyPrice(item) {
  const size = Number(item.unitSize)
  return taxPriceSummary(item.taxPrices, item.currency, String(size), false, displayRate)
    || `${item.currency} ${displayRate(item.amount)} / ${size}`
}
async function loadHistory() {
  if (!visible.value || !expandedSections.value.includes('history')) return
  historyRequest?.abort()
  const request = historyRequest = new AbortController()
  historyLoading.value = true
  historyError.value = ''
  try {
    const data = await getCustomerTranslationRateHistory(client, { page: historyPage.value,page_size:listPageSize.value }, { signal: request.signal, params: { sub_client_id: props.subClientId || undefined } })
    if (!request.signal.aborted) applyHistory(data)
  } catch (error) {
    if (!request.signal.aborted) historyError.value = getLocalizedErrorMessage(error, '修改记录加载失败')
  } finally {
    if (!request.signal.aborted) historyLoading.value = false
  }
}

async function loadRates() {
  rateRequest?.abort()
  const request = rateRequest = new AbortController()
  const target = client
  const config = { signal: request.signal, timeout: 15000, params: { sub_client_id: props.subClientId || undefined } }
  loading.value = true
  loadError.value = ''
  try {
    let data
    try {
      data = await getCustomerTranslationRates(target, config)
    } catch (error) {
      // 排队超时返回 Retry-After；只重试读取，不自动重发保存。
      if (error.response?.status !== 503 || error.response?.headers?.['retry-after'] !== '1') throw error
      await new Promise(resolve => setTimeout(resolve, 1000))
      if (request.signal.aborted) return
      data = await getCustomerTranslationRates(target, config)
    }
    if (request.signal.aborted) return
    apply(data)
    if (!data.ready) loadError.value = '客户语种单价存储尚未初始化'
  } catch (error) {
    if (!request.signal.aborted) loadError.value = getLocalizedErrorMessage(error, '参考价加载失败')
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

function open() {
  if (!props.clientId || visible.value) return
  client = props.clientId
  visible.value = true
  void loadRates()
}
async function close(done){if(saving.value)return;if(signature()!==original&&props.canWrite){try{await ElMessageBox.confirm('参考价有未保存修改，确定放弃？','关闭参考价',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})}catch{return}}if(typeof done==='function')done();else visible.value=false}
function savePayload(){
  const items=draft.value.prices.map(ratePayload)
  if(!draft.value.catalog)return {version,items}
  const only=JSON.stringify(items)===JSON.stringify(JSON.parse(original)[0])
  return {version,items:only?[]:items,certificate_only:only,certificate_amounts:certificateAmounts()}
}
const syncData=ref(null)
function ordersSynced(){
  window.dispatchEvent(new CustomEvent('translation-finance-changed',{detail:{clientId:String(client),fromCustomer:true}}))
  historyTotal.value=null
  void loadHistory()
  emit('saved')
}
async function save(){
  if(!props.canWrite||!ready.value||saving.value||!await form.value?.validate().catch(()=>false)||saving.value)return
  const target=client,current=sequence
  saving.value=true
  saveError.value=''
  try{
    const data=await saveCustomerTranslationRates(target,savePayload(),{params:{sub_client_id:props.subClientId||undefined}})
    if(current!==sequence)return
    apply(data)
    historyPage.value=1
    historyTotal.value=null
    if(data.changedRateIds?.length)syncData.value=data
    else ElMessage.success('客户单价已保存')
    notifyInvoiceParties({kind:'translation-finance',clientId:String(target),subClientId:props.subClientId})
    emit('saved')
    void loadHistory()
  }catch(e){
    if(current===sequence)saveError.value=getLocalizedErrorMessage(e,'保存参考价失败')
  }finally{saving.value=false}
}
function resetDialog() {
  sequence++
  rateRequest?.abort()
  historyRequest?.abort()
  loading.value = false
  historyLoading.value = false
  ready.value = false
  draft.value = {prices:[]}
  original = '[[],null]'
  version = ''
  loadError.value = saveError.value = historyError.value = ''
  history.value = []
  historyTotal.value = null
  historyPage.value = 1
  expandedSections.value = []
}
watch(visible, value => { if (!value) {syncData.value=null;resetDialog()} }, { flush: 'sync' })
watch(()=>[props.clientId,props.subClientId],()=>{visible.value=false})
watch(expandedSections, sections => {
  if (sections.includes('history')) void loadHistory()
})
function refreshAutomaticRates(event){if(event.detail?.kind!=='translation-finance'||String(event.detail.clientId)!==String(props.clientId)||saving.value)return;if(visible.value&&signature()===original)void loadRates();refreshOrderHistory(event)}
connectInvoiceParties()
window.addEventListener(invoicePartiesEvent,refreshAutomaticRates)
onBeforeUnmount(()=>window.removeEventListener(invoicePartiesEvent,refreshAutomaticRates))
function refreshOrderHistory(event){
  if(visible.value&&event.detail?.clientId===String(client)){historyTotal.value=null;void loadHistory()}
}
onBeforeUnmount(()=>{resetDialog();window.removeEventListener('customer-order-finance-saved',refreshOrderHistory)})
onMounted(()=>{
  window.addEventListener('customer-order-finance-saved',refreshOrderHistory)
  if(props.openOnMount)void open()
})
</script>
<style scoped>
:global(.el-dialog.draggable-form-dialog.customer-reference-dialog:not(.has-window-geometry)){max-width:calc(100vw - 32px)}
:global(.customer-reference-dialog .el-collapse-item__header){box-sizing:border-box}
.certificate-prices{margin-bottom:20px;container-type:inline-size}
.certificate-prices p{margin:6px 0;font-size:13px;line-height:1.6;color:var(--el-text-color-regular)}
.certificate-directions{display:flex;flex-wrap:wrap;gap:2px 16px}
.certificate-table{width:100%;border-collapse:collapse;margin-top:12px;text-align:left;font-size:14px}
.certificate-table th,.certificate-table td{padding:8px 10px;border-bottom:1px solid var(--el-border-color-light)}
.certificate-table th{background:var(--el-fill-color-light);font-weight:600}
.certificate-variant{color:var(--el-text-color-regular)}
.certificate-rule :deep(.el-form-item){margin:0}
.certificate-rule :deep(.el-form-item__content){gap:4px 8px}
.certificate-rule :deep(.el-form-item__error){position:static;flex-basis:100%}
.certificate-rule :deep(.el-input-number),.certificate-rule :deep(.field-readonly){max-width:130px}
@container (max-width: 720px){
  .certificate-table,.certificate-table tbody{display:block}
  .certificate-table thead{display:none}
  .certificate-rule{display:grid;gap:6px;padding:12px 0;border-bottom:1px solid var(--el-border-color-light)}
  .certificate-rule td{display:grid;grid-template-columns:minmax(82px,30%) minmax(0,1fr);gap:8px;align-items:center;padding:0;border:0}
  .certificate-rule td::before{content:attr(data-label);font-size:12px;color:var(--el-text-color-regular)}
}
</style>
<style scoped>
.reference-rate-history { min-height: 36px; }
.customer-reference-rates>small,.rate-sync-help{color:#64748b;font-size:12px}.customer-reference-rates>small{margin-left:8px}:global(.customer-reference-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.customer-reference-dialog .el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.customer-reference-dialog .el-dialog__header),:global(.customer-reference-dialog .el-dialog__footer){flex-shrink:0}:global(.customer-reference-dialog .el-dialog__footer){border-top:1px solid #dbe3ec;background:#f8fafc}
</style>
