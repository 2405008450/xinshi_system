<template>
  <el-tabs v-model="activeTab" class="recruitment-finance-tabs" aria-label="订单结算信息">
    <el-tab-pane label="本订单情况" name="order">
      <div class="finance-order-config">
        <section class="finance-pricing-region" data-dialog-field-search-group data-dialog-field-search-group-title="结算模式">
          <h3 data-dialog-field-search-group-title>结算模式</h3>
          <ReadonlyField v-if="project.billed_by_parent" :model-value="'随母订单：'+modes[project.effective_settlement_mode||project.settlement_mode]" source="auto"/><el-radio-group v-else v-model="model.settlement.payment_method" class="finance-payment-methods" aria-label="结算模式">
            <div v-for="(label,key) in modes" :key="key" :data-dialog-field-search-label="label">
              <el-radio :value="key" :disabled="key==='sub_client'&&!project.sub_client_id">{{label}}</el-radio>
              <small>{{modeHints[key]}}</small>
            </div>
          </el-radio-group>
        </section>
        <section class="finance-pricing-region" data-dialog-field-search-group data-dialog-field-search-group-title="计价方式">
          <h3 data-dialog-field-search-group-title>计价方式</h3>
          <template v-if="recruitment"><el-form-item label="单价方式" prop="salary_pricing">
            <el-radio-group v-model="model.salary_pricing" aria-label="单价方式">
              <el-radio-button :value="true">薪资倍数</el-radio-button>
              <el-radio-button :value="false">固定金额</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <template v-if="model.salary_pricing"><el-alert v-if="salaryCandidates.length&&!model.rates.length" title="暂无已入职候选人，请先登记实际入职日期或将候选人状态设为已入职。" type="info" :closable="false"/>
            <section v-for="(price,index) in model.rates" :key="index" class="salary-combination" data-dialog-field-search-group :data-dialog-field-search-group-title="salaryTitle(index)">
            <div class="salary-group-heading"><h4 data-dialog-field-search-group-title>{{salaryTitle(index)}}</h4><div v-for="person in salaryPeople(price)" :key="person.id" class="salary-person"><el-button link type="primary" @click="openSalaryPerson(person)">{{person.name}}</el-button><el-select v-if="person.monthly_salary!=null&&person.annual_salary!=null" :model-value="price.salary_period" :aria-label="person.name+'计费薪资类型'" :disabled="disabled" @change="changePersonPeriod(person.id,$event)"><el-option label="月薪" value="monthly"/><el-option label="年薪" value="annual"/></el-select></div></div>
            <el-form-item :prop="`rates.${index}.salary_period`"><el-radio-group v-model="price.salary_period" :aria-label="`薪资类型${index+1}`" @change="regroupSalaries"><el-radio value="monthly">月薪</el-radio><el-radio value="annual">年薪</el-radio></el-radio-group></el-form-item>
            <div class="salary-fields">
              <el-form-item :label="price.salary_period==='annual'?'年薪金额':'月薪金额'" :prop="`rates.${index}.salary_basis`"><ReadonlyField :model-value="price.salary_basis==null?'候选人薪资待填写':formatFinanceAmount(price.salary_basis,module)" source="auto" /></el-form-item>
              <el-form-item label="倍数" :prop="`rates.${index}.salary_multiplier`"><el-input-number v-model="price.salary_multiplier" :min="0" :precision="6" :controls="false" placeholder="如1.5" /></el-form-item>
            </div>
            <el-button v-if="model.rates.length>1&&!salaryCandidates.length" link type="danger" :disabled="disabled" @click="model.rates.splice(index,1)">移除薪资类型</el-button>
            </section>
            <el-button v-if="!salaryCandidates.length" class="add-salary-combination" :disabled="disabled||model.rates.length>=100" @click="addRate">添加薪资类型</el-button>
            <small>薪资、货币及人数引用候选人已保存资料；仅已填实际入职日期或状态为已入职的候选人计费，每人选用月薪或年薪计费一次。点击姓名可查看和修改薪资，倍数可分别填写。</small>
          </template>
          </template><template v-else><el-form-item label="计价方式"><el-radio-group v-if="project.children?.length" v-model="model.aggregate_children"><el-radio-button :value="true">子订单汇总</el-radio-button><el-radio-button :value="false">工作量</el-radio-button></el-radio-group><ReadonlyField v-else model-value="工作量／独立总价" source="auto"/></el-form-item></template><el-form-item label="项目客户报价"><ReadonlyField :model-value="recruitment&&model.salary_pricing?salaryQuote(model):sourcePrice||'未填写'" source="auto" /></el-form-item>
        </section>
        <section class="finance-pricing-region" data-dialog-field-search-group data-dialog-field-search-group-title="客户结算设置">
          <h3 data-dialog-field-search-group-title>客户结算设置</h3>
          <ClientSettlementSettings :client-id="project.client_id" :module="module" />
          <FinanceSubjectSelect v-model="model.settlement.statement_subject_key" :special="model.settlement.payment_method==='special'" />
          <el-form-item label="单据需求"><el-checkbox v-model="model.settlement.quotation_required">需报价单</el-checkbox><el-checkbox v-model="model.settlement.statement_required">需对账单</el-checkbox><el-checkbox v-model="model.settlement.invoice_required">需发票</el-checkbox><div class="document-actions"><el-button link type="primary" :disabled="documentDisabled" @click="emit('statement')">打开对账单窗口</el-button><el-button link type="primary" :disabled="documentDisabled" @click="emit('invoice')">打开发票</el-button></div><small v-if="documentDisabled">保存后可查看最新单据。</small></el-form-item>
          <ProjectBillingPeriods :value="project" :module="module"/>
          <div class="customer-setting-fields">
            <el-form-item label="调整后的账单月份（第二）" prop="settlement.billing_month"><ReadonlyField v-if="project.billed_by_parent" :model-value="project.billing_month||'—'" source="auto"/><el-date-picker v-else v-model="model.settlement.billing_month" type="month" value-format="YYYY-MM" /></el-form-item>
            <el-form-item v-if="model.settlement.payment_method!=='special'" label="调整后的账期（第二）" prop="settlement.period_number"><ReadonlyField v-if="project.billed_by_parent" :model-value="project.effective_period_number?'第'+project.effective_period_number+'期':'整月（不分期）'" source="auto"/><template v-else><el-input-number v-model="model.settlement.period_number" :min="1" :max="999" :precision="0" :controls="false" placeholder="留空为整月（不分期）"/><small>与财务主表、对账单项目及价格与付款共用同一账期。</small></template></el-form-item>
            <el-form-item label="项目状态"><ReadonlyField :model-value="getProjectStatusLabel(module,project.project_status)" source="auto" /></el-form-item>
          </div>
        </section>
      </div>

      <section class="finance-pricing-region" data-dialog-field-search-group data-dialog-field-search-group-title="单价与人数">
        <p class="reference-sync-warning">保存单价后自动同步客户参考价及匹配项目；人数、工作量、折扣和调整后总价保留。</p>
        <div class="region-heading"><h3 data-dialog-field-search-group-title>{{recruitment?'单价与人数':aggregating?'子订单收费明细':'单价与工作量'}}</h3><el-button v-if="!(recruitment&&model.salary_pricing&&salaryCandidates.length)" :disabled="disabled||aggregating||model.rates.length>=100" @click="addRate">新增收费明细</el-button></div>
        <p v-if="recruitment&&model.salary_pricing&&salaryCandidates.length" class="finance-help">每组人数为对应候选人数量，货币与薪资引用同一份候选人资料。</p><p v-else-if="recruitment" class="finance-help">项目登记人数：{{project.headcount_min??project.headcount_max??'未填写'}}<template v-if="project.headcount_max!=null&&project.headcount_max!==project.headcount_min">～{{project.headcount_max}}</template>人，可按实际情况调整。含税与不含税分别填写；总价留空时按对应单价乘人数计算。</p>
        <el-table v-if="aggregating" :data="project.children||[]" row-key="id" border default-expand-all><el-table-column prop="order_no" label="订单号" min-width="180"/><el-table-column prop="project_name" label="项目名称" min-width="220"/><el-table-column label="不含税总价" min-width="160"><template #default="{row}">{{money(row.totals_excl_tax)}}</template></el-table-column><el-table-column label="含税总价" min-width="160"><template #default="{row}">{{money(row.totals_incl_tax)}}</template></el-table-column><el-table-column label="操作" width="100"><template #default="{row}"><el-button link type="primary" :disabled="documentDisabled||disabled" @click="emit('project',row)">打开订单</el-button></template></el-table-column></el-table><template v-else><p v-if="!recruitment" class="finance-help">含税与不含税分别填写；总价留空时按对应单价乘验收工作量计算。</p><section v-for="(price,index) in model.rates" :key="index" class="recruitment-rate" data-dialog-field-search-group :data-dialog-field-search-group-title="'收费明细 '+(index+1)">
          <h4 data-dialog-field-search-group-title>{{recruitment&&model.salary_pricing?salaryTitle(index)+' · ':''}}收费明细 {{index+1}}</h4>
          <div class="rate-fields">
            <el-form-item v-if="!recruitment" label="标注类型" :prop="`rates.${index}.project_type`"><el-select v-model="price.project_type" filterable clearable><el-option v-for="option in annotationTypes" :key="option.value" v-bind="option" /></el-select></el-form-item>
            <el-form-item :label="recruitment?'职位／服务费类型':'收费类型'" :prop="`rates.${index}.direction`"><el-input v-model="price.direction" maxlength="500" /></el-form-item>
            <el-form-item label="货币" :prop="`rates.${index}.currency`"><ReadonlyField v-if="recruitment&&model.salary_pricing&&salaryCandidates.length" :model-value="price.currency" source="auto"/><el-select v-else v-model="price.currency" filterable><el-option v-for="code in currencies" :key="code" :value="code" /></el-select></el-form-item>
            <el-form-item :label="recruitment?'人数':'验收工作量'" :prop="`rates.${index}.quantity`"><ReadonlyField v-if="recruitment&&model.salary_pricing&&salaryCandidates.length" :model-value="String(price.quantity)" source="auto"/><el-input-number v-else v-model="price.quantity" :min="0" :precision="recruitment?0:4" :controls="false" /></el-form-item>
            <el-form-item label="单位"><ReadonlyField v-if="recruitment" model-value="人" source="auto" /><el-select v-else v-model="price.unit" filterable allow-create><el-option v-for="unit in units" :key="unit" :value="unit"/></el-select></el-form-item>
          </div>
          <el-form-item v-if="recruitment&&model.salary_pricing" :label="'每人费用（'+({incl_tax:'含税',excl_tax:'不含税',legacy:'税口径未确认'}[model.settlement.tax_basis])+ '）'"><ReadonlyField :model-value="salaryUnit(price,model)==null?'待填写薪资及倍数':formatFinanceUnitPrice(salaryUnit(price,model),module)" source="auto" /></el-form-item>
          <TaxPriceFields v-else v-model="price.taxPrices" :prefix="`rates.${index}.taxPrices`" />
          <div v-if="model.settlement.tax_basis==='legacy'&&!(recruitment&&model.salary_pricing)" class="legacy-unit">
            <el-form-item label="原单价（税口径未确认）" :prop="`rates.${index}.amount`"><el-input-number v-model="price.amount" :min="0" :precision="6" :controls="false" /></el-form-item>
          </div>
          <div class="rate-actions"><el-button link type="danger" :disabled="disabled" @click="model.rates.splice(index,1)">移除明细</el-button></div>
        </section>

        </template><section class="finance-settlement-section" data-dialog-field-search-group data-dialog-field-search-group-title="总价与说明">
          <div class="region-heading"><h3 data-dialog-field-search-group-title>总价与说明</h3><div class="billing-mode"><span>计费口径</span><el-radio-group v-model="model.settlement.tax_basis" size="small" aria-label="计费口径"><el-radio-button value="excl_tax">不含税</el-radio-button><el-radio-button value="incl_tax">含税</el-radio-button><el-radio-button v-if="model.settlement.tax_basis==='legacy'" value="legacy">税口径未确认</el-radio-button></el-radio-group></div></div>
          <div class="finance-settlement-row">
            <div class="tax-totals">
              <div v-for="currency in amountCurrencies" :key="currency" class="currency-totals">
                <div v-for="basis in taxBases" :key="basis.value" class="tax-total">
                  <h4 :class="{'total-filled':amounts(basis.value)[currency]!=null}">{{basis.label}}总价 <small>{{currency}}</small></h4>
                  <div class="total-inputs">
                    <el-form-item label="自动计算" :data-dialog-field-search-label="basis.label+'自动计算总价'"><ReadonlyField :model-value="formatFinanceAmount(amounts(basis.value,false)[currency],module,2,'待填写')" source="auto" /></el-form-item>
                    <el-form-item label="折扣" :data-dialog-field-search-label="basis.label+'折扣'"><OrderDiscountField :model-value="adjustment(currency)[basis.key+'_discount']" :label="currency+' '+basis.label+'折扣'" @update:model-value="setAdjustment(currency,basis.key+'_discount',$event)" /></el-form-item>
                    <el-form-item label="调整后金额" :data-dialog-field-search-label="basis.label+'调整后总价'"><el-input-number :model-value="adjustmentNumber(currency,basis.key+'_amount')" :aria-label="currency+' '+basis.label+'调整后金额'" :min="0" :precision="2" :controls="false" placeholder="选填" @update:model-value="setAdjustment(currency,basis.key+'_amount',$event)" /></el-form-item>
                  </div>
                  <small>结算总价：{{formatFinanceAmount(amounts(basis.value)[currency],module,2,'待填写')}}</small>
                </div>
              </div>
            </div>
            <div class="finance-notes-grid"><el-form-item label="内部说明" prop="explanation"><el-input v-model="model.explanation" type="textarea" :rows="3" maxlength="5000" show-word-limit /></el-form-item><el-form-item label="客户说明" prop="settlement.customer_explanation"><el-input v-model="model.settlement.customer_explanation" type="textarea" :rows="3" maxlength="5000" show-word-limit /></el-form-item><small>客户说明用于对账单备注，内部说明仅供内部查看。</small></div>
          </div>
        </section>
      </section>

      <el-alert v-if="grouped" type="info" :closable="false">请在 <el-button link type="primary" @click="activeTab='merged'">{{modes[model.settlement.payment_method]}}</el-button> 查看结算情况和登记付款。</el-alert><PaymentRegistrationFields v-else v-model="model" :draft-totals="paymentTotals" :currency-options="currencies" :history-url="`/business-finance/${module}/project/${project.id}/payment-history`"/>
      <BusinessFinanceHistory :module="module" :project-id="project.id" :revision="project.revision"/>
    </el-tab-pane>
    <el-tab-pane v-if="grouped" :label="modes[model.settlement.payment_method]" name="merged"><el-alert v-if="documentDisabled" title="请先保存本订单修改，再查看结算情况及登记付款。" type="info" :closable="false"/><StatementDetail v-else :model-value="true" embedded :project-id="project.billing_root_id||project.id" :projects="[project]" :module="module" :initial-mode="model.settlement.payment_method" @payment-state="emit('payment-state',$event)"/></el-tab-pane>
  </el-tabs>
  <RecruitmentCandidateFinanceDialog v-if="salaryDialog" v-model="salaryDialog" :project-id="project.id" :project-name="project.project_name" :candidate-id="salaryCandidateId" :can-write="!disabled" @salary-saved="reloadSalaries"/>
</template>

<script setup>
import api from '@/api'
import {ElMessage} from 'element-plus'
import RecruitmentCandidateFinanceDialog from '@/views/project/recruitment/RecruitmentCandidateFinanceDialog.vue'
import {additionalFeeLines} from '@/utils/additionalServiceFees'
import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import ClientSettlementSettings from './ClientSettlementSettings.vue'
import {annotationProjectTypeOptions as annotationTypes} from '@/utils/annotationCatalog'
import {formatFinanceMoney,formatFinanceAmount,formatFinanceUnitPrice} from '@/utils/financeAmountDisplay'
import {computed,defineAsyncComponent,ref,watch} from 'vue'
import {translationSettlementModeLabels as modes} from '@/utils/settlementModes'
import {interpretationCurrencies as currencies} from '@/utils/interpretationCustomerFinance'
import {getProjectStatusLabel} from '@/utils/projectStatus'
import {businessAmounts} from '@/utils/businessFinanceAmounts'
import {taxPriceForm} from '@/utils/taxPrices'
import {initializeSalaryGroups,salaryQuote,salaryUnit,candidateSalaryGroups} from '@/utils/recruitmentSalaryPricing'
import FinanceSubjectSelect from './FinanceSubjectSelect.vue'
import ReadonlyField from './ReadonlyField.vue'
import TaxPriceFields from './TaxPriceFields.vue'
import OrderDiscountField from './OrderDiscountField.vue'
import BusinessFinanceHistory from './BusinessFinanceHistory.vue'
import PaymentRegistrationFields from './PaymentRegistrationFields.vue'
const StatementDetail=defineAsyncComponent(()=>import('./InterpretationStatementDialog.vue'))

const model=defineModel({type:Object,required:true})
const props=defineProps({project:{type:Object,required:true},sourcePrice:String,disabled:Boolean,documentDisabled:Boolean,module:{type:String,default:'recruitment'},aggregating:Boolean,aggregateChildren:Array})
const emit=defineEmits(['statement','invoice','project','payment-state'])
const salaryCandidates=ref([]),salaryDialog=ref(false),salaryCandidateId=ref('')
watch(()=>props.project,project=>{salaryCandidates.value=project.candidate_salaries||[]},{immediate:true})
const salaryTitle=index=>'薪资类型'+(model.value.rates.length>1?index+1:'')
const salaryPeople=price=>salaryCandidates.value.filter(person=>(price.salary_candidate_ids||[]).includes(person.id))
function regroupSalaries(){if(salaryCandidates.value.length)model.value.rates=candidateSalaryGroups(model.value,salaryCandidates.value)}
function changePersonPeriod(id,period){model.value.rates=model.value.rates.flatMap(row=>{if(!(row.salary_candidate_ids||[]).includes(id))return [row];return [{...row,salary_candidate_ids:row.salary_candidate_ids.filter(uid=>uid!==id)},{...row,salary_period:period,salary_candidate_ids:[id]}]});regroupSalaries()}
function openSalaryPerson(person){salaryCandidateId.value=person.id;salaryDialog.value=true}
async function reloadSalaries(){const id=props.project.id;try{const current=await api.get(`/business-finance/recruitment/project/${id}`);if(props.project.id!==id)return;salaryCandidates.value=current.candidate_salaries||[];regroupSalaries()}catch(error){ElMessage.error(error.detail||'薪资刷新失败，请重新打开价格与付款窗口')}}
const activeTab=ref('order')
watch(()=>props.project,()=>activeTab.value='order')
const grouped=computed(()=>['monthly','sub_client','special'].includes(model.value.settlement.payment_method))
const recruitment=computed(()=>props.module==='recruitment')
const units=['个','条','份','页','字','次','人','秒','分钟','小时','天','月','周','项','其他']
const money=value=>formatFinanceMoney(value,props.module)
const modeHints={individual:'每个项目单独结算。',monthly:'同客户、同月份项目合并制作对账单。',sub_client:'按当前子客户合并制作对账单。',special:'对账单保留独立设置，单内调整不回写项目收费。'}
watch(()=>[model.value,model.value.salary_pricing],()=>{if(recruitment.value&&model.value.salary_pricing){initializeSalaryGroups(model.value);regroupSalaries()}},{immediate:true})
const taxBases=computed(()=>[{key:'excl',value:'excl_tax',label:'不含税'},{key:'incl',value:'incl_tax',label:'含税'},...(model.value.settlement.tax_basis==='legacy'?[{key:'legacy',value:'legacy',label:'税口径未确认'}]:[])])
const amountCurrencies=computed(()=>[...new Set([...(model.value.rates||[]).map(row=>row.currency),...additionalFeeLines(model.value.additional_fees,{counts:model.value.workload_counts,rates:model.value.rates}).map(row=>row.currency),...(model.value.settlement_adjustments||[]).map(row=>row.currency),...(props.aggregateChildren||[]).flatMap(row=>row.amount_currencies||[])])])
const amounts=(basis,adjust=true)=>businessAmounts(model.value,basis,props.aggregating?props.aggregateChildren:null,adjust)
const paymentTotals=computed(()=>Object.entries(amounts(model.value.settlement.tax_basis)).map(([currency,amount])=>({key:'billing:'+currency,label:'项目计费金额',currency,amount})))
const adjustment=currency=>(model.value.settlement_adjustments||[]).find(row=>row.currency===currency)||{}
const adjustmentNumber=(currency,key)=>adjustment(currency)[key]==null?undefined:Number(adjustment(currency)[key])
function setAdjustment(currency,key,value){
  const rows=model.value.settlement_adjustments||=[]
  let row=rows.find(row=>row.currency===currency)
  if(!row){row={currency};rows.push(row)}
  if(value==null||value==='')delete row[key]
  else row[key]=value
  if(Object.keys(row).length===1)rows.splice(rows.indexOf(row),1)
}
function addRate(){model.value.rates.push({direction:recruitment.value?(props.project.position_title||'招聘服务费'):'收费明细',currency:'CNY',amount:undefined,quantity:recruitment.value?(props.project.headcount_min??props.project.headcount_max??undefined):undefined,unit:recruitment.value?'人':'个',taxPrices:taxPriceForm(),...(recruitment.value&&model.value.salary_pricing?{salary_group:true,salary_period:'monthly',salary_basis:undefined,salary_multiplier:undefined}:{})})}
</script>

<style scoped>
.recruitment-finance-tabs{min-width:0}.finance-order-config{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:12px;margin:16px 0}.finance-pricing-region{min-width:0;margin:0 0 16px;padding:16px;border:1px solid var(--el-border-color);border-radius:8px}.finance-order-config>.finance-pricing-region{margin:0;min-width:0}.finance-order-config>.finance-pricing-region:first-child{grid-row:span 2}.finance-pricing-region h3{margin:0 0 12px;font-size:14px}.finance-payment-methods{display:grid;gap:10px}.finance-payment-methods>div{display:grid}.finance-payment-methods small{padding-left:24px}.salary-fields,.customer-setting-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.document-actions{display:flex;gap:12px;flex-wrap:wrap;width:100%}.document-actions .el-button{margin:0}.region-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px}.region-heading h3{margin:0}.billing-mode{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.finance-help,small{color:var(--el-text-color-secondary);font-size:12px;line-height:1.6}.finance-help{margin:0 0 14px}.recruitment-rate{padding:14px 0;border-bottom:1px solid var(--el-border-color-lighter)}.rate-fields{display:grid;grid-template-columns:minmax(180px,2fr) repeat(3,minmax(100px,1fr));gap:14px}.rate-actions{display:flex;justify-content:flex-end}.legacy-unit{max-width:320px}.finance-settlement-section{padding-top:20px}.finance-settlement-row{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:24px}.currency-totals,.finance-notes-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.finance-notes-grid>small{grid-column:1/-1}.currency-totals+.currency-totals{margin-top:16px}.tax-total{min-width:0}.tax-total h4{display:inline-block;margin:0 0 12px;padding:5px 0;font-size:14px;font-weight:500}.tax-total h4 small{margin-left:6px}.tax-total h4.total-filled{padding:5px 8px;border-radius:4px;background:#111;color:#fff;font-weight:600}.tax-total h4.total-filled small{color:inherit}.total-inputs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.total-inputs :deep(.el-form-item__label){font-size:12px}.recruitment-finance-tabs :deep(.el-input-number),.recruitment-finance-tabs :deep(.el-select),.recruitment-finance-tabs :deep(.el-date-editor.el-input){width:100%}
@media(max-width:1100px){.finance-settlement-row{grid-template-columns:minmax(0,1fr)}}
@media(max-width:880px){.finance-order-config{grid-template-columns:minmax(0,1fr)}.finance-order-config>.finance-pricing-region:first-child{grid-row:auto}}
@media(max-width:650px){.finance-order-config,.salary-fields,.customer-setting-fields,.finance-notes-grid,.currency-totals{grid-template-columns:minmax(0,1fr)}.rate-fields{grid-template-columns:repeat(2,minmax(0,1fr))}.rate-fields>.el-form-item:first-child{grid-column:1/-1}.finance-pricing-region{padding:12px}.region-heading{align-items:flex-start}}
</style>

<style scoped>.recruitment-rate>h4{margin:0 0 14px;font-size:13px;font-weight:500}.reference-sync-warning{color:var(--el-color-danger);font-size:13px;line-height:1.6}</style>

<style scoped>.salary-combination{border:1px solid var(--el-border-color-light);border-radius:8px;padding:14px;margin:12px 0}.salary-combination h4{margin:0 0 12px;font-weight:700}.add-salary-combination{font-weight:700;margin:8px 0}.salary-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}@media(max-width:600px){.salary-fields{grid-template-columns:minmax(0,1fr)}}</style>

<style scoped>.salary-group-heading{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}.salary-group-heading h4{margin:0}.salary-person{display:flex;align-items:center;gap:6px}.salary-person .el-select{width:88px}.salary-person .el-button{margin:0}</style>
