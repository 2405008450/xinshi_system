<template>
 <section v-loading="loading" class="oral-merged-settlement">
  <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert>
  <section class="merged-region">
   <h3>{{prefix}}费用汇总</h3>
   <el-alert v-if="summary.warnings?.length" title="汇总金额待核对" type="warning" :closable="false"><ul><li v-for="item in summary.warnings" :key="item.id"><el-button link @click="editOrder(item.id)">{{item.order_no}} · {{item.reason}}</el-button></li></ul></el-alert>
   <div class="merged-totals"><el-form-item :label="summary.tax_basis==='incl_tax'?'费用总价（含税）':summary.tax_basis==='excl_tax'?'费用总价（不含税）':'费用总价（按各订单计费口径）'"><ReadonlyField type="textarea" autosize :model-value="money(summary.billing_totals)" source="auto" /></el-form-item><el-form-item label="订单汇总不含税总价"><ReadonlyField type="textarea" autosize :model-value="money(summary.totals_excl_tax)" source="auto" /></el-form-item><el-form-item label="订单汇总含税总价"><ReadonlyField type="textarea" autosize :model-value="money(summary.totals_incl_tax)" source="auto" /></el-form-item></div>
   <el-alert v-if="summary.pending&&!summary.warnings?.length" type="warning" title="部分订单金额待补，请展开订单明细核对。" :closable="false" />
   <el-alert v-if="summary.orders.length" :type="summary.differences?.length?'warning':'success'" :closable="false" :title="summary.differences?.length?'参与合并结算的订单，单据需求或计费口径存在差异。':'参与合并结算的各订单，单据需求及计费口径一致。'"><p v-for="item in summary.differences||[]" :key="item.key">{{item.label}}不一致，请展开合并结算订单明细查看并修改。</p></el-alert>
   <div class="merged-actions"><el-button @click="statementVisible=true">打开对账单窗口</el-button><el-button @click="emit('invoice')">打开发票</el-button></div>
   <details><summary>合并结算订单明细（{{summary.orders.length}}）</summary><el-table :data="summary.orders" row-key="id" border max-height="360" aria-label="口译合并结算订单明细"><el-table-column prop="order_no" label="订单号" min-width="150"/><el-table-column prop="project_name" label="项目名称" min-width="200" show-overflow-tooltip/><el-table-column label="报价单需求" width="110"><template #default="{row}">{{required(row.payload?.settlement?.quotation_required)}}</template></el-table-column><el-table-column label="对账单需求" width="110"><template #default="{row}">{{required(row.payload?.settlement?.statement_required)}}</template></el-table-column><el-table-column label="计费口径" width="110"><template #default="{row}">{{taxLabel(row.payload?.settlement?.tax_basis)}}</template></el-table-column><el-table-column v-for="field in amountFields" :key="field.key" :label="field.label" min-width="150"><template #default="{row}">{{money(row[field.key])}}</template></el-table-column><el-table-column label="开票需求" width="110"><template #default="{row}">{{required(row.payload?.settlement?.invoice_required)}}</template></el-table-column><el-table-column label="客户实际付款" min-width="150"><template #default="{row}">{{money(row.received_totals)}}</template></el-table-column><el-table-column label="付款差额" min-width="150"><template #default="{row}">{{money(row.payment_difference)}}</template></el-table-column><el-table-column label="付款状态" width="110"><template #default="{row}">{{paymentStatus(row)}}</template></el-table-column><el-table-column label="操作" fixed="right" width="120"><template #default="{row}"><el-button link @click="editOrder(row.id)">价格与付款</el-button></template></el-table-column></el-table></details>
  </section>
  <section class="merged-region">
   <el-form-item v-if="summary.documents.length>1" label="付款对应对账单"><el-select :model-value="selectedBoard" aria-label="付款对应对账单" @change="selectBoard"><el-option v-for="board in summary.documents" :key="board.id" :value="board.id" :label="board.number+' · '+board.name"/></el-select></el-form-item>
   <InterpretationBoardPayment v-if="selectedBoard" :project-id="projectId" :board-id="selectedBoard" :mode="mode" :version="summary.revision" :can-write="canWrite" :section-prefix="prefix" @saved="load();emit('saved')" @state-change="paymentState=$event;emit('payment-state',$event)" />
   <template v-else><AppForm :model="emptyPayment" disabled data-auto-draft="off"><PaymentRegistrationFields v-model="emptyPayment" :section-prefix="prefix" :draft-totals="paymentTotals" :currency-options="interpretationCurrencies" summary-label="合并结算"/></AppForm><el-alert title="当前账期尚无有效对账单。生成对账单后可保存付款，避免重复登记。" type="info" :closable="false"/><el-button @click="statementVisible=true">打开对账单窗口</el-button></template>
  </section>
  <InterpretationStatementDialog v-if="statementVisible" v-model="statementVisible" :project-id="projectId" :projects="[project]" :initial-mode="mode" :initial-months="month?[month]:[]" @saved="load"/>
  <OrderEditor v-if="issueTarget" ref="orderEditor" :target-id="issueTarget" :can-write="canWrite" hide-trigger @saved="orderSaved"/>
 </section>
</template>
<script setup>
import {computed,defineAsyncComponent,nextTick,onBeforeUnmount,ref,watch} from 'vue'
import {ElMessageBox} from 'element-plus'
import api from '@/api'
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {businessPaymentForm} from '@/utils/businessFinancePayment'
import {interpretationCurrencies} from '@/utils/interpretationCustomerFinance'
import ReadonlyField from './ReadonlyField.vue'
import AppForm from './AppForm.vue'
import PaymentRegistrationFields from './PaymentRegistrationFields.vue'
import InterpretationBoardPayment from './InterpretationBoardPayment.vue'
import InterpretationStatementDialog from './InterpretationStatementDialog.vue'
const props=defineProps({projectId:String,project:Object,mode:String,month:String,canWrite:Boolean})
const OrderEditor=defineAsyncComponent(()=>import('./InterpretationFinanceEditor.vue'))
const issueTarget=ref(''),orderEditor=ref()
async function editOrder(id){if(paymentState.value.dirty||paymentState.value.busy){await ElMessageBox.alert('请先保存当前合并结算付款，再修改订单。','付款尚未保存');return}issueTarget.value=id;await nextTick();orderEditor.value?.open()}
function orderSaved(){void load();emit('saved')}
const emit=defineEmits(['saved','invoice','payment-state'])
const summary=ref({orders:[],documents:[]}),selectedBoard=ref(''),statementVisible=ref(false),loading=ref(false),error=ref(''),paymentState=ref({dirty:false,busy:false}),emptyPayment=ref({...businessPaymentForm(),pricingMode:'aggregate'})
const prefix=computed(()=>props.mode==='sub_client'?'子客户 · ':props.mode==='special'?'特殊结算 · ':'多订单 · ')
const money=value=>formatFinanceMoney(value,'interpretation')
const paymentStatus=row=>({full:'已付全款',deposit:'已付定金',partial:'部分已付款',unrecorded:'未付款'}[row.payload?.settlement?.payment_status]||'未付款')
const required=value=>value==null?'未填写':value?'需要':'无需'
const taxLabel=value=>({incl_tax:'含税',excl_tax:'不含税'}[value]||'未确认')
const amountFields=[{key:'billing_totals',label:'项目计费金额'},{key:'totals_excl_tax',label:'不含税总价'},{key:'totals_incl_tax',label:'含税总价'}]
const paymentTotals=computed(()=>Object.entries(summary.value.billing_totals||{}).map(([currency,amount])=>({key:'merged:'+currency,currency,amount,label:'合并结算总价'})))
let controller
async function selectBoard(id){if(paymentState.value.busy)return;if(paymentState.value.dirty){try{await ElMessageBox.confirm('当前付款尚未保存，是否放弃并切换对账单？','切换付款对账单',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})}catch{return}}selectedBoard.value=id}
async function load(){controller?.abort();const request=controller=new AbortController();loading.value=true;error.value='';try{const data=await api.get(`/interpretation-customer-finance/merged-settlement/project/${props.projectId}`,{signal:request.signal});if(!request.signal.aborted){summary.value=data;if(!data.documents.some(board=>board.id===selectedBoard.value))selectedBoard.value=data.documents[0]?.id||''}}catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'合并结算加载失败')}finally{if(!request.signal.aborted)loading.value=false}}
watch(()=>[props.projectId,props.mode,props.month],load,{immediate:true})
onBeforeUnmount(()=>{controller?.abort();emit('payment-state',{dirty:false,busy:false})})
</script>
<style scoped>.merged-region{border:1px solid var(--el-border-color);border-radius:8px;padding:16px;margin:16px 0}.merged-region h3{margin:0 0 16px}.merged-totals{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.merged-actions{display:flex;gap:12px;margin:12px 0}.merged-region summary{cursor:pointer;margin:12px 0}.merged-region :deep(.oral-board-payment){border:0;margin:0;padding:0}@media(max-width:800px){.merged-totals{grid-template-columns:1fr}}</style>
