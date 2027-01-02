<template>
<section class="payment-regions">
  <slot name="plan-entry">
    <SettlementPaymentPlan v-model="paymentPlan" :module="module" :client-id="clientId" :totals="paymentPlanTotals"
      :section-prefix="sectionPrefix || '母订单 · '" :reset-key="projectId || historyUrl" :prefix="prefix+'.paymentPlan'" />
  </slot>
  <FinanceSettingsDisclosure class="payment-registration-fields" :title="sectionPrefix+'付款情况'" :reset-key="projectId || historyUrl">
    <p v-if="planOnly" class="payment-help">当前账期尚无有效对账单。可先保存付款计划，生成对账单后再登记实际付款。</p>
    <template v-else>
        <RegisteredPaymentReviews :client-id="clientId" :module="module" v-if="confirmation?.incomingReviews?.length" :reviews="confirmation.incomingReviews"/>
        <el-alert v-if="incomingMatched&&confirmation?.receiptProofs" :type="refund||confirmation.receiptProofs.includes('需人工核对')?'error':'success'" :title="confirmation.receiptProofs" :closable="false"/>
        <PaymentConfirmationFields :client-id="clientId" :module="module" :history-url="historyUrl" :pricing-mode="form.pricingMode" :billing-tax-mode="effectiveBillingTaxMode(form)" :draft-totals="effectiveDraftTotals" :summary-label="summaryLabel" :model-value="confirmation" :project-id="projectId" :details-in-payments="depositSelected" :payments="payments" :prefix="prefix" @update:model-value="updateConfirmation" @reference-change="updateReference">
          <template #actions><slot name="actions" /></template>
          <template v-if="matchOrders.length" #match-full>
            <el-button :disabled="incomingMatched" @click="openMatch()">{{matchLabel}}</el-button>
            <span v-if="confirmation.matchedOrderIds?.length">已选 {{confirmation.matchedOrderIds.length}} 笔 · {{matchTotalsLabel(confirmation.matchedOrderIds)}}，全款仍按{{summaryLabel||'项目计费金额'}}核对</span>
          </template>
        </PaymentConfirmationFields>
        <TranslationSettlementNumbers v-if="projectId && !depositSelected" :project-id="projectId" :show-empty="isFull" />
        <el-form-item v-if="showDepositCurrency&&currencyOptions&&depositSelected" label="付款币种"><el-select v-model="confirmation.fullPaymentCurrency" :disabled="incomingMatched"><el-option v-for="currency in currencyOptions" :key="currency" :value="currency" /></el-select></el-form-item>
        <el-form-item v-if="currencyOptions&&hasFinal&&new Set(payments.map(item=>item.currency)).size>1" label="付款差额原因" :prop="`${prefix}.mismatchReason`"><el-input v-model="confirmation.mismatchReason" :disabled="incomingMatched" type="textarea" :rows="2" maxlength="2000" placeholder="多币种尾款与应收金额不一致时填写原因" /></el-form-item>
        <p v-if="isFull&&!incomingMatched" class="payment-help">已选择全款，无需填写分期明细；切换时确认清除的明细会记入历史。</p>
        <template v-if="depositSelected">
        <el-descriptions :column="3" border class="payment-summary"><el-descriptions-item label="预定付款金额合计">{{total('planned_amount')}}</el-descriptions-item><el-descriptions-item label="实收金额">{{total('actual_amount')}}</el-descriptions-item><el-descriptions-item label="付款状态"><strong v-if="refund" style="color:var(--el-color-danger)">{{fullDepositRefundOption.label}}</strong><template v-else>{{paymentStatus}}</template></el-descriptions-item></el-descriptions>
        <details :key="projectId" class="payment-details">
          <summary>
            <span class="payment-details-collapse">折叠全部付款明细</span>
            <span class="payment-details-expand">展开全部付款明细</span>
            <span>（{{payments.length}} 笔）</span>
          </summary>
        <TranslationSettlementNumbers v-if="projectId" :project-id="projectId" show-empty />
        <div v-for="(item,index) in payments" :key="item.id||index" class="project-payment-row" data-dialog-field-search-group :data-dialog-field-search-group-title="`${sectionPrefix}付款明细 ${index+1}`">
          <div class="payment-row-heading">
            <strong>{{sectionPrefix}}付款明细 {{index+1}} <el-tag v-if="item.incoming_matched" size="small" type="info">进账核对已关联</el-tag></strong>
            <div>
              <el-button link type="danger" :disabled="item.incoming_matched" @click="removePayment(index)">移除</el-button>
            </div>
          </div>
          <el-form-item v-bind="paymentNotice" v-if="currencyOptions" label="付款币种"><el-select v-model="item.currency" :disabled="item.incoming_matched" @change="syncFromDetails"><el-option v-for="currency in currencyOptions" :key="currency" :value="currency" /></el-select></el-form-item>
          <el-form-item v-else-if="showReceiptCurrency" label="付款币种"><ReadonlyField :model-value="item.currency || confirmation.fullPaymentCurrency || 'CNY'" source="auto" /></el-form-item>
          <el-row :gutter="12">
            <el-col :xs="12" :md="6"><el-form-item label="阶段"><ReadonlyField v-if="item.incoming_matched||(index===0&&depositSelected)" :model-value="item.incoming_matched?stageLabels[item.stage_type]+(item.mid_no||''):'定金'" source="auto" /><el-select v-else v-model="item.stage_type" @change="syncFromDetails"><el-option label="中期款" value="mid" /><el-option label="尾款" value="final" :disabled="hasFinal && item.stage_type!=='final'" /></el-select></el-form-item></el-col>
            <el-col :xs="12" :md="6"><el-form-item label="期次"><ReadonlyField :model-value="String(index+1)" source="auto" /></el-form-item></el-col>
            <el-col :xs="12" :md="6"><el-form-item label="预定金额"><FinanceNumberInput :module="module" :client-id="clientId" v-model="item.planned_amount" :disabled="item.incoming_matched" :min="0" :precision="2" :controls="false" /></el-form-item></el-col>
            <el-col :xs="12" :md="6">
              <el-form-item v-bind="item.incoming_matched?{}:paymentNotice" label="实际金额" :prop="`paymentDraft.${index}.actual_amount`"
                :rules="hasFinal&&!item.incoming_matched?[{required:true,type:'number',message:'登记尾款后请填写每次实际金额',trigger:'change'}]:[]">
                <FinanceNumberInput :module="module" :client-id="clientId" v-model="item.actual_amount" :disabled="item.incoming_matched" @change="syncFromDetails" :min="0" :precision="2" :controls="false" />
            <PaymentReviewLink :reader="proofReaders[index]?.reader" kind="amount"/>
                <div v-if="matchOrders.length" class="payment-detail-match">
                  <el-button link type="primary" :disabled="item.incoming_matched" @click="openMatch(item)">{{matchLabel}}</el-button>
                  <span v-if="item.matched_order_ids?.length">已选 {{item.matched_order_ids.length}} 笔 · {{matchTotalsLabel(item.matched_order_ids)}}</span>
                </div>
              </el-form-item>
            </el-col>
          </el-row>
          <PaymentProofFields :ref="el=>proofReaders[index]=el" :module="module" :incoming-matched="item.incoming_matched" v-model:proofs="item.proofs"
            :amount="item.actual_amount" :currency="item.currency||confirmation.fullPaymentCurrency" @fill="fillProof(item,$event)"
            :path="`paymentDraft.${index}.payment_timing`" :method-path="`paymentDraft.${index}.payment_method`"
            v-model:timing="item.payment_timing" :method="item.payment_method" @update:method="item.payment_method=$event;syncFromDetails()"/>
          <el-row :gutter="12">
            <el-col v-if="item.confirmed_at||item.confirmed_by_name" :xs="24" :md="12"><el-form-item label="历史确认人"><ReadonlyField :model-value="item.confirmed_by_name || ''" source="auto" placeholder="—" /></el-form-item></el-col>
            <el-col v-if="item.confirmed_at||item.confirmed_by_name" :xs="24" :md="12"><el-form-item label="历史确认时间"><ReadonlyField :model-value="item.confirmed_at ? formatBusinessDateTime(item.confirmed_at) : ''" source="auto" placeholder="—" /></el-form-item></el-col>
          </el-row>
        </div>
        <el-button :disabled="terminalIncoming||payments.length>=100" @click="addPayment">新增付款明细</el-button>
        </details>
        </template>

        <slot name="footer" />
        <PaymentOrderMatchDialog :client-id="clientId" :module="module" v-if="matching" :title="matchLabel" :orders="matchOrders"
          :order-ids="matching.ids" :currency="matching.currency" @close="matching=null" @apply="applyMatch" />
    </template>
  </FinanceSettingsDisclosure>
</section>
</template>

<script setup>
import {usePaymentNotice} from '@/composables/usePaymentNotice'
const paymentNotice=usePaymentNotice()
import FinanceNumberInput from '@/components/common/FinanceNumberInput.vue'
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
import PaymentReviewLink from './PaymentReviewLink.vue'
import PaymentProofFields from './PaymentProofFields.vue'
import RegisteredPaymentReviews from './RegisteredPaymentReviews.vue'
import {shallowReactive,computed,ref,watch} from 'vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {effectiveBillingTaxMode} from '@/utils/billingTaxMode'
import FinanceSettingsDisclosure from './FinanceSettingsDisclosure.vue'
import SettlementPaymentPlan from './SettlementPaymentPlan.vue'
import PaymentConfirmationFields from './PaymentConfirmationFields.vue'
import ReadonlyField from './ReadonlyField.vue'
import PaymentOrderMatchDialog from './PaymentOrderMatchDialog.vue'
import TranslationSettlementNumbers from './TranslationSettlementNumbers.vue'
import {collectMatchTotals,formatMatchTotals} from '@/utils/paymentOrderMatching'
import {fullDepositRefundOption,possibleDepositRefund,paymentConfirmationForm,fixFirstDepositStage,clearPaymentSelection} from '@/utils/paymentConfirmation'
const form=defineModel({type:Object,required:true})
const props=defineProps({statementTotals:Object,planOnly:Boolean,module:{type:String,default:'translation'},clientId:[String,Number],sectionPrefix:{type:String,default:''},projectId:String,draftTotals:{type:Array,default:null},summaryLabel:String,prefix:{type:String,default:'paymentConfirmation'},matchOrders:{type:Array,default:()=>[]},matchLabel:String,historyUrl:{type:String,default:''},currencyOptions:{type:Array,default:null},showDepositCurrency:{type:Boolean,default:true}})
const confirmation=computed({get:()=>form.value.paymentConfirmation,set:value=>{form.value.paymentConfirmation=value}})
// 旧单据没有计划字段，试填后清除应恢复原值，不产生一次无意义的付款修改。
let hadPlanField
watch(()=>[props.projectId,props.historyUrl,confirmation.value?.revision,confirmation.value?.paymentPlanVersion],
  ()=>{hadPlanField=confirmation.value?.paymentPlan!==undefined},{immediate:true,flush:'sync'})
const paymentPlan=computed({
  get:()=>confirmation.value?.paymentPlan,
  set:paymentPlan=>{
    if(!confirmation.value)confirmation.value=paymentConfirmationForm()
    confirmation.value.paymentPlan=paymentPlan??(hadPlanField?null:undefined)
  },
})
// 计划覆盖整个结算单元，不随实收明细选中的部分订单或税价展示选项变化。
const paymentPlanTotals=computed(()=>{
  const statement=props.statementTotals??form.value.paymentPlanStatementTotals
  if(statement!=null)return Object.entries(statement).map(([currency,amount])=>({currency,amount}))
  if(!props.draftTotals&&form.value.priceAggregate)
    return Object.entries(form.value.billingTotals||{}).map(([currency,amount])=>({currency,amount}))
  return (props.draftTotals||[]).filter(item=>/^(billing|monthly|statement):/.test(item.key))
})
const payments=computed({get:()=>form.value.paymentDraft||[],set:value=>{form.value.paymentDraft=value}})
const depositSelected=computed(()=>confirmation.value?.isPaid&&confirmation.value.paymentOption==='deposit')
const isFull=computed(()=>confirmation.value?.isPaid&&confirmation.value.paymentOption==='full')
const refund=computed(()=>possibleDepositRefund(confirmation.value)||payments.value.some(possibleDepositRefund))
const incomingMatched=computed(()=>confirmation.value?.incomingMatched||payments.value.some(item=>item.incoming_matched))
const showReceiptCurrency=computed(()=>incomingMatched.value||confirmation.value?.incomingReviews?.length>0)
const terminalIncoming=computed(()=>payments.value.some(item=>item.incoming_matched&&item.stage_type==='final'))
const stageLabels={deposit:'定金',mid:'进度款',final:'尾款'}
const matching=ref(null)
const matchTotals=ids=>collectMatchTotals(props.matchOrders,new Set(ids))
const matchTotalsLabel=ids=>formatMatchTotals(matchTotals(ids),props.module,props.clientId)
const effectiveDraftTotals=computed(()=>{
  const ids=confirmation.value?.matchedOrderIds
  if(!isFull.value||!ids?.length||!props.matchOrders.length)return props.draftTotals
  const billing=props.draftTotals?.filter(item=>/^(billing|monthly|statement):/.test(item.key))??
    Object.entries(form.value.billingTotals||{}).map(([currency,amount])=>({key:'billing:'+currency,label:'项目计费金额',currency,amount}))
  return [...billing,...Object.entries(matchTotals(ids)).map(([currency,amount])=>({
    key:`orders:${currency}`,label:'所选订单计费合计',currency,amount,
  }))]
})
function openMatch(row=null){
  if(row?row.incoming_matched:incomingMatched.value)return
  matching.value={row,ids:row?.matched_order_ids||(!row?confirmation.value.matchedOrderIds:[])||[],
    currency:row?undefined:confirmation.value.fullPaymentCurrency}
}
function applyMatch(ids){
  const row=matching.value.row
  if(row?row.incoming_matched:incomingMatched.value){matching.value=null;return}
  if(row)row.matched_order_ids=ids
  else confirmation.value={...confirmation.value,matchedOrderIds:ids,fullPaymentConfirmedAt:null,fullPaymentConfirmedByName:null}
  matching.value=null
}
const hasFinal=computed(()=>depositSelected.value&&payments.value.some(item=>item.stage_type==='final'))
const cents=value=>BigInt(Number(value||0).toFixed(2).replace('.',''))
const totalCents=key=>payments.value.reduce((sum,item)=>sum+cents(item[key]),0n)
const formatCents=value=>formatFinanceAmount(`${value/100n}.${String(value%100n).padStart(2,'0')}`,props.module,2,'-','total',props.clientId)
function total(key){
  if(!props.currencyOptions&&!showReceiptCurrency.value)return formatCents(totalCents(key))
  const sums=new Map()
  for(const row of payments.value){
    const currency=row.currency||confirmation.value.fullPaymentCurrency||'CNY'
    sums.set(currency,(sums.get(currency)||0n)+cents(row[key]))
  }
  return [...sums].map(([currency,value])=>`${currency} ${formatCents(value)}`).join(' / ')||formatCents(0n)
}
const paymentStatus=computed(()=>hasFinal.value?'尾款核对（实收金额）':payments.value.some(row=>Number(row.actual_amount)>0)?'已付定金／部分付款':'已选择定金（待补充明细）')
function addPayment(){if(!depositSelected.value||terminalIncoming.value||payments.value.length>=100)return;const stage=payments.value.length?'mid':'deposit';payments.value=[...payments.value,{...(props.currencyOptions?{currency:confirmation.value.fullPaymentCurrency||'CNY'}:{}),stage_type:stage,stage_no:payments.value.length+1,planned_amount:undefined,actual_amount:undefined,payment_time:null,payment_method:confirmation.value.paymentAccount||'',proofs:payments.value.length?'':confirmation.value.proofs||''}]}
function ensureFirstDeposit(){if(!depositSelected.value)return;if(!payments.value.length&&!incomingMatched.value)addPayment();fixFirstDepositStage(confirmation.value,payments.value)}
function updateReference(key){
  // 核对口径异步载入只更新参考值，不能触发付款明细重算或标记人工修改。
  if(!incomingMatched.value)confirmation.value.fullPaymentTotalKey=key
}
function updateConfirmation(value){
  if(incomingMatched.value)return
  if(value.replaceDetails&&(!confirmation.value.replaceDetails||value.paymentOption!==confirmation.value.paymentOption))payments.value=[]
  confirmation.value=paymentConfirmationForm(value)
  if(!confirmation.value.isPaid){payments.value=[];confirmation.value=clearPaymentSelection(confirmation.value);return}
  ensureFirstDeposit()
  if(hasFinal.value)syncFromDetails()
}
function fillProof(item,{amount,method,timing}){
  if(item.incoming_matched||!payments.value.includes(item))return
  if(amount!=null)item.actual_amount=amount
  if(method)item.payment_method=method
  if(timing)item.payment_timing=timing
  syncFromDetails()
}
function syncFromDetails(){
  if(isFull.value)return
  const actual=payments.value.filter(item=>Number(item.actual_amount||0)>0)
  const methods=[...new Set(actual.map(item=>item.payment_method).filter(Boolean))]
  confirmation.value={...confirmation.value,paymentAccount:methods.length===1?methods[0]:methods.length>1?'':confirmation.value.paymentAccount,fullPaymentSource:hasFinal.value&&new Set(payments.value.map(item=>item.currency||'CNY')).size===1?'details':null,fullPaymentCurrency:props.currencyOptions&&hasFinal.value?payments.value[0]?.currency||confirmation.value.fullPaymentCurrency:confirmation.value.fullPaymentCurrency,fullPaymentAmount:hasFinal.value&&new Set(payments.value.map(item=>item.currency||'CNY')).size===1&&payments.value.every(item=>item.actual_amount!=null)?Number(totalCents('actual_amount'))/100:null,fullMatchStatus:'pending'}
}
function removePayment(index){
  if(payments.value[index]?.incoming_matched)return
  payments.value=payments.value.filter((_item,i)=>i!==index).map((item,i)=>({...item,stage_no:i+1}));ensureFirstDeposit();syncFromDetails()}
watch(()=>form.value.paymentConfirmation,ensureFirstDeposit,{immediate:true})
const proofReaders=shallowReactive({})
</script>
<style scoped>
.payment-details > summary{width:fit-content;max-width:100%;padding:6px 0;color:var(--el-color-primary);cursor:pointer;font-weight:600}
.payment-details[open] .payment-details-expand,.payment-details:not([open]) .payment-details-collapse{display:none}
.project-payment-row{padding:14px;border:1px solid var(--el-border-color);border-radius:6px;margin:12px 0}.payment-row-heading{display:flex;justify-content:space-between;margin-bottom:10px}.project-payment-row .el-input-number{width:100%}.payment-detail-match{display:flex;align-items:center;gap:4px 8px;flex-wrap:wrap;margin-top:4px;line-height:1.5;width:100%}.payment-detail-match .el-button{margin:0}.payment-summary{margin:16px 0}.payment-help{font-size:12px;color:var(--el-text-color-secondary)}
</style>
