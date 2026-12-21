<template>
 <DraggableFormDialog model-value append-to-body class="invoice-adjustment-dialog" width="min(1050px,calc(100vw - 32px))" top="5vh" :close-on-click-modal="false" :before-close="beforeClose" @update:model-value="emit('close')">
  <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="request?'作废与红冲需求':'发送作废与红冲需求'" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><strong style="user-select:text;cursor:text" @mousedown.stop>{{number}}</strong></template></DialogFieldSearchHeader></template>
  <div ref="body" v-loading="loading||busy">
   <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link :disabled="busy" @click="reloadRequest">重新加载</el-button></el-alert>
   <el-alert v-if="request&&!request.is_recipient&&!request.completed" type="info" :closable="false"
     :title="'等待指定开票人处理（'+snapshot.recipients.map(p=>p.name).join('、')+'），当前账号仅可查看。'"/>
   <AppForm :model="form" label-position="top">
    <el-form-item label="需求类型"><el-radio-group v-if="!request" v-model="form.kind" @change="loadPreview"><el-radio-button value="void">作废</el-radio-button><el-radio-button value="red">红冲</el-radio-button></el-radio-group><span v-else>{{request.kind==='void'?'作废':'红冲'}}</span></el-form-item>
    <el-form-item label="需求编号"><ReadonlyField :model-value="number||'生成中…'" source="auto"/></el-form-item>
    <el-form-item label="接收人"><span>{{snapshot?.recipients?.map(person=>person.name).join('、')||'-'}}</span></el-form-item>
    <el-form-item label="说明"><ScreenshotInput v-if="!request" v-model="form.note" type="textarea" :rows="3"/><ScreenshotText v-else :text="request.note||'-'"/></el-form-item>
   </AppForm>
   <el-alert v-if="!request&&snapshot?.confirm_required" type="warning" :closable="false" title="所选发票非当月开具，或历史开票日期未记录。发送作废需求前需要确认。"/>
   <section v-for="unit in snapshot?.units||[]" :key="unitKey(unit)" class="adjustment-unit">
    <strong><template v-if="snapshot.module==='multi'">{{ledgerTypes[unit.scope.module]}} · </template>{{unit.client_name}} · {{unit.scope.label}}</strong>
    <p v-if="unit.processing_result">处理完成：{{unit.processing_result.name}} · {{formatBusinessDateTime(unit.processing_result.at)}}</p>
    <p>开票日期：{{formatBusinessDateTime(unit.issued_at)}} · {{invoiceStatusLabel(unit.invoice_status)}}</p>
    <details><summary>开票主体资料</summary><el-descriptions :column="2" border size="small"><el-descriptions-item label="主体">{{unit.issuer_snapshot?.issuer?.subject?.name||unit.issuer_snapshot?.subject?.name||'-'}}</el-descriptions-item><el-descriptions-item v-for="field in invoicePartyFields" :key="field.key" :label="field.label">{{(unit.issuer_snapshot?.issuer?.subject?.party||unit.issuer_snapshot?.subject?.party||{})[field.key]||'-'}}</el-descriptions-item></el-descriptions></details>
    <details><summary>客户开票信息</summary><el-descriptions :column="2" border size="small"><el-descriptions-item v-for="field in invoicePartyFields" :key="field.key" :label="field.label">{{unit.issuer_snapshot?.project?.buyer?.[field.key]||unit.issuer_snapshot?.project?.client_party?.[field.key]||unit.issuer_snapshot?.project?.party?.[field.key]||'-'}}</el-descriptions-item></el-descriptions></details>
    <details><summary>结算单元、票种、税率与当时开票说明</summary><el-descriptions :column="2" border size="small"><el-descriptions-item label="结算单元">{{unit.scope.label}}</el-descriptions-item><el-descriptions-item label="金额">{{formatFinanceAmounts(unit.scope.amounts,unit.scope.module,unit.scope.client_id||unit.client_id)}}</el-descriptions-item><el-descriptions-item label="票种">{{unit.issuer_snapshot?.issuer?.invoice_type_label||unit.issuer_snapshot?.invoice_type||'-'}}</el-descriptions-item><el-descriptions-item label="税率">{{unit.issuer_snapshot?.issuer?.tax_rate??unit.issuer_snapshot?.tax_rate??'-'}}%</el-descriptions-item><el-descriptions-item label="开票说明" :span="2"><ScreenshotText :text="unit.issuer_snapshot?.issuer?.note||unit.issuer_snapshot?.note||'-'"/></el-descriptions-item></el-descriptions></details>
    <details><summary>查看发票文件{{request?.kind==='red'&&request.completed?'（原票及红冲票）':''}}</summary><ReadonlyField :model-value="request?.result_files?.[unitKey(unit)]||unit.invoice?.proofs||'尚未登记发票文件'" type="textarea" source="auto"/><ScreenshotText :text="request?.result_files?.[unitKey(unit)]||unit.invoice?.proofs||''"/></details>
    <p v-if="unit.invoice?.multi_request_id">合开需求 {{unit.invoice.request_number}}，作废或红冲将同步处理整张发票。</p>
    <AppForm v-if="(!unit.proof_key||unitKey(unit)===unit.proof_key)&&request?.kind==='red'&&canUpload(unit)" :model="proofs" label-position="top"><el-form-item label="上传红冲发票"><ScreenshotInput v-model="proofs[unitKey(unit)]" type="textarea" :rows="3" allow-invoice-files :invoice-request-id="request.id" @uploading-change="setUploading(unit,$event)"/><ScreenshotText :text="proofs[unitKey(unit)]||''"/></el-form-item></AppForm>
   </section>
   <template v-if="request"><p>发送人：{{request.sender}} · {{formatBusinessDateTime(request.created_at)}}</p><p>需求收到回执：{{Object.values(request.receipts||{}).map(row=>row.name+' · '+formatBusinessDateTime(row.at)).join('；')||'未收到'}}</p><p v-if="request.completed">执行人：{{request.completed.name}} · {{formatBusinessDateTime(request.completed.at)}}</p></template>
  </div>
  <template #footer>
    <div v-if="error" class="adjustment-error" role="alert">{{error}}</div>
    <span v-else-if="uploading" role="status">发票文件上传中，请稍候</span>
    <span v-else-if="busy" role="status">正在提交，请勿重复点击</span>
    <el-button :disabled="busy||uploading" @click="close">关闭</el-button><el-button v-if="!request&&!requestId" type="primary" :loading="busy" :disabled="loading||busy||!snapshot||!number" @click="send">发送{{form.kind==='void'?'作废':'红冲'}}需求</el-button><el-button v-if="request?.is_recipient&&!received&&!request.completed&&!request.has_completed" type="primary" :loading="busy" :disabled="loading||busy" @click="act('receive')">需求收到回执</el-button><el-button v-if="request?.is_recipient&&received&&!request.completed&&!request.has_completed" type="primary" :loading="busy" :disabled="loading||busy||uploading" @click="act('complete')">确认{{request.kind==='void'?'已作废':'已红冲'}}</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import {computed,onBeforeUnmount,onMounted,reactive,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {screenshotParts} from '@/utils/screenshotReferences'
import api from '@/api'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import AppForm from './AppForm.vue'
import ReadonlyField from './ReadonlyField.vue'
import ScreenshotInput from './ScreenshotInput.vue'
import ScreenshotText from './ScreenshotText.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {invoiceStatusLabel} from '@/utils/documentRequirements'
import {formatFinanceAmounts} from '@/utils/interpretationCustomerFinance'
import {ledgerTypes} from '@/utils/ledgerTypes'
const unitKey=unit=>unit.adjustment_key||unit.scope.unit_id
import {invoicePartyFields} from '@/api/invoiceParties'
import {createUuid} from '@/utils/uuid'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({module:{type:String,default:'translation'},refs:{type:Array,default:()=>[]},requestId:String}),emit=defineEmits(['close','saved'])
const body=ref(),loading=ref(false),busy=ref(false),error=ref(''),request=ref(),snapshot=ref(),numbers=reactive({}),proofs=reactive({}),form=reactive({kind:'void',note:''})
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const pendingUploads=reactive(new Set())
const uploading=computed(()=>pendingUploads.size>0)
function setUploading(unit,active){
  if(active)pendingUploads.add(unitKey(unit))
  else pendingUploads.delete(unitKey(unit))
}
const canUpload=unit=>request.value?.is_recipient&&received.value&&!request.value.completed&&!request.value.has_completed&&
  !unit.processing_result&&(unit.assigned_to_me??true)
const number=computed(()=>request.value?.request_number||numbers[form.kind]),received=computed(()=>request.value?.has_received??!!request.value?.receipts?.[localStorage.getItem('user_id')])
let sequence=0;const key=createUuid()
async function loadPreview(){const seq=++sequence,kind=form.kind;loading.value=true;error.value='';try{if(!numbers[kind])numbers[kind]=(await api.post('/invoice-workflow/request-number',null,{params:{prefix:kind==='void'?'IV':'RI'}})).request_number;const data=await api.post('/invoice-lifecycle/preview',{module:props.module,refs:props.refs,kind});if(seq===sequence)snapshot.value=data}catch(e){if(seq===sequence)error.value=getLocalizedErrorMessage(e,'需求资料读取失败')}finally{if(seq===sequence)loading.value=false}}
async function reloadRequest(){const id=props.requestId||request.value?.id;if(!id)return loadPreview();loading.value=true;try{request.value=await api.get('/invoice-lifecycle/requests/'+id);snapshot.value=request.value.snapshot;error.value=''}catch(e){error.value=getLocalizedErrorMessage(e,'读取需求失败')}finally{loading.value=false}}
async function load(){if(!props.requestId)return loadPreview();loading.value=true;try{request.value=await api.get('/invoice-lifecycle/requests/'+props.requestId);snapshot.value=request.value.snapshot}catch(e){error.value=getLocalizedErrorMessage(e,'读取作废红冲需求失败')}finally{loading.value=false}}
async function send(){if(busy.value)return;let confirmed=false;if(snapshot.value.confirm_required){try{await ElMessageBox.confirm('发票不是当月开具，或原开票日期未记录。确认仍发送作废需求？','跨月作废确认',{type:'warning',confirmButtonText:'确认发送',cancelButtonText:'返回核对'});confirmed=true}catch{return}}busy.value=true;try{request.value=await api.post('/invoice-lifecycle/requests',{module:props.module,refs:props.refs,...form,request_number:number.value,idempotency_key:key,cross_month_confirmed:confirmed});snapshot.value=request.value.snapshot;emit('saved')}catch(e){error.value=getLocalizedErrorMessage(e,'发送失败')}finally{busy.value=false}}
async function act(action){
  if(busy.value||loading.value||uploading.value||!request.value?.is_recipient)return
  const current=request.value
  const url='/invoice-lifecycle/requests/'+current.id
  const files={}
  if(action==='complete'&&current.kind==='red'){
    for(const unit of current.snapshot.units.filter(canUpload)){
      const key=unit.proof_key||unitKey(unit)
      if(!screenshotParts(proofs[key]).some(part=>part.id)){
        error.value='请先上传红冲发票文件（'+unit.scope.label+'）'
        return
      }
      files[key]=proofs[key]
    }
  }
  busy.value=true
  error.value=''
  const finished=r=>action==='receive'?r.has_received||r.receipts?.[localStorage.getItem('user_id')]:r.has_completed||r.completed
  try{
    let result
    try{
      result=await api.post(url,{revision:current.revision,action,proofs:files},{retry:false,timeout:60000})
    }catch(e){
      const status=e.response?.status
      if(status&&status<500&&status!==409)throw e
      // 只读核实提交结果，禁止自动重发红冲。
      try{result=await api.get(url,{retry:false,timeout:15000})}
      catch{error.value='暂时无法确认提交结果，请重新加载核实后再操作。已保留上传文件。';return}
      if(!finished(result)){
        error.value=getLocalizedErrorMessage(e,'提交失败')+'。尚未确认完成，已保留填写内容。'
        return
      }
    }
    request.value=result
    snapshot.value=result.snapshot
    for(const key of Object.keys(proofs))delete proofs[key]
    ElMessage.success(action==='receive'?'收到回执已提交':current.kind==='red'?'已确认红冲':'已确认作废')
    emit('saved')
  }catch(e){error.value=getLocalizedErrorMessage(e,'处理失败')}
  finally{busy.value=false}
}
async function canClose(){if(busy.value||uploading.value)return false;if((!request.value&&form.note.trim())||(!request.value?.completed&&Object.values(proofs).some(Boolean))){try{await ElMessageBox.confirm('需求说明或发票文件尚未提交，确认放弃？','未提交的需求内容',{type:'warning',confirmButtonText:'放弃修改',cancelButtonText:'继续填写'})}catch{return false}}return true}
async function beforeClose(done){if(await canClose())done()}
async function close(){if(await canClose())emit('close')}
onMounted(load);onBeforeUnmount(()=>sequence++)
</script>
<style>.invoice-adjustment-dialog .adjustment-error{color:var(--el-color-danger);text-align:left;overflow-wrap:anywhere;max-height:12vh;overflow:auto;margin-bottom:8px}.invoice-adjustment-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.invoice-adjustment-dialog>.el-dialog__header,.invoice-adjustment-dialog>.el-dialog__footer{flex:none}.invoice-adjustment-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.invoice-adjustment-dialog .adjustment-unit{padding:14px;border:1px solid var(--el-border-color-light);border-radius:8px;margin:14px 0}.invoice-adjustment-dialog details{margin:12px 0}.invoice-adjustment-dialog summary{cursor:pointer}.invoice-adjustment-dialog .el-descriptions__content{overflow-wrap:anywhere}</style>
