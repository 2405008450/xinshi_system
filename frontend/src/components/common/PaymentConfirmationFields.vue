<template>
  <div class="payment-confirmation">
    <div class="payment-confirmation-heading"><slot name="actions" /><el-button v-if="projectId||historyUrl" link @click="openHistory">付款修改记录</el-button></div>
    <el-alert v-if="refund" :title="fullDepositRefundOption.label" type="error" :closable="false" show-icon>
      <span v-if="value.depositAmount!=null">已收定金 {{value.fullPaymentCurrency}} {{paymentAmount(value.depositAmount)}}。 </span>
      <span v-if="value.fullPaymentAmount!=null">本次全额进账 {{value.fullPaymentCurrency}} {{paymentAmount(value.fullPaymentAmount)}}。 </span>
      请核实是否需要退还定金。
    </el-alert>
    <el-alert v-if="incomingMatched" title="已关联进账核对。关联的付款记录仅可在「查账追账 → 进账核对」中修改。" type="info" :closable="false" show-icon />
    <p v-if="summaryLabel" class="payment-confirmation-help">请按上方{{summaryLabel}}的计费合计付款，登记全款或尾款时按同一金额核对。</p>
    <el-form-item label="付款状态" :prop="`${prefix}.paymentOption`" :rules="value.isPaid?[{required:true,message:'请选择付款状态',trigger:'change'}]:[]">
      <div class="payment-status-controls">
        <el-radio-group :disabled="incomingMatched||switching" :model-value="value.isPaid?value.paymentOption:null" @update:model-value="selectStatus"><el-radio v-for="item in paymentOptions" :key="item.value" :value="item.value">{{item.label}}</el-radio></el-radio-group>
        <el-button size="small" :disabled="incomingMatched||!value.isPaid||switching" aria-label="取消已付定金或已付全款" title="清除付款状态和明细，保存后生效；保留历史记录" @click="clearStatus">清除选择</el-button>
      </div>
      <small v-if="value.paymentOption==='once'">历史：已登记分次付款</small>
    </el-form-item>
    <FullPaymentMatchFields :client-id="clientId" :module="module" :incoming-matched="incomingMatched" :hide-result="value.paymentOption==='full'||!detailsInPayments" @match-state="matchState=$event" v-if="value.isPaid&&(value.paymentOption==='full'||value.fullPaymentSource==='details')" :draft-totals="draftTotals" :summary-label="summaryLabel" :pricing-mode="pricingMode" :billing-tax-mode="billingTaxMode" :from-details="value.paymentOption!=='full'" @reference-change="emit('reference-change',$event)" :model-value="value" :project-id="projectId" :prefix="prefix" @update:model-value="emit('update:modelValue',$event)">
      <template v-if="value.paymentOption==='full'&&$slots['match-full']" #match>
        <slot name="match-full" />
      </template>
      <template #amount-review><PaymentReviewLink :reader="proofReaders.full?.reader" kind="amount"/></template>
    </FullPaymentMatchFields>
    <div v-if="value.isPaid&&value.paymentOption==='full'" class="payment-checks">
      <div>金额核对
        <el-tag :type="matchState.status==='matched'?'success':matchState.status==='mismatch'?'danger':'info'">
          {{matchState.status==='matched'?'与应收金额一致':matchState.status==='mismatch'?'与应收金额不一致':'待核对'}}
        </el-tag>
        <small>{{matchState.reference?'应收 '+matchState.reference.currency+' '+paymentAmount(matchState.reference.amount):'项目暂无可匹配总价'}}</small>
      </div>
      <div>进账核对
        <el-tag :type="receiptStatus.includes('存疑')?'danger':receiptStatus.includes('待')?'warning':'success'">{{receiptStatus}}</el-tag>
      </div>
    </div>
    <template v-if="value.isPaid && value.paymentOption==='full'">
      <el-button v-if="!value.fullReceipts.length && !incomingMatched && !value.incomingReviews.length" @click="splitFull">分多笔登记全款</el-button>
      <template v-if="value.fullReceipts.length">
        <p>全款共 {{value.fullReceipts.length}} 笔，按各笔金额合计。每笔单独核对流水。</p>
        <section v-for="(part,i) in value.fullReceipts" :key="part.id" class="full-part">
          <strong>全款第 {{i+1}} 笔</strong>
          <el-tag v-if="value.incomingReviews.some(r=>r.paymentId?.endsWith(':'+part.id))" type="info">已有流水关联</el-tag>
          <el-button v-if="!partsLocked" link type="danger" @click="removePart(i)">移除</el-button>
          <el-form-item v-bind="partsLocked?{}:paymentNotice" :label="'实收金额 '+value.fullPaymentCurrency" :prop="prefix+'.fullReceipts.'+i+'.actual_amount'" :rules="[{validator:(_r,_v,done)=>done(part.actual_amount>0?undefined:new Error('请填写大于零的实收金额')),trigger:'blur'}]">
            <FinanceNumberInput :module="module" :client-id="clientId" :disabled="partsLocked" :min="0" :precision="2" :controls="false" :model-value="part.actual_amount??undefined" @update:model-value="changePart(i,{actual_amount:$event})"/>
            <PaymentReviewLink :reader="proofReaders[part.id]?.reader" kind="amount"/>
          </el-form-item>
          <PaymentProofFields :ref="el=>proofReaders[part.id]=el" :module="module" :incoming-matched="partsLocked" :path="prefix+'.fullReceipts.'+i+'.payment_timing'" :method-path="prefix+'.fullReceipts.'+i+'.payment_method'"
            :amount="part.actual_amount" :currency="value.fullPaymentCurrency" :timing="part.payment_timing" :method="part.payment_method" :proofs="part.proofs"
            @update:proofs="changePart(i,{proofs:$event})" @update:timing="changePart(i,{payment_timing:$event})" @update:method="changePart(i,{payment_method:$event})"
            @fill="fillPart(i,$event)"/>
        </section>
        <el-button v-if="!partsLocked" :disabled="value.fullReceipts.length>=100" @click="setParts([...value.fullReceipts,newPart()])">新增一笔实收</el-button>
      </template>
    </template>
    <PaymentProofFields :ref="el=>proofReaders.full=el" :module="module" :incoming-matched="incomingMatched" :path="prefix+'.paymentTiming'" :method-path="prefix+'.paymentAccount'"
      :amount="value.fullPaymentAmount" :currency="value.fullPaymentCurrency" @fill="fillProof"
      :timing="value.paymentTiming" :method="value.paymentAccount" @update:timing="update('paymentTiming',$event)" @update:method="update('paymentAccount',$event)"
      v-if="value.isPaid&&!detailsInPayments&&!value.fullReceipts.length" :proofs="value.proofs" @update:proofs="update('proofs',$event)"></PaymentProofFields>
    <el-row v-if="value.isPaid && value.paymentOption==='full' && (value.fullPaymentConfirmedAt||value.fullPaymentConfirmedByName)" :gutter="12">
      <el-col :xs="24" :md="12"><el-form-item label="历史确认人"><ReadonlyField :model-value="value.fullPaymentConfirmedByName || ''" source="auto" placeholder="—" /></el-form-item></el-col>
      <el-col :xs="24" :md="12"><el-form-item label="历史确认时间"><ReadonlyField :model-value="value.fullPaymentConfirmedAt ? formatDateTime(value.fullPaymentConfirmedAt) : ''" source="auto" placeholder="—" /></el-form-item></el-col>
    </el-row>
    <DraggableFormDialog v-model="historyVisible" title="付款修改记录" width="min(860px, calc(100vw - 32px))" top="5vh" append-to-body class="payment-confirmation-history">
      <div v-loading="historyLoading"><el-alert v-if="historyError" :title="historyError" type="error" :closable="false" /><el-empty v-else-if="!historyItems.length" description="暂无修改记录" /><div v-for="item in historyItems" :key="item.id" class="confirmation-history-item"><p>{{item.after.action||'修改付款情况'}} · {{formatDateTime(item.created_at)}} · {{item.actor_name}}</p><el-descriptions :column="1" border><el-descriptions-item label="修改前">{{paymentConfirmationLabel(item.before,paymentAmount)}}<p>信实收款截图及备注</p><ScreenshotText :text="item.before.receipt_proofs"/><template v-if="item.before.payment_timing?.transfer?.proofs"><p>客户经理支付截图及备注</p><ScreenshotText :text="item.before.payment_timing?.transfer?.proofs"/></template><p>客户支付截图及备注</p><ScreenshotText :text="item.before.proofs" /><PaymentDetailsHistoryTable :client-id="clientId" :module="module" :payments="item.before.full_receipts?.length?item.before.full_receipts.map((r,i)=>({...r,stage_type:'full',stage_no:i+1})):item.before.payment_details||[]" /></el-descriptions-item><el-descriptions-item label="修改后">{{paymentConfirmationLabel(item.after,paymentAmount)}}<p>信实收款截图及备注</p><ScreenshotText :text="item.after.receipt_proofs"/><template v-if="item.after.payment_timing?.transfer?.proofs"><p>客户经理支付截图及备注</p><ScreenshotText :text="item.after.payment_timing?.transfer?.proofs"/></template><p>客户支付截图及备注</p><ScreenshotText :text="item.after.proofs" /><PaymentDetailsHistoryTable :client-id="clientId" :module="module" :payments="item.after.full_receipts?.length?item.after.full_receipts.map((r,i)=>({...r,stage_type:'full',stage_no:i+1})):item.after.payment_details||[]" /></el-descriptions-item></el-descriptions></div><el-pagination v-model:current-page="historyPage" v-model:page-size="listPageSize" :page-sizes="[10, 20, 50]" :total="historyTotal" layout="sizes, prev, pager, next" @current-change="loadHistory"  @size-change="historyPage=1;loadHistory()"/></div>
      <template #footer><el-button @click="historyVisible=false">关闭</el-button></template>
    </DraggableFormDialog>
  </div>
</template>
<script setup>
import {usePaymentNotice} from '@/composables/usePaymentNotice'
const paymentNotice=usePaymentNotice()
import {createUuid} from '@/utils/uuid'
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
const paymentAmount=value=>formatFinanceAmount(value,props.module,2,'未填写','total',props.clientId)
const listPageSize = ref(10)
import {shallowReactive,computed,ref} from 'vue'
import FinanceNumberInput from './FinanceNumberInput.vue'
import PaymentReviewLink from './PaymentReviewLink.vue'
import PaymentProofFields from './PaymentProofFields.vue'
import api from '@/api'
import {ElMessageBox,ElMessage} from 'element-plus'
import {formatBusinessDateTime as formatDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {fullDepositRefundOption,possibleDepositRefund,paymentOptions,paymentConfirmationForm,paymentConfirmationLabel,clearPaymentSelection,switchPaymentSelection} from '@/utils/paymentConfirmation'
import ScreenshotInput from './ScreenshotInput.vue'
import ReadonlyField from './ReadonlyField.vue'
import FullPaymentMatchFields from './FullPaymentMatchFields.vue'
import ScreenshotText from './ScreenshotText.vue'
import PaymentDetailsHistoryTable from './PaymentDetailsHistoryTable.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
const props=defineProps({module:{type:String,default:'translation'},clientId:[String,Number],modelValue:Object,projectId:{type:String,default:''},prefix:{type:String,default:'confirmation'},detailsInPayments:Boolean,pricingMode:String,billingTaxMode:String,payments:{type:Array,default:null},draftTotals:{type:Array,default:null},summaryLabel:String,historyUrl:{type:String,default:''}})
const emit=defineEmits(['update:modelValue','reference-change'])
const value=computed(()=>paymentConfirmationForm(props.modelValue))
const refund=computed(()=>possibleDepositRefund(value.value)||props.payments?.some(possibleDepositRefund))
const incomingMatched=computed(()=>value.value.incomingMatched||!!props.payments?.some(item=>item.incoming_matched)||
  !!(value.value.fullReceipts.length&&value.value.incomingReviews.length))
function update(key,data){if(!incomingMatched.value)emit('update:modelValue',{...value.value,[key]:data})}
const partsLocked=computed(()=>incomingMatched.value||!!value.value.incomingReviews.length)
const newPart=()=>({id:createUuid(),actual_amount:null,payment_timing:null,payment_method:value.value.paymentAccount,proofs:''})
function splitFull(){
  setParts([{...newPart(),actual_amount:value.value.fullPaymentAmount,payment_timing:value.value.paymentTiming,proofs:value.value.proofs},newPart()])
}
function setParts(parts){
  if(partsLocked.value)return
  const single=parts.length===1
  const amount=parts.every(p=>p.actual_amount>0)?parts.reduce((s,p)=>s+Math.round(p.actual_amount*100),0)/100:null
  emit('update:modelValue',{...value.value,fullReceipts:single?[]:parts,fullPaymentAmount:amount,
    paymentAccount:parts.every(p=>p.payment_method===parts[0].payment_method)?parts[0].payment_method:'',
    paymentTiming:single?parts[0].payment_timing:null,proofs:single?parts[0].proofs:'',fullPaymentConfirmedAt:null,fullPaymentConfirmedByName:null})
}
function changePart(i,patch){
  setParts(value.value.fullReceipts.map((part,index)=>index===i?{...part,...patch}:part))
}
function fillPart(i,{amount,method,timing}){
  changePart(i,{...(amount!=null?{actual_amount:amount}:{}),...(method?{payment_method:method}:{}),...(timing?{payment_timing:timing}:{})})
}
async function removePart(i){
  try{await ElMessageBox.confirm('移除本笔实收及凭证？仅剩一笔时将恢复单笔登记。','移除实收',{type:'warning'})}catch{return}
  setParts(value.value.fullReceipts.filter((_,index)=>index!==i))
}
function fillProof({amount,method,timing}){
  if(incomingMatched.value||value.value.paymentOption!=='full')return
  const next={...value.value}
  if(amount!=null)next.fullPaymentAmount=amount
  if(method)next.paymentAccount=method
  if(timing)next.paymentTiming=timing
  emit('update:modelValue',next)
}
const matchState=ref({status:'pending',reference:null})
const receiptStatus=computed(()=>{
  const item=value.value
  if(item.fullReceipts.length){
    const count=item.fullReceipts.filter(p=>item.incomingReviews.some(r=>r.paymentId?.endsWith(':'+p.id))).length
    if(item.incomingReviews.some(r=>r.reason))return '已关联 '+count+'/'+item.fullReceipts.length+' 笔，存疑待核实'
    return count===item.fullReceipts.length?'各笔均已关联':'已关联 '+count+'/'+item.fullReceipts.length+' 笔，待核对'
  }
  const review=item.incomingReviews.find(r=>r.stage==='full')
  const parts=item.incomingReviews.filter(r=>r.stage==='full' && r.proof_count)
  if(parts.length){
    const count=new Set(parts.map(r=>r.paymentId)).size
    const total=parts[0].proof_count
    const status=parts.some(r=>r.reason)?'存疑待核实':count===total?'全部已核对':'待核对'
    return '客户水单已关联 '+count+'/'+total+' 笔，'+status
  }
  if(review)return review.reason?'已系统自动匹配但存疑':
    review.reviewer||review.resolution?.includes('人工核对')?'人工已核对':'系统已成功核对'
  if(item.incomingMatched)return item.incomingStatus||'已关联进账'
  return item.fullPaymentAmount>0?'已人工登记付款（待流水进账核对）':'待登记付款'
})
const switching=ref(false)
async function selectStatus(option){
  if(switching.value||incomingMatched.value)return
  switching.value=true
  try{
    const payments=props.payments??(props.projectId&&!value.value.clearDetails?(await api.get(`/translation-payments/${props.projectId}`)).payments:[])??[]
    const next=await switchPaymentSelection(value.value,option,{payments,confirm:message=>ElMessageBox.confirm(message,'切换付款状态',{type:'warning',confirmButtonText:'继续并清除',cancelButtonText:'取消',closeOnClickModal:false})})
    if(next&&!incomingMatched.value)emit('update:modelValue',next)
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'读取付款数据失败，未切换付款状态'))}
  finally{switching.value=false}
}
function clearStatus(){if(!incomingMatched.value)emit('update:modelValue',clearPaymentSelection(value.value))}
const historyVisible=ref(false),historyLoading=ref(false),historyError=ref(''),historyItems=ref([]),historyPage=ref(1),historyTotal=ref(0)
async function loadHistory(){historyLoading.value=true;historyError.value='';try{const data=await api.get(props.historyUrl||`/translation-payments/${props.projectId}/confirmation-history`,{params:{page:historyPage.value,page_size:listPageSize.value}});historyItems.value=data.items;historyTotal.value=data.total}catch(e){historyError.value=getLocalizedErrorMessage(e,'付款修改记录加载失败')}finally{historyLoading.value=false}}
function openHistory(){historyPage.value=1;historyItems.value=[];historyVisible.value=true;void loadHistory()}
const proofReaders=shallowReactive({})
</script>
<style scoped>.full-part{border:1px solid var(--el-border-color);padding:12px;margin:12px 0;border-radius:6px}
.payment-checks,.payment-checks>div{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.payment-checks{gap:12px 28px;margin:0 0 16px}.payment-status-controls{display:flex;align-items:center;gap:20px;flex-wrap:wrap;min-width:0}.payment-status-controls>.el-button{flex:none;margin-left:0}.payment-confirmation-heading{display:flex;justify-content:flex-end;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}.payment-confirmation-help{font-size:12px;color:var(--el-text-color-secondary);line-height:1.6;margin:0}.confirmation-history-item{margin-bottom:14px}:global(.payment-confirmation-history){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.payment-confirmation-history>.el-dialog__body){min-height:0;overflow:auto;flex:1}:global(.payment-confirmation-history>.el-dialog__header),:global(.payment-confirmation-history>.el-dialog__footer){flex:none}</style>
