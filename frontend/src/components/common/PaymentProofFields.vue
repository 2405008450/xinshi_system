<template>
  <el-row v-if="incomingMatched" :gutter="12">
    <el-col :xs="24" :md="16"><el-form-item label="付款时间"><ReadonlyField :model-value="paymentTimingLabel(timing)" source="auto" /></el-form-item></el-col>
    <el-col :xs="24" :md="8"><el-form-item label="付款方式"><ReadonlyField :model-value="method" source="auto" /></el-form-item></el-col>
  </el-row>
  <template v-else>
  <details ref="panel" class="transfer-panel" data-dialog-field-search-group data-dialog-field-search-group-title="中转付款">
    <summary>中转付款{{via?'（已启用）':''}}</summary>
    <details class="transfer-help">
      <summary>什么是中转付款？</summary>
      <p>客户先将款项支付给客户专员，再由客户专员通过公司收款码或其他指定收款方式转交公司。</p>
    </details>
    <el-switch :model-value="!!via" active-text="启用中转付款" @update:model-value="enable"/>
    <template v-if="modern">
      <PaymentPeriodFields label-prefix="客户负责人" :path="path" :value="period" @change="emit('update:timing',$event)"/>
      <el-row :gutter="12">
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
              @update:model-value="payer_account=>setTransfer({...via,payer_account})"/>
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="8">
          <el-form-item label="接受账号" :prop="methodPath" :rules="receiverRules">
            <PaymentAccountSelect placeholder="请选择接受账号" :model-value="method" @update:model-value="emit('update:method',$event)"/>
          </el-form-item>
        </el-col>
      </el-row>
      <el-form-item label="关联项目" :prop="path+'.transfer.project'" :rules="projectRules" ref="projectField">
        <TransferProjectSelect :module="module" :project="via.project" @select="selectProject"/>
      </el-form-item>
    </template>
    <template v-else-if="via">
      <PaymentPeriodFields :path="path+'.transfer'" :value="via" @change="setTransfer"/>
      <el-row :gutter="12">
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
    <el-form-item v-if="via" label="客户经理支付截图及备注">
      <ScreenshotInput :model-value="via.proofs||''" type="textarea" :rows="2" :maxlength="20000"
        placeholder="粘贴、拖入或上传客户经理支付截图，填写付款备注"
        upload-help="凭证修改或移除后可在付款修改记录中查看。"
        @update:model-value="proofs=>setTransfer({...via,proofs})"/>
    </el-form-item>
    <div ref="proofTarget"/>
  </details>
  <template v-if="modern">
    <strong class="customer-title">客户付款</strong>
    <el-row :gutter="12">
      <el-col :xs="24" :md="16"><PaymentPeriodFields :path="path+'.transfer'" :value="via" @change="setTransfer"/></el-col>
      <el-col :xs="24" :md="8"><el-form-item label="接受账户" :prop="path+'.transfer.method'" :rules="customerAccountRules">
        <PaymentAccountSelect placeholder="请选择接受账户" :extra="workWechat" :model-value="via.method" @update:model-value="method=>setTransfer({...via,method})"/>
      </el-form-item></el-col>
    </el-row>
  </template>
  <el-row v-else :gutter="12">
    <el-col :xs="24" :md="16"><PaymentPeriodFields :path="path" :value="period" @change="emit('update:timing',$event)"/></el-col>
    <el-col :xs="24" :md="8"><el-form-item label="付款方式" :prop="methodPath" :rules="accountRules">
      <PaymentAccountSelect :model-value="method" @update:model-value="emit('update:method',$event)"/>
    </el-form-item></el-col>
  </el-row>
  </template>
  <el-form-item v-if="incomingMatched&&via?.proofs" label="客户经理支付截图及备注">
    <ScreenshotInput disabled :model-value="via.proofs" type="textarea" :rows="2"/>
  </el-form-item>
  <div class="payment-proof-pair" :class="{transferred:complete}"><el-form-item label="信实收款截图及备注"><ScreenshotInput :disabled="incomingMatched" :model-value="receiptProofs" type="textarea" :rows="2" :maxlength="20000" placeholder="粘贴、拖入或上传信实收款截图，填写收款备注" @update:model-value="$emit('update:receiptProofs',$event)"/></el-form-item>
    <Teleport :to="proofTarget||'body'" :disabled="!complete">
      <el-form-item label="客户支付截图及备注" label-position="top" class="customer-proof">
        <template #label>
          <span class="proof-title">客户支付截图及备注<slot name="status"/>
            <CustomerPaymentProofReader ref="reader" :proofs="proofs" :method="method"/>
          </span>
        </template>
        <ScreenshotInput :disabled="incomingMatched" :model-value="proofs" type="textarea" :rows="2" :maxlength="20000" placeholder="粘贴、拖入或上传客户支付截图，填写付款备注" upload-help="凭证修改或移除后可在付款修改记录中查看。" @update:model-value="$emit('update:proofs',$event)" @attachment-added="reader?.added($event)"/>
      </el-form-item>
    </Teleport>
  </div>
</template>
<script setup>
import ScreenshotInput from './ScreenshotInput.vue'
import CustomerPaymentProofReader from './CustomerPaymentProofReader.vue'
import TransferProjectSelect from './TransferProjectSelect.vue'
import {computed,ref,onBeforeUnmount,nextTick} from 'vue'
import {getUserOptions} from '@/api/users'
import {validPaymentPeriod,paymentTimingLabel} from '@/utils/paymentTiming'
import ReadonlyField from './ReadonlyField.vue'
import PaymentPeriodFields from './PaymentPeriodFields.vue'
import PaymentAccountSelect from './PaymentAccountSelect.vue'
const props=defineProps({module:{type:String,default:'translation'},incomingMatched:Boolean,timing:Object,path:String,methodPath:String,method:String,proofs:{type:String,default:''},receiptProofs:{type:String,default:''}})
const emit=defineEmits(['update:proofs','update:receiptProofs','update:method','update:timing'])
const period=computed(()=>props.timing||{})
const via=computed(()=>period.value.transfer)
const panel=ref(),proofTarget=ref()
const reader=ref()
const complete=computed(()=>!!(!props.incomingMatched&&proofTarget.value&&validPaymentPeriod(via.value)&&via.value.method?.trim()&&via.value.recipient))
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
const modern=computed(()=>via.value?.channel!=null||!!via.value?.project)
const operator=localStorage.getItem('user_full_name')?.trim()||localStorage.getItem('user_name')?.trim()
const workWechat=operator?operator+'工作微信':''
const projectField=ref()
function selectProject(project){
  setTransfer({...via.value,project})
  nextTick(()=>projectField.value?.clearValidate())
}
let defaulted=false
async function enable(on){
  const applyDefault=on?!props.method:defaulted&&props.method==='LULU微信'
  defaulted=on&&applyDefault
  setTransfer(on?{method:workWechat,channel:'微信支付',operator_name:operator||'',
    payer_account:operator?operator+'公司微信':''}:null)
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
.customer-title{display:block;margin-bottom:12px;font-weight:700}
.transfer-panel{border:1px solid var(--el-border-color-light);border-radius:6px;margin:8px 0 16px;padding:10px 14px}
.transfer-panel summary{cursor:pointer;font-weight:600}
.transfer-help{margin-top:8px;font-size:13px;color:var(--el-text-color-secondary)}
.transfer-help summary{font-weight:400}
.transfer-help p{margin:4px 0;line-height:1.6}
.transfer-panel .el-switch{margin:8px 0}
.payment-proof-pair.transferred{grid-template-columns:1fr}
.payment-proof-pair{display:grid;grid-template-columns:1fr 1fr;gap:16px}.payment-proof-pair>:deep(.el-form-item){min-width:0}.payment-proof-pair>:deep(.el-form-item:first-child){order:2}.payment-proof-pair>:deep(.el-form-item:last-child){order:1}.customer-proof :deep(.el-form-item__label){width:100%!important;height:auto;white-space:normal}.proof-title{display:flex;width:100%;min-width:0;align-items:center;gap:8px;flex-wrap:wrap}@media(max-width:700px){.payment-proof-pair{grid-template-columns:1fr}}</style>
