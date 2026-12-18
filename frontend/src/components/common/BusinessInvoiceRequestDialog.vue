<template>
  <DraggableFormDialog :model-value="modelValue" invoice-guidance class="business-invoice-request" width="min(1000px, calc(100vw - 32px))" top="5vh" append-to-body :close-on-click-modal="false" :before-close="beforeClose" @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="开票需求／发票回执" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
    <div class="invoice-request-number">开票需求编号：{{request?(request.snapshot?.request_number||'历史需求未编号'):(requestNumber||'生成中…')}}</div><div ref="body" v-loading="busy">
      <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button link :disabled="busy" @click="load">重新加载</el-button></el-alert>
      <el-alert v-if="!loading&&!request&&blockedReason" :title="blockedReason" type="warning" :closable="false" />
      <el-empty v-if="!loading&&!error&&!preview&&!request" description="尚未加载开票资料"><el-button @click="load">加载开票资料</el-button></el-empty>
      <template v-if="preview&&!request">
        <p>{{preview.client_name}} · {{preview.month}}；接收人：{{preview.recipients.map(row=>row.full_name||row.name||row.username).join('、')||'尚未配置'}}</p>
        <el-tabs v-if="!multi" v-model="issuerMode"><el-tab-pane name="one" label="一主体多客户"/><el-tab-pane name="multiple" label="多主体多客户"/></el-tabs>
        <AppForm :model="draft" label-position="top" data-auto-draft="off">
          <template v-if="issuerMode==='one'"><el-form-item label="开票主体"><el-select v-model="draft.subject_key"><el-option v-for="row in preview.subjects" :key="row.key" :value="row.key" :label="row.title||row.company||row.name||row.key" /></el-select></el-form-item>
          <el-form-item label="发票类型"><el-select v-model="draft.invoice_type"><el-option v-for="row in types" :key="row.value" v-bind="row" /></el-select></el-form-item>
          <el-form-item v-if="draft.invoice_type.endsWith('_special')" label="税率"><el-select v-model="draft.tax_rate"><el-option v-for="rate in draft.subject_key==='guangzhou'?[6]:[1,3]" :key="rate" :value="rate" :label="rate+'%'" /></el-select></el-form-item>
</template><template v-if="issuerMode==='one'"><el-form-item v-for="row in buyers" :key="row.buyer_group" :label="multi?'合开发票抬头':row.project_name+' · 客户开票信息'"><el-select v-model="draft.buyer_choices[row.buyer_group]"><el-option v-for="(buyer,index) in row.buyer_options" :key="index" :value="index" :label="buyer.title||'未填写抬头'" /></el-select></el-form-item>
</template><el-form-item v-if="issuerMode==='one'" label="需求说明"><el-input v-model="draft.note" type="textarea" maxlength="2000" /></el-form-item>
          <template v-if="issuerMode==='multiple'"><details v-for="row in buyers" :key="row.buyer_group"><summary>{{row.client_name||row.project_name}} · 开票主体及客户开票信息</summary><InvoiceIssuerFields v-if="buyerIssuers[row.buyer_group]" v-model="buyerIssuers[row.buyer_group]" :subjects="preview.subjects" :recipients="preview.recipient_settings"/><el-form-item label="客户开票抬头"><el-select v-model="draft.buyer_choices[row.buyer_group]"><el-option v-for="(buyer,index) in row.buyer_options" :key="index" :value="index" :label="buyer.title||'未填写抬头'"/></el-select></el-form-item></details></template>
        </AppForm>
        <el-table :data="preview.projects" border max-height="280">
          <el-table-column v-if="multi" label="项目类型" width="106"><template #default="{row}">{{financeAmountModules[row.module]}}</template></el-table-column>
          <el-table-column prop="order_no" label="订单号" min-width="150" />
          <el-table-column prop="project_name" label="项目名称" min-width="240" />
          <el-table-column :label="multi?'开票金额':'含税开票金额'" min-width="170"><template #default="{row}">{{money(row.totals,row,row.module)}}</template></el-table-column>
        </el-table>
        <p v-if="multi" class="multi-total">{{preview.projects.length}} 个结算单元合开一张发票<strong>开票合计 {{money(preview.totals,preview.projects)}}</strong></p>
        <p v-else>发送后保留本次主体、客户开票信息及金额快照；接收人可发送回执并登记发票附件。</p>
      </template>
      <template v-if="request">
        <p>{{request.snapshot.client_name}} · {{request.snapshot.month}} · {{request.snapshot.sender}} · {{formatBusinessDateTime(request.created_at)}}</p>
        <p v-if="request.snapshot.issuer_mode!=='multiple'">开票主体：{{request.snapshot.subject.title||request.snapshot.subject.name}}；{{request.snapshot.invoice_type}}；{{request.completed_by?'已完成开票':'办理中'}}</p>
        <p v-if="request.snapshot.note">需求说明：{{request.snapshot.note}}</p>
        <el-table :data="request.snapshot.projects" border :max-height="multi?280:undefined">
          <el-table-column v-if="multi" label="项目类型" width="106"><template #default="{row}">{{financeAmountModules[row.module]}}</template></el-table-column>
          <el-table-column prop="order_no" label="订单号" min-width="150"/>
          <el-table-column v-if="!multi" label="开票主体／票种" min-width="220"><template #default="{row}">{{row.issuer?.subject?.title||row.issuer?.subject?.name||request.snapshot.subject.title||request.snapshot.subject.name}} · {{row.issuer?.invoice_type_label||request.snapshot.invoice_type}}<p v-if="row.issuer?.note">{{row.issuer.note}}</p></template></el-table-column>
          <el-table-column prop="project_name" label="项目名称" min-width="200"/>
          <el-table-column label="开票金额" min-width="140"><template #default="{row}">{{money(row.totals,row,row.module)}}</template></el-table-column>
          <el-table-column label="客户抬头" min-width="180">
          <template #default="{row}">
            <el-popover v-if="row.buyer?.title" popper-class="invoice-request-buyer" trigger="click" placement="left" :width="760"
              :title="(row.order_no || row.project_name) + ' · 客户开票信息'"
              :popper-style="{maxWidth:'calc(100vw - 32px)'}">
              <template #reference>
                <el-button link type="primary" class="buyer-title" @click.stop>{{row.buyer.title}}</el-button>
              </template>
              <div class="buyer-details">
                <el-descriptions :column="2" border size="small">
                  <el-descriptions-item v-for="field in invoicePartyFields" :key="field.key" :label="field.label"
                    :span="field.key==='remarks'?2:1">{{row.buyer[field.key]||'-'}}</el-descriptions-item>
                </el-descriptions>
              </div>
            </el-popover>
            <span v-else>未登记抬头</span>
          </template>
        </el-table-column><el-table-column v-if="!multi" label="已开发票及附件" min-width="220"><template #default="{row}"><ScreenshotText v-if="request.invoices?.[row.id]?.proofs" :text="request.invoices[row.id].proofs" /><span v-else>尚未登记</span></template></el-table-column></el-table>
        <template v-if="multi">
          <p class="multi-total">{{request.snapshot.projects.length}} 个结算单元合开一张发票<strong>开票合计 {{money(request.snapshot.totals,request.snapshot.projects)}}</strong></p>
          <ScreenshotText v-if="(!canProcess||request.completed_by)&&request.invoices?.[upload.project_id]?.proofs" :text="request.invoices[upload.project_id].proofs"/>
        </template>
        <AppForm v-if="canProcess&&!request.completed_by" :model="upload" :disabled="busy" label-position="top" data-auto-draft="off">
          <p v-if="multi">本次合开的发票仅需登记一次，附件和开票状态将同步至以上所有结算单元。</p>
          <el-form-item v-else label="登记项目发票"><el-select v-model="upload.project_id"><el-option v-for="row in request.snapshot.projects" :key="row.id" :value="row.id" :label="row.order_no+' · '+row.project_name" /></el-select></el-form-item>
          <el-form-item label="发票附件"><ScreenshotInput v-model="upload.proofs" type="textarea" allow-invoice-files :invoice-request-id="request.id" :invoice-order-no="request.snapshot.projects.find(row=>row.id===upload.project_id)?.order_no" @uploading-change="uploading=$event" /></el-form-item>
          <InvoiceProofDelete v-if="request.invoices?.[upload.project_id]?.proofs" :multi="multi"
            :disabled="busy||uploading||!receivedRequest" @confirm="act('upload',{...upload,proofs:''})"/>
          <el-alert v-if="!receivedRequest" title="请先发送收到回执，再登记发票及附件。" type="info" :closable="false" />
          <el-button :disabled="busy||uploading||!receivedRequest||!upload.project_id||!upload.proofs.trim()" @click="act('upload',{...upload,invoice_status:'issued'})">登记已开票及附件</el-button>
        </AppForm>
        <details v-if="request.proof_deletions?.length">
          <summary>发票删除记录（{{request.proof_deletions.length}}）</summary>
          <div v-for="record in request.proof_deletions" :key="record.id">
            {{record.name}} · {{formatBusinessDateTime(record.at)}}
            {{request.snapshot.projects.find(item=>item.id===record.project_id)?.order_no}}
            <ScreenshotText :text="record.proofs"/>
          </div>
        </details>
        <p>收到回执：{{receiptText(request.request_receipts)||'未收到'}}</p>
        <p v-if="request.completed_by">开票完成：{{request.completed_by.name}} · {{formatBusinessDateTime(request.completed_by.at)}}</p>
        <p>发票收到回执：{{receiptText(request.completion_receipts)||'未收到'}}</p>
        <p v-if="canProcess&&!request.completed_by&&!allInvoicesReady&&!multi">登记全部项目的已开发票及附件后，可以点击“开票完成”。</p>
      </template>
      <el-table v-if="!request&&history.length" :data="history" max-height="220"><el-table-column label="历史需求"><template #default="{row}">{{formatBusinessDateTime(row.created_at)}} · {{row.completed_by?'已完成':'办理中'}}</template></el-table-column><el-table-column label="查看" width="90"><template #default="{row}"><el-button link @click="setRequest(row)">查看</el-button></template></el-table-column></el-table>
    </div>
    <template #footer>
      <el-button :disabled="busy||uploading" @click="emit('update:modelValue',false)">关闭</el-button>
      <el-button v-if="request&&!requestId&&!multi" :disabled="busy||uploading" @click="load">返回发送需求</el-button>
      <el-tooltip v-if="!request" :content="blockedReason" :disabled="!blockedReason"><span><el-button type="primary" :loading="sending" :disabled="busy||!!blockedReason" @click="send">发送开票需求</el-button></span></el-tooltip>
      <el-button v-if="canProcess" :disabled="busy||uploading||receivedRequest" @click="act('receive')">{{receivedRequest?'已发送收到回执':'发送收到回执'}}</el-button>
      <el-button v-if="canProcess" type="primary" :disabled="busy||uploading||!receivedRequest||!allInvoicesReady||!!request.completed_by" @click="act('complete')">开票完成</el-button>
      <el-button v-if="request?.is_sender&&request.completed_by" :disabled="busy||uploading||request.has_received_completion" @click="act('receive_completion')">{{request.has_received_completion?'已确认收到发票':'确认收到发票'}}</el-button>
    </template>
  </DraggableFormDialog>
</template>
<script setup>
import InvoiceIssuerFields from './InvoiceIssuerFields.vue'
import InvoiceProofDelete from './InvoiceProofDelete.vue'
import {issuerDraft,issuerPayload,issuersReady} from '@/utils/invoiceIssuerGroups'
import {financeAmountModules,financeSummaryModule,formatFinanceMoney} from '@/utils/financeAmountDisplay'
import {computed,reactive,ref,watch,onBeforeUnmount} from 'vue'
import api from '@/api'
import {invoicePartyFields,notifyInvoiceParties} from '@/api/invoiceParties'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {createRequestUuid} from '@/utils/idempotency'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import ScreenshotInput from './ScreenshotInput.vue'
import ScreenshotText from './ScreenshotText.vue'
const props=defineProps({modelValue:Boolean,projectId:String,unitRef:Object,unitRefs:{type:Array,default:()=>[]},projectIds:{type:Array,default:()=>[]},statementRefs:{type:Array,default:()=>[]},requestId:String,module:{type:String,default:'interpretation'}}),emit=defineEmits(['update:modelValue','saved'])
const body=ref(),loading=ref(false),sending=ref(false),acting=ref(false),uploading=ref(false),error=ref(''),preview=ref(null),request=ref(null),history=ref([])
const multi=computed(()=>request.value ? request.value.module==='multi'||request.value.snapshot?.mode==='multi' : props.module==='multi')
const hasSelection=computed(()=>multi.value ? props.unitRefs.length>0 : !!props.projectId)
const canProcess=computed(()=>Boolean(request.value?.can_process??request.value?.is_recipient))
const busy=computed(()=>loading.value||sending.value||acting.value)
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const issuerMode=ref('one'),buyerIssuers=reactive({})
const draft=reactive({subject_key:'guangzhou',invoice_type:'electronic_normal',tax_rate:6,buyer_choices:{},note:''}),upload=reactive({project_id:'',proofs:'',invoice_status:'issued'})
function applyRecipientSubject(){const selected=preview.value?.recipient_settings?.[draft.subject_key];if(selected){preview.value.recipients=selected.recipients||[];preview.value.settings_revision=selected.settings_revision}}
watch(()=>draft.subject_key,key=>{draft.tax_rate=key==='guangzhou'?6:null;applyRecipientSubject()})
const types=[{value:'electronic_normal',label:'电子普通发票'},{value:'electronic_special',label:'电子专用发票'},{value:'paper_normal',label:'纸质普通发票'},{value:'paper_special',label:'纸质专用发票'}]
const buyers=computed(()=>[...new Map((preview.value?.projects||[]).map(row=>[row.buyer_group,row])).values()])
const blockedReason=computed(()=>{
  if(loading.value)return '正在加载开票资料'
  if(!hasSelection.value&&!props.requestId)return '请先选择需要开票的项目'
  if(!preview.value)return error.value?'开票资料加载失败，请重新加载':'请先加载开票资料'
  if(!preview.value.projects?.length)return '当前结算范围没有需开票项目，请先在财务表单确认发票需求'
  if(multi.value&&(buyers.value.length!==1||Object.keys(preview.value.totals||{}).length!==1||preview.value.projects.length!==props.unitRefs.length))return '请核对合开的结算单元、客户和币种，重新加载开票资料'
  if(issuerMode.value==='multiple'&&!issuersReady(buyerIssuers,preview.value.recipient_settings||{}))return '请补全每位客户的开票主体、税率及接收人'
  if(issuerMode.value==='one'&&!preview.value.subjects?.some(row=>row.key===draft.subject_key))return '请选择已配置的开票主体'
  if(issuerMode.value==='one'&&!preview.value.recipients?.length)return '该开票主体尚未配置接收人，请在财务管理 → 设置 → 开票接收人中配置'
  if(issuerMode.value==='one'&&draft.invoice_type.endsWith('_special')&&!(draft.subject_key==='guangzhou'?[6]:[1,3]).includes(draft.tax_rate))return '请选择与开票主体对应的专票税率'
  for(const row of buyers.value)if(!row.buyer_options?.[draft.buyer_choices[row.buyer_group]??0]?.title?.trim())return '请先填写并选择客户开票抬头'
  if(preview.value.projects.some(row=>!row.totals||!Object.keys(row.totals).length))return '请先补全项目的含税结算金额'
  return ''
})
const receivedRequest=computed(()=>Boolean(request.value?.has_received_request||request.value?.request_receipts?.[localStorage.getItem('user_id')]))
const allInvoicesReady=computed(()=>Boolean(request.value?.snapshot.projects?.length)&&request.value.snapshot.projects.every(row=>request.value.invoices?.[row.id]?.invoice_status==='issued'&&request.value.invoices[row.id].proofs))
const money=(value,client,module)=>formatFinanceMoney(value,module||(multi.value?financeSummaryModule(client):request.value?.module||props.module),'含税金额待补',client)
const receiptText=values=>Object.values(values||{}).map(row=>row.name+' '+formatBusinessDateTime(row.at)).join('；')
const requestNumber=ref('')
const path='/interpretation-customer-finance/invoice-requests'
let loadController,sequence=0,submitKey='',submitSignature=''
function beforeClose(done){if(!busy.value&&!uploading.value)done()}
function selectUpload(){const invoice=request.value?.invoices?.[upload.project_id];upload.proofs=invoice?.proofs||'';upload.invoice_status=invoice?.invoice_status||'issued'}
watch(()=>upload.project_id,selectUpload)
function setRequest(value){
  request.value=value
  if(multi.value||!value.snapshot.projects.some(row=>row.id===upload.project_id))upload.project_id=value.snapshot.projects[0]?.id||''
  selectUpload()
}
async function fetchPreview(signal){
  if(multi.value){
    const data=await api.post(`${path}/multi/preview`,{unit_refs:props.unitRefs},{signal,timeout:60000,skipDraftSubmit:true})
    return {data}
  }
  const projectPath=`${path}/project/${props.projectId}`
  const params={
    module:props.module,
    unit_ref:props.unitRef?JSON.stringify(props.unitRef):undefined,
    unit_refs:props.unitRefs.length?JSON.stringify(props.unitRefs):undefined,
    project_ids:props.projectIds.length?props.projectIds:undefined,
    statement_refs:props.statementRefs.length?JSON.stringify(props.statementRefs):undefined
  }
  const [current,previous]=await Promise.allSettled([
    api.get(`${projectPath}/preview`,{params,paramsSerializer:{indexes:null},signal}),
    api.get(`${projectPath}/history`,{params:{module:props.module},signal})
  ])
  if(current.status==='rejected')throw current.reason
  return {data:current.value,previous}
}
async function load(){
  loadController?.abort();const requestSequence=++sequence
  sending.value=false;acting.value=false
  if(!props.modelValue)return
  const controller=loadController=new AbortController()
  loading.value=true;error.value='';preview.value=null;request.value=null;history.value=[];submitKey='';submitSignature='';clearFieldSearch()
  try{
    if(props.requestId){const data=await api.get(`${path}/request/${props.requestId}`,{signal:controller.signal});if(requestSequence===sequence)setRequest(data);return}
    if(!hasSelection.value)throw new Error('请先选择需要开票的项目')
    if(!requestNumber.value){
      const number=await api.post('/invoice-workflow/request-number',null,{signal:controller.signal})
      if(requestSequence!==sequence||controller.signal.aborted)return
      requestNumber.value=number.request_number
    }
    const {data,previous}=await fetchPreview(controller.signal)
    if(requestSequence!==sequence||controller.signal.aborted)return
    if(!data||!Array.isArray(data.projects)||!Array.isArray(data.subjects))throw new Error('开票资料返回不完整，请重新加载')
    preview.value={...data,recipients:data.recipients||[]}
    draft.subject_key=data.projects[0]?.subject_key||data.projects[0]?.default_subject||data.subjects[0]?.key||'guangzhou'
    draft.invoice_type=data.projects[0]?.invoice_type||'electronic_normal';draft.tax_rate=draft.subject_key==='guangzhou'?6:null
    issuerMode.value='one';for(const key of Object.keys(buyerIssuers))delete buyerIssuers[key];for(const row of data.projects)buyerIssuers[row.buyer_group]=issuerDraft(row.subject_key||row.default_subject||'guangzhou',row.invoice_type||'electronic_normal')
    draft.buyer_choices=Object.fromEntries(data.projects.map(row=>[row.buyer_group,0]));draft.note='';applyRecipientSubject()
    if(previous?.status==='fulfilled')history.value=previous.value.items||[]
    else if(previous)error.value='开票历史加载失败，当前开票资料已加载，可继续发送或重新加载。'
  }catch(e){if(!controller.signal.aborted&&requestSequence===sequence)error.value=getLocalizedErrorMessage(e,'开票资料加载失败')}
  finally{if(requestSequence===sequence)loading.value=false}
}
async function send(){
  if(busy.value||blockedReason.value)return
  sending.value=true;error.value=''
  const currentSequence=sequence
  try{
    const scope=multi.value?{}:{
      unit_ref:props.unitRef,
      ...(props.projectIds.length?{project_ids:props.projectIds}:{}),
      ...(props.statementRefs.length?{statement_refs:props.statementRefs}:{})
    }
    const payload={...draft,...scope,request_number:requestNumber.value,unit_refs:props.unitRefs,issuer_mode:issuerMode.value,buyer_issuers:issuerMode.value==='multiple'?issuerPayload(buyerIssuers,preview.value.recipient_settings||{}):{},tax_rate:draft.invoice_type.endsWith('_special')?draft.tax_rate:null,
      settings_revision:preview.value.settings_revision,expected_user_ids:preview.value.recipients.map(row=>row.id),
      project_revisions:Object.fromEntries(preview.value.projects.map(row=>[row.id,row.revision]))}
    const signature=JSON.stringify(payload)
    if(!submitKey||signature!==submitSignature){submitKey=createRequestUuid();submitSignature=signature}
    const result=await api.post(multi.value?`${path}/multi/send`:`${path}/project/${props.projectId}/send`,{...payload,idempotency_key:submitKey},multi.value?{timeout:60000}:{params:{module:props.module}})
    if(currentSequence!==sequence)return
    setRequest(result);notifyInvoiceParties({kind:'statement-subject',clientId:result.snapshot.projects[0]?.client_id});emit('saved')
  }catch(e){if(currentSequence===sequence)error.value=getLocalizedErrorMessage(e,'开票需求发送失败')}
  finally{if(currentSequence===sequence)sending.value=false}
}
async function act(action,data={}){
  if(busy.value||uploading.value||!request.value)return
  acting.value=true;error.value='';const currentSequence=sequence
  try{const result=await api.post(`${path}/request/${request.value.id}`,{revision:request.value.revision,action,...data},multi.value?{timeout:60000}:{params:{module:request.value.module||props.module}});if(currentSequence!==sequence)return;setRequest(result);notifyInvoiceParties({kind:'statement-subject',clientId:result.snapshot.projects[0]?.client_id});emit('saved')}
  catch(e){if(currentSequence===sequence)error.value=getLocalizedErrorMessage(e,'发票回执操作失败')}
  finally{if(currentSequence===sequence)acting.value=false}
}
watch([()=>props.modelValue,()=>props.projectId,()=>props.requestId,()=>props.module,
  ()=>props.projectIds.join(','),()=>JSON.stringify(props.unitRefs)],()=>{
  requestNumber.value=''
  load()
},{immediate:true})
onBeforeUnmount(()=>{sequence++;loadController?.abort()})
</script>
<style>.business-invoice-request{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.business-invoice-request>.el-dialog__header,.business-invoice-request>.el-dialog__footer{flex:none}.business-invoice-request>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.business-invoice-request>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}</style>

<style scoped>
:global(.el-dialog.draggable-form-dialog.business-invoice-request:not(.has-window-geometry)){max-width:calc(100vw - 32px)}
.multi-total{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px 16px;padding:12px;background:var(--el-fill-color-light);border-radius:6px}
.multi-total strong{font-size:16px;font-variant-numeric:tabular-nums}
.buyer-title{white-space:normal;height:auto;text-align:left;line-height:1.5;overflow-wrap:anywhere}
.buyer-title :deep(span){white-space:normal;min-width:0}
:global(.invoice-request-buyer:not(.app-window-popover--maximized) > .app-window-popover__body){max-height:min(560px,60vh)}
.buyer-details{user-select:text;overflow-wrap:anywhere}
.buyer-details :deep(.el-descriptions__content){white-space:pre-wrap}
.buyer-details :deep(.el-descriptions__table){table-layout:fixed}
.invoice-request-number{text-align:right;font-weight:600;margin-bottom:12px;user-select:text}</style>
