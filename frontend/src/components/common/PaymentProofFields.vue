<template>
  <el-row v-if="incomingMatched" :gutter="12">
    <el-col :xs="24" :md="16"><el-form-item label="付款时间"><ReadonlyField :model-value="paymentTimingLabel(timing)" source="auto" /></el-form-item></el-col>
    <el-col :xs="24" :md="8"><el-form-item label="付款方式"><ReadonlyField :model-value="method" source="auto" /></el-form-item></el-col>
  </el-row>
  <template v-else>
  <details ref="panel" class="transfer-panel" data-dialog-field-search-group data-dialog-field-search-group-title="中转付款">
    <summary>中转付款{{via?'（已启用）':''}}</summary>
    <el-switch :model-value="!!via" active-text="启用中转付款" @update:model-value="enable"/>
    <template v-if="via">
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
    <div ref="proofTarget"/>
  </details>
  <el-row :gutter="12">
    <el-col :xs="24" :md="16"><PaymentPeriodFields :path="path" :value="period" @change="emit('update:timing',$event)"/></el-col>
    <el-col :xs="24" :md="8"><el-form-item label="付款方式" :prop="methodPath" :rules="accountRules">
      <PaymentAccountSelect :model-value="method" @update:model-value="emit('update:method',$event)"/>
    </el-form-item></el-col>
  </el-row>
  </template>
  <div class="payment-proof-pair" :class="{transferred:complete}"><el-form-item label="信实收款截图及备注"><ScreenshotInput :disabled="incomingMatched" :model-value="receiptProofs" type="textarea" :rows="2" :maxlength="20000" placeholder="粘贴、拖入或上传信实收款截图，填写收款备注" @update:model-value="$emit('update:receiptProofs',$event)"/></el-form-item>
    <Teleport :to="proofTarget||'body'" :disabled="!complete">
      <el-form-item label="客户支付截图及备注"><template #label><span class="proof-title">客户支付截图及备注<slot name="status"/></span></template><ScreenshotInput :disabled="incomingMatched" :model-value="proofs" type="textarea" :rows="2" :maxlength="20000" placeholder="粘贴、拖入或上传客户支付截图，填写付款备注" upload-help="凭证修改或移除后可在付款修改记录中查看。" @update:model-value="$emit('update:proofs',$event)"/></el-form-item>
    </Teleport>
  </div>
</template>
<script setup>
import ScreenshotInput from './ScreenshotInput.vue'
import {computed,ref,onBeforeUnmount} from 'vue'
import {getUserOptions} from '@/api/users'
import {validPaymentPeriod,paymentTimingLabel} from '@/utils/paymentTiming'
import ReadonlyField from './ReadonlyField.vue'
import PaymentPeriodFields from './PaymentPeriodFields.vue'
import PaymentAccountSelect from './PaymentAccountSelect.vue'
const props=defineProps({incomingMatched:Boolean,timing:Object,path:String,methodPath:String,method:String,proofs:{type:String,default:''},receiptProofs:{type:String,default:''}})
const emit=defineEmits(['update:proofs','update:receiptProofs','update:method','update:timing'])
const period=computed(()=>props.timing||{})
const via=computed(()=>period.value.transfer)
const panel=ref(),proofTarget=ref()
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
function enable(on){setTransfer(on?{method:'微信支付'}:null)}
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
const methodRules=required(()=>via.value?.method?.trim(),'请选择或输入支付方式')
const recipientRules=required(()=>via.value?.recipient,'请选择接受人姓名')
const accountRules=required(()=>props.method?.trim(),'请选择付款方式')
</script>
<style scoped>
.transfer-panel{border:1px solid var(--el-border-color-light);border-radius:6px;margin:8px 0 16px;padding:10px 14px}
.transfer-panel summary{cursor:pointer;font-weight:600}
.transfer-panel .el-switch{margin:8px 0}
.payment-proof-pair.transferred{grid-template-columns:1fr}
.payment-proof-pair{display:grid;grid-template-columns:1fr 1fr;gap:16px}.payment-proof-pair>:deep(.el-form-item){min-width:0}.payment-proof-pair>:deep(.el-form-item:first-child){order:2}.payment-proof-pair>:deep(.el-form-item:last-child){order:1}.proof-title{display:flex;align-items:center;gap:8px;flex-wrap:wrap}@media(max-width:700px){.payment-proof-pair{grid-template-columns:1fr}}</style>
