<template>
 <div class="finance-unified-amount" :class="{'finance-unified-amount--tabs':tabs}">
  <el-tabs v-if="tabs" v-model="basis" class="finance-total-basis-tabs" aria-label="总价展示口径"><el-tab-pane name="excl" :label="'不含税总价'+currencyLabel"/><el-tab-pane name="incl" :label="'含税总价'+currencyLabel"/></el-tabs>
  <DeferredFinanceSelect v-else v-model="basis" :defer-editor="deferEditor" :display-label="basis==='incl'?'含税总价':'不含税总价'" size="small" aria-label="总价展示口径" style="width:100%"><el-option label="不含税总价" value="excl"/><el-option label="含税总价" value="incl"/></DeferredFinanceSelect>
  <el-alert v-if="billingBasisValue&&basis!==billingBasisValue" class="finance-view-basis-hint" type="warning" :closable="false" show-icon :title="`当前仅切换查看为「${basis==='incl'?'含税':'不含税'}」，实际收费口径仍为「${billingBasisValue==='incl'?'含税':'不含税'}」。`" />
  <slot :basis="basis" :field="basis==='incl'?'totals_incl_tax':'totals_excl_tax'" :camel-field="basis==='incl'?'totalInclTax':'totalPrice'">
   <ReadonlyField :model-value="money(basis==='incl'?incl:excl)" source="auto" />
  </slot>
  <small v-for="line in lines" :key="line" class="finance-discount-line">{{line}}</small>
  <slot name="project"  :basis="basis"><strong class="finance-project-amount">{{projectLabel}}：{{money(projectFollowsBasis?(basis==='incl'?incl:excl):project)}}</strong></slot>
 </div>
</template>
<script setup>
import {computed,watch} from 'vue'
import ReadonlyField from './ReadonlyField.vue'
import DeferredFinanceSelect from './DeferredFinanceSelect.vue'
import {normalizeBillingBasis,resolveAutoFinanceBasis,singleFilledFinanceBasis} from '@/utils/financeAmountBasis'
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
import {discountLines} from '@/utils/interpretationCustomerFinance'
const lines=computed(()=>discountLines(props.discountOrder?.payload,moduleKey.value, basis.value,props.discountOrder,client.value))
const props=defineProps({deferEditor:Boolean,clientId:[String,Number],module:String,kind:{type:String,default:'total'},projectLabel:{type:String,default:'项目计费金额'},discountOrder:Object,excl:[Object,String,Number],incl:[Object,String,Number],project:[Object,String,Number],tabs:Boolean,projectFollowsBasis:Boolean,billingBasis:String,resetKey:[String,Number,Boolean,Object]})
const client=computed(()=>props.clientId||props.discountOrder?.client_id||props.discountOrder?.clientId)
const moduleKey=computed(()=>props.module||props.discountOrder?.module||'translation')
const currencyLabel=computed(()=>{const codes=[...new Set([props.excl,props.incl].flatMap(value=>value&&typeof value==='object'?Object.keys(value):[]))];return codes.length===1?' '+codes[0]:''})
const basis=defineModel('basis',{type:String,default:'excl'})
const billingBasisValue=computed(()=>normalizeBillingBasis(props.billingBasis))
const singleBasis=computed(()=>singleFilledFinanceBasis(props.excl,props.incl))
watch(
  ()=>[billingBasisValue.value,singleBasis.value,props.resetKey],
  ([nextBilling,nextSingle,nextReset],prev)=>{
    const initial=!prev
    const [prevBilling,prevSingle,prevReset]=prev||[null,null,undefined]
    const nextBasis=resolveAutoFinanceBasis({
      billingBasis:nextBilling,
      excl:props.excl,
      incl:props.incl,
      prevSingleBasis:prevSingle,
      resetChanged:initial||nextReset!==prevReset,
      billingBasisChanged:!initial&&nextBilling!==prevBilling,
    })
    if(nextBasis)basis.value=nextBasis
  },
  {immediate:true},
)
function money(value){
  const display=amount=>formatFinanceAmount(amount,moduleKey.value,null,'待计算',props.kind,client.value)
  if(value==null||value==='')return '待计算'
  if(typeof value!=='object')return Number.isFinite(Number(value))?display(value):String(value)
  return Object.entries(value).filter(([,amount])=>amount!=null&&amount!=='')
    .map(([currency,amount])=>currency+' '+display(amount)).join('；')||'待计算'
}
</script>
<style scoped>.finance-unified-amount{display:grid;gap:8px;min-width:0}.finance-project-amount{font-size:12px;line-height:1.6;overflow-wrap:anywhere}.finance-total-basis-tabs :deep(.el-tabs__header){margin-bottom:8px}.finance-total-basis-tabs :deep(.el-tabs__content){display:none}.finance-unified-amount--tabs :deep(.currency-totals),.finance-unified-amount--tabs :deep(.finance-settlement-grid){grid-template-columns:minmax(0,1fr)}.finance-unified-amount--tabs :deep(.finance-total-heading){display:none}</style>
