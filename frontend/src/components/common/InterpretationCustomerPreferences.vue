<template>
  <section v-loading="loading" class="oral-customer-preferences">
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <AppForm v-if="settings" :model="settings" label-position="top" data-auto-draft="off" :disabled="!canWrite||saving">
      <div class="preference-fields" :class="{'all-preferences':module==='all'}">
        <CustomerSettlementChoices v-if="!termsOnly" :settings="settings" :include-invoice-subject="module==='all'"
          :disabled="!canWrite||saving" @save="save" />
        <el-form-item v-if="module!=='all'" label="客户付款账期">
          <el-input v-model="terms" maxlength="300" placeholder="如月结30天，可自由填写" @change="save('collection_terms',$event)" />
        </el-form-item>
      </div>
    </AppForm>
    <small v-if="!termsOnly">{{ module==='all'?'合并统计笔译、口译、标注和招聘的母订单，子客户独立结算的项目单独统计。':'' }}每项取选择次数最多的值，并列时取最近登记的项目。人工调整后自动保存。</small>
    <template v-if="settings && module==='all' && !termsOnly">
      <small>对账单主体用于生成对账单，发票主体用于开票。只填写其中一项时，另一项会自动带入。如需使用不同主体，可分别修改。</small>
      <details class="subject-history" @toggle="historyOpen=$event.target.open">
        <summary>主体修改记录</summary>
        <el-table v-if="historyOpen" :data="settings.subject_history || []" max-height="340" border
          size="small" empty-text="暂无主体修改记录">
          <el-table-column label="修改时间" min-width="165">
            <template #default="{row}">{{ formatBusinessDateTime(row.at) }}</template>
          </el-table-column>
          <el-table-column label="操作人" prop="actor_name" min-width="95" />
          <el-table-column label="修改字段" min-width="110">
            <template #default="{row}">{{ row.field==='invoice_subject_key' ? '发票主体' : '对账单主体' }}</template>
          </el-table-column>
          <el-table-column label="修改前" min-width="105">
            <template #default="{row}">{{ subjectLabel(row.before) }}</template>
          </el-table-column>
          <el-table-column label="修改后" min-width="105">
            <template #default="{row}">{{ subjectLabel(row.after) }}</template>
          </el-table-column>
          <el-table-column label="修改方式" min-width="95">
            <template #default="{row}">{{ row.automatic ? '自动同步' : '人工调整' }}</template>
          </el-table-column>
        </el-table>
      </details>
    </template>
  </section>
</template>
<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {connectInvoiceParties,invoicePartiesEvent,notifyInvoiceParties} from '@/api/invoiceParties'
import AppForm from './AppForm.vue'
import {readOralPreferences,saveOralPreferences} from '@/api/interpretationSettlementSettings'
import CustomerSettlementChoices from './CustomerSettlementChoices.vue'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {financeSubjectLabels} from '@/utils/financeSubjects'
import {formatBusinessDateTime} from '@/utils/dateTime'
const props=defineProps({clientId:[String,Number],canWrite:Boolean,termsOnly:Boolean,module:{type:String,default:'interpretation'}})
const settings=ref(null),loading=ref(false),saving=ref(false),error=ref('')
const terms=ref('')
const historyOpen=ref(false)
const subjectLabel=key=>financeSubjectLabels[key] || key || '未填写'
watch(settings,value=>{terms.value=value?.collection_terms||''})
let controller
async function load(){
  controller?.abort()
  if(!props.clientId)return
  const request=controller=new AbortController()
  loading.value=true
  error.value=''
  try {
    const params={module:props.module,terms_only:props.termsOnly||undefined}
    const value=await readOralPreferences('client',props.clientId,{signal:request.signal,params})
    if(!request.signal.aborted)settings.value=value
  } catch(e) {
    if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'客户结算设置加载失败')
  } finally {
    if(!request.signal.aborted)loading.value=false
  }
}
async function save(key,value){
  if(saving.value||!props.canWrite||!settings.value)return
  saving.value=true
  error.value=''
  const {clientId,module}=props
  const patch={revision:settings.value.revision,[key]:value}
  if(module==='all')patch.versions=settings.value.versions
  try{
    const result=await saveOralPreferences('client',clientId,patch,module)
    if(clientId===props.clientId && module===props.module)settings.value=result
    notifyInvoiceParties({kind:module==='all'?'customer-statement-settings':'records',clientId})
    window.dispatchEvent(new CustomEvent('interpretation-settlement-settings-changed',{detail:{clientId}}))
  }catch(e){
    if(clientId!==props.clientId || module!==props.module)return
    if(e.response?.status===409)await load()
    error.value=getLocalizedErrorMessage(e,'客户结算设置保存失败')
  }finally{saving.value=false}
}
function refresh(event){
  if(saving.value || props.termsOnly || event.detail?.clientId!==props.clientId)return
  if(['statement-subject','customer-statement-settings','translation-finance','records','project-settlement'].includes(event.detail.kind))void load()
}
watch(()=>[props.clientId,props.module,props.termsOnly],()=>{settings.value=null;void load()},{immediate:true})
connectInvoiceParties()
window.addEventListener(invoicePartiesEvent,refresh)
onBeforeUnmount(()=>{controller?.abort();window.removeEventListener(invoicePartiesEvent,refresh)})
</script>
<style scoped>
.oral-customer-preferences{container-type:inline-size}
.preference-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(180px,100%),1fr));gap:10px 16px}
.all-preferences{grid-template-columns:repeat(auto-fit,minmax(min(165px,100%),1fr))}
@container (min-width:346px) and (width < 527px){
  .all-preferences > :first-child{grid-column:1/-1}
}
small{display:block;margin-top:10px;font-size:12px;color:var(--el-text-color-secondary);line-height:1.7}
.subject-history{margin-top:12px}
.subject-history summary{cursor:pointer;font-weight:600}
.subject-history[open] summary{margin-bottom:8px}
</style>
