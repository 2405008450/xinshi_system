<template>
  <el-row v-if="incomingMatched" :gutter="12">
    <el-col :xs="24" :md="16"><el-form-item label="付款时间"><ReadonlyField :model-value="paymentTimingLabel(timing)" source="auto" /></el-form-item></el-col>
    <el-col :xs="24" :md="8"><el-form-item label="付款方式"><ReadonlyField :model-value="method" source="auto" /></el-form-item></el-col>
  </el-row>
  <template v-else>
    <template v-if="modern">
      <strong class="customer-title">客户付款</strong>
      <el-row v-bind="paymentNotice" :gutter="12">
        <el-col :xs="24" :md="16"><PaymentPeriodFields :path="path+'.transfer'" :value="via" @change="setTransfer">
          <template #date-review><PaymentReviewLink :reader="reader" kind="date"/></template>
          <template #time-review><PaymentReviewLink :reader="reader" kind="time"/></template>
        </PaymentPeriodFields></el-col>
        <el-col :xs="24" :md="8"><el-form-item label="接受账户" :prop="path+'.transfer.method'" :rules="customerAccountRules">
          <PaymentAccountSelect ref="customerAccount" placeholder="请选择接受账户" :extra="workWechat" :model-value="via.method" @update:model-value="method=>editTransfer('method',method)"/>
          <PaymentReviewLink :reader="reader" kind="account"/>
        </el-form-item></el-col>
      </el-row>
    </template>
    <el-row v-else v-bind="paymentNotice" :gutter="12">
      <el-col :xs="24" :md="16"><PaymentPeriodFields :path="path" :value="period" @change="editCustomerPeriod">
          <template #date-review><PaymentReviewLink :reader="reader" kind="date"/></template>
          <template #time-review><PaymentReviewLink :reader="reader" kind="time"/></template>
        </PaymentPeriodFields></el-col>
      <el-col :xs="24" :md="8"><el-form-item label="付款方式" :prop="methodPath" :rules="accountRules">
        <PaymentAccountSelect ref="customerAccount" :model-value="method" @update:model-value="editReceiver"/>
          <PaymentReviewLink :reader="reader" kind="account"/>
      </el-form-item></el-col>
    </el-row>
  </template>
  <el-form-item label="客户支付截图及备注" label-position="top" class="customer-proof">
    <template #label>
      <span class="proof-title">客户支付截图及备注<slot name="status"/>
        <CustomerPaymentProofReader ref="reader" :timing="period" :overwrites="overwrites.customer" @restore-field="restoreField" :proofs="proofs" :method="method" :skip-comparison="!!via" @extracted="fill('customer',$event)"/>
      </span>
    </template>
    <ScreenshotInput :disabled="incomingMatched" :model-value="proofs" type="textarea" :rows="2" :maxlength="20000" placeholder="粘贴、拖入或上传客户支付截图，填写付款备注" upload-help="凭证修改或移除后可在付款修改记录中查看。" @update:model-value="$emit('update:proofs',$event)" @attachment-added="reader?.added($event)"/>
  </el-form-item>
  <div v-if="customerSuggestion.count">客户水单 {{customerSuggestion.count}} 张，合计 {{(customerSuggestion.cents/100).toFixed(2)}} {{customerSuggestion.code}}。合计与应收及登记实付一致后，按各张水单核对。启用中转后按负责人转款核对。</div>
  <div v-for="warning in suggestions.warnings" :key="warning" role="alert" class="proof-warning">{{warning}}</div>
  <div v-if="outOfOrder" class="proof-warning" role="alert">
    客户付款时间晚于客户经理转款时间，请核实。{{incomingMatched?'':'如有垫付等情况，可补充说明。留空也可保存。'}}
  </div>
  <el-form-item v-if="modern && (outOfOrder || via.remark)" label="中转时间说明（选填）" label-position="top" :prop="path+'.transfer.remark'">
    <ReadonlyField v-if="incomingMatched" :model-value="via.remark || '未填写'" source="locked"/>
    <el-input v-else type="textarea" :rows="2" :maxlength="2000" show-word-limit
      placeholder="例如，客户经理先行垫付，客户随后付款" :model-value="via.remark || ''"
      @update:model-value="value=>editTransfer('remark',value)"/>
  </el-form-item>
  <details v-if="!incomingMatched || via" ref="panel" class="transfer-panel" data-dialog-field-search-group data-dialog-field-search-group-title="中转后支付">
    <summary>中转后支付{{via?'（已启用）':''}}<span v-if="missingTransferProof" class="proof-warning"> · 缺少中转截图</span></summary>
    <details class="transfer-help">
      <summary>什么是中转后支付？</summary>
      <p>客户先将款项支付给客户专员，再由客户专员通过公司收款码或其他指定收款方式转交公司。</p>
    </details>
    <template v-if="!incomingMatched">
      <el-switch :model-value="!!via" active-text="启用中转后支付" @update:model-value="enable"/>
      <div v-if="missingTransferProof" class="proof-warning" role="alert">请补充客户经理支付截图。客户截图不能用于公司进账核对，缺少中转截图时不会自动关联这笔付款。</div>
      <template v-if="modern">
        <div v-bind="paymentNotice"><PaymentPeriodFields label-prefix="客户负责人" :path="path" :value="period" @change="emit('update:timing',$event)">
          <template #date-review><PaymentReviewLink :reader="transferReader" kind="date"/></template>
          <template #time-review><PaymentReviewLink :reader="transferReader" kind="time"/></template>
        </PaymentPeriodFields></div>
        <el-row v-bind="paymentNotice" :gutter="12">
          <el-col :xs="24" :md="8">
            <el-form-item label="付款方式" :prop="path+'.transfer.channel'" :rules="channelRules">
              <el-select filterable allow-create default-first-option clearable placeholder="选择或输入付款方式"
                :model-value="via.channel" @update:model-value="channel=>setTransfer({...via,channel:channel||''})">
                <el-option v-for="name in ['微信支付','支付宝','银行转账']" :key="name" :value="name"/>
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="8">
            <el-form-item label="付款账户" :prop="path+'.transfer.payer_account'">
              <el-input :model-value="via.payer_account||''" maxlength="255" placeholder="请输入付款账户"
                @update:model-value="value=>editTransfer('payer_account',value)"/>
          <PaymentReviewLink :reader="transferReader" kind="payer"/>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="8">
            <el-form-item label="接受账号" :prop="methodPath" :rules="receiverRules">
              <PaymentAccountSelect ref="managerAccount" placeholder="请选择接受账号" :model-value="method" @update:model-value="editReceiver"/>
          <PaymentReviewLink :reader="transferReader" kind="account"/>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="关联项目" :prop="path+'.transfer.project'" :rules="projectRules" ref="projectField">
          <TransferProjectSelect :module="module" :project="via.project" @select="selectProject"/>
        </el-form-item>
      </template>
      <template v-else-if="via">
        <PaymentPeriodFields :path="path+'.transfer'" :value="via" @change="setTransfer"/>
        <el-row v-bind="paymentNotice" :gutter="12">
          <el-col :xs="24" :md="12">
            <el-form-item label="支付方式" :prop="path+'.transfer.method'" :rules="methodRules">
              <el-select filterable allow-create default-first-option clearable placeholder="选择或输入支付方式"
                :model-value="via.method" @update:model-value="method=>setTransfer({...via,method})">
                <el-option v-for="name in ['微信支付','支付宝','银行转账']" :key="name" :value="name"/>
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="接受人姓名" :prop="path+'.transfer.recipient'" :rules="recipientRules">
              <el-select filterable clearable :model-value="via.recipient" placeholder="选择公司人员" :loading="loading"
                @visible-change="open=>open&&loadUsers()" @update:model-value="choose">
                <el-option v-if="via.recipient&&!users.some(user=>user.id===via.recipient)" :value="via.recipient" :label="via.name"/>
                <el-option v-for="user in users" :key="user.id" :value="user.id"
                  :label="user.display_name+'（'+user.username+'）'"/>
              </el-select>
              <el-button v-if="failed" link type="danger" @click="loadUsers">人员加载失败，重试</el-button>
            </el-form-item>
          </el-col>
        </el-row>
      </template>
    </template>
    <el-form-item v-if="via" label="客户经理支付截图及备注" label-position="top" class="customer-proof">
      <template #label>
        <span class="proof-title">客户经理支付截图及备注
          <CustomerPaymentProofReader ref="transferReader" :timing="period" :overwrites="overwrites.manager" @restore-field="restoreField" label="客户经理支付截图" :proofs="via.proofs" :method="method" @extracted="fill('manager',$event)"/>
        </span>
      </template>
      <ScreenshotInput :disabled="incomingMatched" :model-value="via.proofs||''" type="textarea" :rows="2" :maxlength="20000"
        placeholder="粘贴、拖入或上传客户经理支付截图，填写付款备注"
        upload-help="凭证修改或移除后可在付款修改记录中查看。"
        @update:model-value="proofs=>setTransfer({...via,proofs})"
        @attachment-added="transferReader?.added($event)"/>
    </el-form-item>
  </details>
</template>
<script setup>
import {usePaymentNotice} from '@/composables/usePaymentNotice'
const paymentNotice=usePaymentNotice()
import PaymentReviewLink from './PaymentReviewLink.vue'
import ScreenshotInput from './ScreenshotInput.vue'
import CustomerPaymentProofReader from './CustomerPaymentProofReader.vue'
import TransferProjectSelect from './TransferProjectSelect.vue'
import {computed,ref,onBeforeUnmount,nextTick,watch} from 'vue'
import {getUserOptions} from '@/api/users'
import {paymentTimingLabel,customerPaidAfterTransfer} from '@/utils/paymentTiming'
import {screenshotIds} from '@/utils/screenshotReferences'
import ReadonlyField from './ReadonlyField.vue'
import PaymentPeriodFields from './PaymentPeriodFields.vue'
import PaymentAccountSelect from './PaymentAccountSelect.vue'
import {restorePaymentField,paymentField,proofPatch,proofSuggestion,customerProofSuggestion} from '@/utils/paymentProofFill'
const props=defineProps({module:{type:String,default:'translation'},incomingMatched:Boolean,timing:Object,path:String,methodPath:String,method:String,proofs:{type:String,default:''},amount:Number,currency:String})
const emit=defineEmits(['update:proofs','update:method','update:timing','fill'])
const period=computed(()=>props.timing||{})
const via=computed(()=>period.value.transfer)
const modern=computed(()=>via.value?.channel!=null||!!via.value?.project)
const missingTransferProof=computed(()=>!!via.value && !screenshotIds(via.value.proofs||'').length)
const panel=ref(),transferReader=ref()
const reader=ref()
defineExpose({reader})
const customerAccount=ref(),managerAccount=ref()
const defaults={}
function editCustomerPeriod(value){
  delete defaults.customerPeriod
  emit('update:timing',value)
}
function editTransfer(key,value){
  delete defaults[key]
  setTransfer({...via.value,[key]:value})
}
function editReceiver(value){
  delete defaults.customerAccount
  delete defaults.receiver
  emit('update:method',value)
}
const customerSuggestion=computed(()=>{
  const selected=modern.value ? via.value.method : props.method
  return customerProofSuggestion(reader.value?.documents,customerAccount.value?.names||[],'客户支付截图',
    modern.value && selected===defaults.method ? '' : selected)
})
watch(()=>props.amount,value=>{if(value!==defaults.amount)delete defaults.amount})
function suggestionsFor(source){
  const customer=customerSuggestion.value
  const manager=proofSuggestion(transferReader.value?.documents,managerAccount.value?.names||[],'中转后支付截图',
    props.method===defaults.receiver ? '' : props.method)
  const timing={...period.value}
  let method=props.method
  // 仅本次启用时产生、且用户未编辑过的默认值可被明确识别的账户替换。
  if(modern.value && source){
    timing.transfer={...via.value}
    if(source==='customer' && customer.account && via.value.method===defaults.method)timing.transfer.method=''
    if(source==='manager'){
      if(manager.account && method===defaults.receiver)method=''
      if(manager.payer && manager.payer.length<=255 && via.value.payer_account===defaults.payer_account)timing.transfer.payer_account=''
    }
  }
  const amount=source==='customer' && customer.count && props.amount===defaults.amount?null:props.amount
  return proofPatch({source,timing,method,amount,code:props.currency||'CNY',modern:modern.value,customer,manager})
}
const overwrites=ref({customer:[],manager:[]})
function restoreField(change){
  if(props.incomingMatched)return
  const patch=restorePaymentField(props,change,modern.value)
  if(!patch)return
  overwrites.value[change.source]=overwrites.value[change.source].filter(c=>c!==change)
  emit('fill',patch)
}
watch(()=>[props.timing,props.amount,props.method,modern.value,props.incomingMatched],()=>{
  for(const source of ['customer','manager']){
    const list=overwrites.value[source]
    for(const kind of new Set(list.map(c=>c.kind))){
      const current=paymentField(source,kind,modern.value).reduce((v,k)=>v?.[k],props)
      if(props.incomingMatched||list.find(c=>c.kind===kind).after!==current)
        overwrites.value[source]=overwrites.value[source].filter(c=>c.kind!==kind)
    }
  }
},{deep:true})
const suggestions=computed(()=>suggestionsFor(null))
let disposed=false
onBeforeUnmount(()=>{disposed=true})
async function fill(source,id){
  await nextTick()
  if(disposed)return
  const account=source==='manager'?managerAccount:customerAccount
  if(account.value?.loading){
    const stop=watch(()=>account.value?.loading,loading=>{
      if(!loading){stop();if(!disposed)fill(source,id)}
    })
    return
  }
  const current=source==='manager'?transferReader.value:reader.value
  if(props.incomingMatched||!current?.ids.includes(id)||via.value&&!modern.value)return
  const {patch,changes}=suggestionsFor(source)
  for(const change of changes){
    const list=overwrites.value[source]
    const last=list.find(c=>c.kind===change.kind)
    if(last && last.after!==change.before)overwrites.value[source]=list.filter(c=>c.kind!==change.kind)
    overwrites.value[source].unshift({...change,source})
  }
  if(patch.amount)defaults.amount=patch.amount
  if(!via.value && source==='customer'){
    if(patch.method)defaults.customerAccount=patch.method
    if(patch.timing && !period.value.date && !period.value.time)defaults.customerPeriod=patch.timing
  }
  if(patch.method)delete defaults.receiver
  if(patch.timing?.transfer?.method!==via.value?.method && patch.timing)delete defaults.method
  if(patch.timing?.transfer?.payer_account!==via.value?.payer_account && patch.timing)delete defaults.payer_account
  if(Object.keys(patch).length)emit('fill',patch)
}
const users=ref([]),loading=ref(false),failed=ref(false)
const controller=new AbortController()
onBeforeUnmount(()=>controller.abort())
async function loadUsers(){
  if(loading.value||users.value.length)return
  loading.value=true
  failed.value=false
  try{
    const entries=new Map()
    while(true){
      const batch=await getUserOptions({limit:50,skip:entries.size},controller.signal)
      const before=entries.size
      for(const user of batch)entries.set(user.id,user)
      if(batch.length<50||before===entries.size)break
    }
    users.value=[...entries.values()]
  }catch{failed.value=true}finally{loading.value=false}
}
function setTransfer(transfer){emit('update:timing',{...period.value,transfer})}
const outOfOrder=computed(()=>modern.value && customerPaidAfterTransfer(period.value))
const operator=localStorage.getItem('user_full_name')?.trim()||localStorage.getItem('user_name')?.trim()
const workWechat=operator?operator+'工作微信':''
const projectField=ref()
function selectProject(project){
  setTransfer({...via.value,project})
  nextTick(()=>projectField.value?.clearValidate())
}
async function enable(on){
  const moveAccount=on && !!defaults.customerAccount && props.method===defaults.customerAccount
  const applyDefault=on?!props.method||moveAccount:!!defaults.receiver&&props.method===defaults.receiver
  const transfer=on?{method:workWechat,channel:'微信支付',operator_name:operator||'',
    payer_account:operator?operator+'公司微信':''}:null
  defaults.method=transfer?.method
  defaults.payer_account=transfer?.payer_account
  defaults.receiver=on&&applyDefault?'LULU微信':null
  if(moveAccount)transfer.method=props.method
  const {date,time,start,end}=period.value
  if(on && (date||time) && !start && !end && defaults.customerPeriod && defaults.customerPeriod.date===date && defaults.customerPeriod.time===time){
    Object.assign(transfer,{date,time})
    emit('update:timing',{...period.value,date:null,time:null,transfer})
  }else setTransfer(transfer)
  delete defaults.customerPeriod
  delete defaults.customerAccount
  await nextTick()
  if(applyDefault)emit('update:method',on?'LULU微信':'')
}
function choose(recipient){
  const user=users.value.find(item=>item.id===recipient)
  setTransfer({...via.value,recipient,name:user?.display_name})
}
function required(check,message){
  return [{required:true,validator:(_rule,_value,done)=>{
    const valid=check()
    if(!valid&&via.value)panel.value.open=true
    done(valid?undefined:new Error(message))
  }}]
}
const channelRules=required(()=>via.value?.channel?.trim(),'请选择或输入付款方式')
const projectRules=required(()=>via.value?.project?.project_id&&via.value.project.module===props.module,'请搜索并选择关联项目')
const customerAccountRules=required(()=>via.value?.method?.trim(),'请选择接受账户')
const methodRules=required(()=>via.value?.method?.trim(),'请选择或输入支付方式')
const recipientRules=required(()=>via.value?.recipient,'请选择接受人姓名')
const receiverRules=required(()=>props.method?.trim(),'请选择接受账号')
const accountRules=required(()=>props.method?.trim(),'请选择付款方式')
</script>
<style scoped>
:global(.el-message.payment-entry-notice){pointer-events:none}
.customer-title{display:block;margin-bottom:12px;font-weight:700}
.transfer-panel{border:1px solid var(--el-border-color-light);border-radius:6px;margin:8px 0 16px;padding:10px 14px}
.transfer-panel summary{cursor:pointer;font-weight:600}
.transfer-help{margin-top:8px;font-size:13px;color:var(--el-text-color-secondary)}
.transfer-help summary{font-weight:400}
.transfer-help p{margin:4px 0;line-height:1.6}
.transfer-panel .el-switch{margin:8px 0}
.customer-proof{min-width:0}
.proof-warning{color:#b42318;line-height:1.6;overflow-wrap:anywhere}
.customer-proof :deep(.el-form-item__label){width:100%!important;height:auto;white-space:normal}.proof-title{display:flex;width:100%;min-width:0;align-items:center;gap:8px;flex-wrap:wrap}
</style>
