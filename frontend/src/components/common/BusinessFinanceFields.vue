<template>
  <el-tabs v-model="activeTab" class="recruitment-finance-tabs" aria-label="订单结算信息" :before-leave="leaveTab">
    <el-tab-pane label="本订单情况" name="order">
      <div class="finance-order-config">
        <section class="finance-pricing-region" data-dialog-field-search-group data-dialog-field-search-group-title="结算模式">
          <FinanceSettingsDisclosure title="结算模式" :reset-key="project.id">
          <DispatchCycle v-if="dispatch" :cycle="project.dispatch_cycle||{months:3,is_parent:true,units:[]}" :summary="project.dispatch_summary" editable :disabled="disabled" :months="model.dispatch_cycle?.months" @change="model.dispatch_cycle={months:$event,revision:project.dispatch_cycle?.revision||0}"/>
          <ReadonlyField v-else-if="project.billed_by_parent"  :model-value="'随母订单：'+modes[project.effective_settlement_mode||project.settlement_mode]" source="auto"/><el-radio-group v-else v-model="model.settlement.payment_method" class="finance-payment-methods" aria-label="结算模式">
            <div v-for="(label,key) in modes" :key="key" :data-dialog-field-search-label="label">
              <el-radio :value="key" :disabled="key==='sub_client'&&!project.sub_client_id">{{label}}</el-radio>
              <small>{{modeHints[key]}}</small>
            </div>
          </el-radio-group>
                  <ProjectBillingPeriods v-if="project.id&&!dispatch" :value="project" :module="module"/>
          <div v-if="!dispatch" class="customer-setting-fields">
            <el-form-item label="调整后的账单月份（第二）" prop="settlement.billing_month"><ReadonlyField v-if="project.billed_by_parent" :model-value="project.billing_month||'—'" source="auto"/><el-date-picker v-else v-model="model.settlement.billing_month" type="month" value-format="YYYY-MM" /></el-form-item>
            <el-form-item v-if="model.settlement.payment_method!=='special'" label="调整后的账期（第二）" prop="settlement.period_number"><ReadonlyField v-if="project.billed_by_parent" :model-value="project.effective_period_number?'第'+project.effective_period_number+'期':'整月（不分期）'" source="auto"/><template v-else><el-input-number v-model="model.settlement.period_number" :min="1" :max="999" :precision="0" :controls="false" placeholder="留空为整月（不分期）"/><small>与财务主表、对账单项目及价格与付款共用同一账期。</small></template></el-form-item>
</div>
        </FinanceSettingsDisclosure>
        <FinanceSettingsDisclosure class="finance-pricing-controls" title="计价方式" :reset-key="project.id">
          <el-radio-group :model-value="model.settlement.pricing_mode==='fixed'?'fixed':model.aggregate_children&&project.children?.length?'aggregate':'metric'" aria-label="计价方式" @update:model-value="mode=>{model.aggregate_children=mode==='aggregate';model.settlement.pricing_mode=mode==='fixed'?'fixed':'time'}"><el-radio-button value="metric">{{recruitment?'人数':'工作量'}}</el-radio-button><el-radio-button value="fixed">固定收费</el-radio-button><el-radio-button value="aggregate" :disabled="!project.children?.length">子订单汇总</el-radio-button></el-radio-group>
          <template v-if="recruitment&&model.settlement.pricing_mode!=='fixed'"><el-form-item label="单价方式" prop="salary_pricing">
            <el-radio-group v-if="dispatch" v-model="model.dispatchPricing" aria-label="单价方式">
              <el-radio-button :value="true">客户薪资</el-radio-button>
              <el-radio-button :value="false">固定金额</el-radio-button>
            </el-radio-group>
            <el-radio-group v-else v-model="model.salary_pricing" aria-label="单价方式">
              <el-radio-button :value="true">薪资倍数</el-radio-button>
              <el-radio-button :value="false">固定金额</el-radio-button>
            </el-radio-group>
          </el-form-item>

          </template>
          <el-form-item v-if="module==='annotation'" label="项目客户报价">
            <ReadonlyField :model-value="sourcePrice || '未填写'" source="auto" />
          </el-form-item>
        </FinanceSettingsDisclosure>
        </section>
        <FinanceSettingsDisclosure class="finance-pricing-region" title="客户结算设置" :reset-key="project.id">
          <BusinessCustomerSettlementSettings v-model="model.settlement" :project="project" :module="module" :disabled="disabled" :actions-disabled="documentDisabled" @quotation="emit('quotation')" @statement="emit('statement')" @invoice="emit('invoice')"/>
          <div class="customer-setting-fields">
            <el-form-item label="项目状态"><ReadonlyField :model-value="getProjectStatusLabel(module,project.project_status,project.project_subtype)" source="auto" /></el-form-item>
          </div>
        </FinanceSettingsDisclosure>
      </div>

      <ParentChargeBreakdown v-if="aggregating&&model.settlement.pricing_mode!=='fixed'" :children="aggregateChildren||[]" :billing="amounts(model.settlement.tax_basis)"/>
      <FinanceSettingsDisclosure v-if="aggregating && model.settlement.pricing_mode!=='fixed'" title="子订单收费明细" class="finance-pricing-region" :reset-key="project.id">
        <el-table :data="project.children||[]" row-key="id" border default-expand-all><el-table-column prop="order_no" label="订单号" min-width="180"/><el-table-column prop="project_name" label="项目名称" min-width="220"/><el-table-column label="总价／项目计费金额" min-width="230"><template #default="{row}"><FinanceAmountCell :module="module" :client-id="row.client_id||project.client_id" tabs project-follows-basis :billing-basis="row.payload?.settlement?.tax_basis" :reset-key="row.id" :excl="row.totals_excl_tax" :incl="row.totals_incl_tax" :project="row.billing_totals"/></template></el-table-column><el-table-column label="操作" width="100"><template #default="{row}"><el-button link type="primary" :disabled="documentDisabled||disabled" @click="emit('project',row)">打开订单</el-button></template></el-table-column></el-table>
      </FinanceSettingsDisclosure>
      <FinancePriceTotalPanel :reset-key="project.id"><template #unit>
      <p v-if="aggregating && model.settlement.pricing_mode!=='fixed'">单价按子订单汇总，可展开“子订单收费明细”查看。</p>
      <section v-else-if="model.settlement.pricing_mode!=='fixed'" class="finance-pricing-region" data-dialog-field-search-group :data-dialog-field-search-group-title="recruitment?'单价与人数':'单价与工作量'">
        <div v-if="dispatch" class="region-heading">
          <strong>{{model.dispatchPricing?'客户薪资':'固定金额'}}</strong>
          <el-button v-if="project.id" link type="primary" @click="openSalaryTable('monthly',assigned.find(p=>p.id===selectedPerson))">简历人选跟进情况表</el-button>
          <el-button type="primary" plain :disabled="!model.rates.length" @click="compareVisible=true">薪资对比</el-button>
        </div>
        <p v-else-if="module==='development'" class="finance-help">按合同填写服务内容和计费单位，可分行登记里程碑、工时或项目费用。单价仅用于本项目。</p>
        <p v-else class="reference-sync-warning">保存单价后自动同步客户参考价及匹配项目；{{recruitment?'人数':'工作量'}}、折扣和调整后总价保留。</p>
        <div class="region-heading"><h3 data-dialog-field-search-group-title>{{recruitment?'单价与人数':'单价与工作量'}}</h3><el-button v-if="!personalPricing&&!(recruitment&&model.salary_pricing&&salaryCandidates.length)" :disabled="disabled||model.rates.length>=100" @click="addRate">新增收费明细</el-button></div>
          <template v-if="recruitment&&model.salary_pricing"><div v-if="salaryCandidates.length&&!model.rates.length" class="salary-default-terms">
            <p class="finance-help">暂无已入职候选人，可先填写月薪／年薪倍数；入职后引用候选人薪资计算，每人只计费一次。</p>
            <el-form-item label="薪资类型" prop="salary_period"><el-radio-group v-model="model.salary_period" aria-label="默认薪资类型"><el-radio value="monthly">月薪</el-radio><el-radio value="annual">年薪</el-radio></el-radio-group><el-button v-if="project.id" link type="primary" class="salary-follow-up" @click="openSalaryTable(model.salary_period)">简历人选跟进情况表</el-button><span v-else class="finance-help">保存项目后可填写人选薪资</span></el-form-item>
            <el-form-item label="倍数" prop="salary_multiplier"><el-input-number v-model="model.salary_multiplier" :min="0" :precision="6" :controls="false" placeholder="如0.5，即0.5倍月薪／年薪" aria-label="默认薪资倍数"/></el-form-item>
            </div>
            <section v-for="(price,index) in model.rates" :key="index" class="salary-combination" data-dialog-field-search-group :data-dialog-field-search-group-title="salaryTitle(index)">
            <div class="salary-group-heading"><h4 data-dialog-field-search-group-title>{{salaryTitle(index)}}</h4><div v-for="person in salaryPeople(price)" :key="person.id" class="salary-person"><el-button link type="primary" @click="openSalaryTable(price.salary_period,person)">{{person.name}}</el-button><el-select v-if="person.monthly_salary!=null&&person.annual_salary!=null" :model-value="price.salary_period" :aria-label="person.name+'计费薪资类型'" :disabled="disabled" @change="changePersonPeriod(person.id,$event)"><el-option label="月薪" value="monthly"/><el-option label="年薪" value="annual"/></el-select></div></div>
            <el-form-item :prop="`rates.${index}.salary_period`"><el-radio-group v-model="price.salary_period" :aria-label="`薪资类型${index+1}`" @change="regroupSalaries"><el-radio value="monthly">月薪</el-radio><el-radio value="annual">年薪</el-radio></el-radio-group><el-button v-if="project.id" link type="primary" class="salary-follow-up" @click="openSalaryTable(price.salary_period)">简历人选跟进情况表</el-button><span v-else class="finance-help">保存项目后可填写人选薪资</span></el-form-item>
            <div class="salary-fields">
              <el-form-item :label="price.salary_period==='annual'?'年薪金额':'月薪金额'" :prop="`rates.${index}.salary_basis`"><ReadonlyField :model-value="price.salary_basis==null?'候选人薪资待填写':formatFinanceAmount(price.salary_basis,module)" source="auto" /></el-form-item>
              <el-form-item label="倍数" :prop="`rates.${index}.salary_multiplier`"><el-input-number v-model="price.salary_multiplier" :min="0" :precision="6" :controls="false" placeholder="如1.5" /></el-form-item>
            </div>
            <el-button v-if="model.rates.length>1&&!salaryCandidates.length" link type="danger" :disabled="disabled" @click="model.rates.splice(index,1)">移除薪资类型</el-button>
            </section>
            <el-button v-if="!salaryCandidates.length" class="add-salary-combination" :disabled="disabled||model.rates.length>=100" @click="addRate">添加薪资类型</el-button>
            <small>薪资、货币及人数引用候选人已保存资料；仅已填实际入职日期或状态为已入职的候选人计费，每人选用月薪或年薪计费一次。点击姓名可查看和修改薪资，倍数可分别填写。</small>
          </template>
        <p v-if="dispatch && model.dispatchPricing" class="finance-help">客户月薪按每人计算，含加班费。收费金额为月薪合计 × 人数。人选付款单独登记。</p><p v-else-if="recruitment&&model.salary_pricing&&salaryCandidates.length" class="finance-help">每组人数为对应候选人数量，货币与薪资引用同一份候选人资料。</p><p v-else-if="recruitment" class="finance-help">项目登记人数：{{project.headcount_min??project.headcount_max??'未填写'}}<template v-if="project.headcount_max!=null&&project.headcount_max!==project.headcount_min">～{{project.headcount_max}}</template>人，可按实际情况调整。含税与不含税分别填写；总价留空时按对应单价乘人数计算。</p>
        <p v-if="!recruitment" class="finance-help">含税与不含税分别填写；总价留空时按对应单价乘验收工作量计算。</p>
        <el-tabs v-if="personalPricing && assigned.length>1" v-model="selectedPerson" class="dispatch-person-tabs" type="card">
          <el-tab-pane v-for="person in assigned" :key="person.id" :name="person.id" :label="person.name"/>
        </el-tabs>
        <section v-for="(price,index) in model.rates" v-show="!personalPricing||price.salary_candidate_ids?.[0]===selectedPerson" :key="personalPricing?price.salary_candidate_ids?.[0]:index" class="recruitment-rate" data-dialog-field-search-group :data-dialog-field-search-group-title="'收费明细 '+(index+1)">
          <h4 data-dialog-field-search-group-title>{{personalPricing?assigned[index]?.name+(model.dispatchPricing?' · 客户薪资':' · 固定金额'):(recruitment&&model.salary_pricing?salaryTitle(index)+' · ':'')+'收费明细 '+(index+1)}}</h4>
          <div class="rate-fields">
            <el-form-item v-if="!recruitment&&project.pricing_scope_choices?.length" label="项目子类型及语种"><el-select :model-value="scopeKey(price)" @change="bindScope(price,$event)"><el-option v-for="scope in project.pricing_scope_choices" :key="scopeKey(scope)" :value="scopeKey(scope)" :label="scope.label"/></el-select></el-form-item><el-form-item v-else-if="module==='annotation'" label="项目子类型" :prop="`rates.${index}.project_type`"><el-select v-model="price.project_type" filterable clearable><el-option v-for="option in annotationTypes" :key="option.value" v-bind="option" /></el-select></el-form-item>
            <el-form-item :label="recruitment?'职位／服务费类型':'收费类型'" :prop="`rates.${index}.direction`"><ReadonlyField v-if="recruitment||project.pricing_scope_choices?.length" :model-value="recruitment?(project.position_title||price.direction):price.direction" source="auto"/><el-input v-else v-model="price.direction" maxlength="500" /></el-form-item>
            <el-form-item label="货币" :prop="`rates.${index}.currency`"><ReadonlyField v-if="recruitment&&model.salary_pricing&&salaryCandidates.length" :model-value="price.currency" source="auto"/><el-select v-else v-model="price.currency" filterable><el-option v-for="code in currencies" :key="code" :value="code" /></el-select></el-form-item>
            <el-form-item :label="recruitment?'人数':'验收工作量'" :prop="`rates.${index}.quantity`"><ReadonlyField v-if="personalPricing||(recruitment&&model.salary_pricing&&salaryCandidates.length)" :model-value="String(price.quantity)" source="auto"/><el-input-number v-else v-model="price.quantity" :min="0" :precision="recruitment?0:4" :controls="false" /></el-form-item>
            <el-form-item label="单位"><ReadonlyField v-if="recruitment" model-value="人" source="auto" /><el-select v-else v-model="price.unit" filterable allow-create><el-option v-for="unit in module==='development'?['项','阶段','小时','人天','月']:units"  :key="unit" :value="unit"/></el-select></el-form-item>
          </div>
          <el-form-item v-if="recruitment&&model.salary_pricing" :label="'每人费用（'+({incl_tax:'含税',excl_tax:'不含税',legacy:'税口径未确认'}[model.settlement.tax_basis])+ '）'"><ReadonlyField :model-value="salaryUnit(price,model)==null?'待填写薪资及倍数':formatFinanceUnitPrice(salaryUnit(price,model),module)" source="auto" /></el-form-item>
          <DispatchSalaryFields v-else-if="dispatch && model.dispatchPricing && price.dispatch_salary" v-model="price.dispatch_salary" :currency="price.currency"/>
          <TaxPriceFields :module="module" :client-id="project.client_id" v-else v-model="price.taxPrices" :show-totals="false" :prefix="`rates.${index}.taxPrices`" />
          <div v-if="model.settlement.tax_basis==='legacy'&&!model.dispatchPricing&&!(recruitment&&model.salary_pricing)" class="legacy-unit">
            <el-form-item label="原单价（税口径未确认）" :prop="`rates.${index}.amount`"><FinanceNumberInput :module="module" :client-id="project.client_id" kind="unit_price" v-model="price.amount" :min="0" :precision="6" :controls="false" /></el-form-item>
          </div>
          <div v-if="!personalPricing" class="rate-actions"><el-button link type="danger" :disabled="disabled" @click="model.rates.splice(index,1)">移除明细</el-button></div>
        </section>

        </section><p v-if="model.settlement.pricing_mode==='fixed'">当前采用固定收费，在下方总价区域填写金额。</p></template><template #total><section class="finance-pricing-region finance-settlement-section" data-dialog-field-search-group data-dialog-field-search-group-title="总价与说明">
          <div class="region-heading"><h3 data-dialog-field-search-group-title>总价与说明</h3><div class="billing-mode"><span>计费口径</span><el-radio-group v-model="model.settlement.tax_basis" size="small" aria-label="计费口径"><el-radio-button value="excl_tax">不含税</el-radio-button><el-radio-button value="incl_tax">含税</el-radio-button><el-radio-button v-if="model.settlement.tax_basis==='legacy'" value="legacy">税口径未确认</el-radio-button></el-radio-group></div></div>
          <section v-if="dispatchActive" class="dispatch-summary">
            <h4>{{model.dispatchPricing?'客户薪资':'固定金额'}}汇总（进账核对金额）</h4>
            <div v-for="(rate,index) in model.rates" :key="index">{{personalPricing?assigned[index]?.name:'明细 '+(index+1)}}　{{rate.currency}} {{salaryText(model.dispatchPricing?breakdown(rate.dispatch_salary).total:dispatchFixedAmount(rate,model.settlement.tax_basis))}} × {{rate.quantity??'待填'}} 人</div>
            <strong v-for="code in new Set(model.rates.map(r=>r.currency))" :key="code">合计　{{code}} {{amounts(model.settlement.tax_basis)[code]??'待填写'}}</strong>
          </section>
          <div class="finance-settlement-row">
            <FinanceAmountCell v-if="!dispatchActive" :module="module" :client-id="project.client_id" tabs project-follows-basis :billing-basis="model.settlement.tax_basis" :reset-key="model" :excl="amounts('excl_tax')" :incl="amounts('incl_tax')" :project="amounts(model.settlement.tax_basis)"><template #default="{basis:shownBasis}"><FinanceSettingsDisclosure v-if="model.settlement.pricing_mode!=='fixed'&&!model.salary_pricing&&!aggregating&&model.rates.length" title="明细总价（选填）" :reset-key="project.id"><el-form-item v-for="(price,index) in model.rates" :key="index" :label="'收费明细 '+(index+1)+' · '+(shownBasis==='incl'?'含税总价':'不含税总价')" :prop="`rates.${index}.taxPrices.${shownBasis==='incl'?'totalInclTax':'totalExclTax'}`"><FinanceNumberInput :module="module" :client-id="project.client_id" v-model="price.taxPrices[shownBasis==='incl'?'totalInclTax':'totalExclTax']" :min="0" :precision="2" :controls="false" placeholder="留空按单价与数量计算"/></el-form-item></FinanceSettingsDisclosure><div class="tax-totals">
              <div v-for="currency in amountCurrencies" :key="currency" class="currency-totals">
                <div v-for="basis in taxBases.filter(item=>item.key===shownBasis||item.key==='legacy')" :key="basis.value" class="tax-total">
                  <h4 v-if="amountCurrencies.length>1" :class="{'total-filled':amounts(basis.value)[currency]!=null}">{{basis.label}}总价 <small>{{currency}}</small></h4>
                  <div class="total-inputs">
                    <el-form-item label="自动计算" :data-dialog-field-search-label="basis.label+'自动计算总价'"><ReadonlyField :model-value="formatFinanceAmount(amounts(basis.value,false)[currency],module,2,'待计算')" source="auto" /></el-form-item>
                    <el-form-item label="折扣" :data-dialog-field-search-label="basis.label+'折扣'"><OrderDiscountField :preview="discountPreview(amounts(basis.value,false)[currency],adjustment(currency)[basis.key+'_discount'],currency,module,project.client_id)" :model-value="adjustment(currency)[basis.key+'_discount']" :label="currency+' '+basis.label+'折扣'" @update:model-value="setAdjustment(currency,basis.key+'_discount',$event)" /></el-form-item>
                    <el-form-item label="调整后金额" :data-dialog-field-search-label="basis.label+'调整后总价'"><FinanceNumberInput :module="module" :client-id="project.client_id" :model-value="adjustmentNumber(currency,basis.key+'_amount')" :aria-label="currency+' '+basis.label+'调整后金额'" :min="0" :precision="2" :controls="false" placeholder="选填" @update:model-value="setAdjustment(currency,basis.key+'_amount',$event)" /></el-form-item>
                  </div>
                  <small>结算总价：{{formatFinanceAmount(amounts(basis.value)[currency],module,2,'待填写')}}</small>
                </div>
              </div>
            </div>
            </template></FinanceAmountCell><div class="finance-notes-grid"><el-form-item label="内部说明" prop="explanation"><el-input v-model="model.explanation" type="textarea" :rows="3" maxlength="5000" show-word-limit /></el-form-item><el-form-item label="客户说明" prop="settlement.customer_explanation"><el-input v-model="model.settlement.customer_explanation" type="textarea" :rows="3" maxlength="5000" show-word-limit /></el-form-item><small>客户说明用于对账单备注，内部说明仅供内部查看。</small></div>
          </div>
        </section></template></FinancePriceTotalPanel>

      <p v-if="project.dispatch_cycle?.is_parent">母订单仅汇总子订单金额，不参与进账核对。</p>
      <el-alert v-else-if="grouped"  type="info" :closable="false">请在 <el-button link type="primary" @click="activeTab='merged'">{{modes[effectiveMode]}}</el-button> 查看结算情况和登记付款。</el-alert>
      <el-alert v-else-if="project.billed_by_parent" type="info" :closable="false" title="子订单随母订单登记付款，请打开母订单的价格与付款窗口。"/>
      <PaymentRegistrationFields :statement-totals="project.payment_plan_statement_totals" :module="module" :client-id="project.client_id" v-else v-model="model" class="finance-pricing-region" :draft-totals="paymentTotals" :currency-options="currencies" :history-url="project.id ? `/business-finance/${module}/project/${project.id}/payment-history` : ''"><template v-if="dispatch" #plan-entry><DispatchCycle :cycle="project.dispatch_cycle||{months:3,is_parent:true,units:[]}" :months="model.dispatch_cycle?.months"/></template><template #actions><el-button :disabled="documentDisabled" @click="emit('invoice')">打开发票</el-button></template></PaymentRegistrationFields>
      <BusinessFinanceHistory v-if="project.id" :client-id="project.client_id" :module="module" :project-id="project.id" :order-no="project.order_no" :revision="project.revision"/>
    </el-tab-pane>
    <el-tab-pane v-if="grouped" :label="modes[effectiveMode]" name="merged"><el-alert v-if="documentDisabled" title="请先保存本订单修改，再查看结算情况及登记付款。" type="info" :closable="false"/><InterpretationMergedSettlement v-else-if="activeTab==='merged'" :module="module" :project-id="project.billing_root_id||project.id" :project="project" :mode="effectiveMode" :month="project.billing_month" :can-write="!disabled" @project="emit('project',$event)" @invoice="emit('invoice')" @saved="emit('saved')" @payment-state="setPaymentState"/></el-tab-pane>
  </el-tabs>
  <DispatchSalaryComparison v-if="compareVisible" v-model="compareVisible" :rates="model.rates" :people="personalPricing?assigned:salaryCandidates" :initial-id="personalPricing?selectedPerson:undefined" :fixed-amount="!model.dispatchPricing" :basis="model.settlement.tax_basis"/>
  <RecruitmentCandidateFinanceDialog :dispatch="dispatch" v-if="salaryDialog" v-model="salaryDialog" :project-id="project.id" :project-name="project.project_name" :candidate-id="salaryCandidateId" :all-candidates="!salaryCandidateId" :salary-period="salaryFocusPeriod" :can-write="!disabled" @salary-saved="reloadSalaries"/>
</template>

<script setup>
import ParentChargeBreakdown from './ParentChargeBreakdown.vue'
import DispatchCycle from '@/components/common/DispatchCycle.vue'
import DispatchSalaryFields from '@/views/project/recruitment/DispatchSalaryFields.vue'
import DispatchSalaryComparison from '@/views/project/recruitment/DispatchSalaryComparison.vue'
import {salaryForm,breakdown,salaryText,dispatchFixedAmount} from '@/utils/dispatchSalary'
import FinanceNumberInput from '@/components/common/FinanceNumberInput.vue'
import {discountPreview} from '@/utils/discountPreview'
import FinancePriceTotalPanel from './FinancePriceTotalPanel.vue'
import FinanceSettingsDisclosure from './FinanceSettingsDisclosure.vue'
import FinanceAmountCell from '@/components/common/FinanceAmountCell.vue'
import api from '@/api'
import {ElMessage,ElMessageBox} from 'element-plus'
import RecruitmentCandidateFinanceDialog from '@/views/project/recruitment/RecruitmentCandidateFinanceDialog.vue'
import {additionalFeeLines} from '@/utils/additionalServiceFees'
import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import {annotationProjectTypeOptions as annotationTypes} from '@/utils/annotationCatalog'
import {financeFormatter} from '@/utils/financeAmountDisplay'
import {computed,defineAsyncComponent,ref,watch} from 'vue'
import {translationSettlementModeLabels as modes} from '@/utils/settlementModes'
import {interpretationCurrencies as currencies} from '@/utils/interpretationCustomerFinance'
import {getProjectStatusLabel} from '@/utils/projectStatus'
import {businessAmounts} from '@/utils/businessFinanceAmounts'
import {taxPriceForm} from '@/utils/taxPrices'
import {initializeSalaryGroups,salaryUnit,candidateSalaryGroups} from '@/utils/recruitmentSalaryPricing'
import BusinessCustomerSettlementSettings from './BusinessCustomerSettlementSettings.vue'
import ReadonlyField from './ReadonlyField.vue'
import TaxPriceFields from './TaxPriceFields.vue'
import OrderDiscountField from './OrderDiscountField.vue'
import BusinessFinanceHistory from './BusinessFinanceHistory.vue'
import PaymentRegistrationFields from './PaymentRegistrationFields.vue'
const InterpretationMergedSettlement=defineAsyncComponent(()=>import('./InterpretationMergedSettlement.vue'))

const model=defineModel({type:Object,required:true})
const props=defineProps({project:{type:Object,required:true},sourcePrice:String,disabled:Boolean,documentDisabled:Boolean,module:{type:String,default:'recruitment'},aggregating:Boolean,aggregateChildren:Array})
const emit=defineEmits(['quotation','statement','invoice','project','payment-state','saved'])
const dispatch=computed(()=>props.module==='recruitment'&&props.project.project_subtype==='全职外派')
const compareVisible=ref(false)
watch(()=>[model.value.dispatchPricing,model.value.rates.length],()=>{
  if(!dispatch.value||!model.value.dispatchPricing)return
  for(const rate of model.value.rates)rate.dispatch_salary??=salaryForm(null,rate.amount)
},{immediate:true})
const salaryCandidates=ref([]),salaryDialog=ref(false),salaryCandidateId=ref('')
watch(()=>props.project,project=>{salaryCandidates.value=project.candidate_salaries||[]},{immediate:true})
const selectedPerson=ref('')
const assigned=computed(()=>salaryCandidates.value.filter(p=>p.actual_onboard_date))
const dispatchActive=computed(()=>dispatch.value&&model.value.settlement.pricing_mode!=='fixed'&&(model.value.dispatchPricing||assigned.value.length>0))
const personalPricing=computed(()=>dispatchActive.value&&assigned.value.length>0)
watch([dispatchActive,assigned],()=>{
  if(!personalPricing.value)return
  const previous=model.value.rates
  const linked=new Map(previous.filter(r=>r.salary_candidate_ids?.length).map(r=>[r.salary_candidate_ids[0],r]))
  const unassigned=previous.filter(r=>!r.salary_candidate_ids?.length)
  model.value.rates=assigned.value.map((person,i)=>{
    const existing=linked.get(person.id)||unassigned[i]
    const rate=existing||{direction:props.project.position_title||'招聘服务费',unit:'人',currency:previous[0]?.currency||'CNY',taxPrices:taxPriceForm()}
    if(model.value.dispatchPricing)rate.dispatch_salary??=salaryForm(null,rate.amount)
    return {...rate,quantity:1,salary_candidate_ids:[person.id],salary_group:false,
      taxPrices:{...rate.taxPrices,totalInclTax:undefined,totalExclTax:undefined}}
  })
  if(!assigned.value.some(p=>p.id===selectedPerson.value))selectedPerson.value=assigned.value[0].id
},{immediate:true})
const salaryTitle=index=>'薪资类型'+(model.value.rates.length>1?index+1:'')
const salaryPeople=price=>salaryCandidates.value.filter(person=>(price.salary_candidate_ids||[]).includes(person.id))
function regroupSalaries(){if(salaryCandidates.value.length)model.value.rates=candidateSalaryGroups(model.value,salaryCandidates.value)}
function changePersonPeriod(id,period){model.value.rates=model.value.rates.flatMap(row=>{if(!(row.salary_candidate_ids||[]).includes(id))return [row];return [{...row,salary_candidate_ids:row.salary_candidate_ids.filter(uid=>uid!==id)},{...row,salary_period:period,salary_candidate_ids:[id]}]});regroupSalaries()}
const salaryFocusPeriod=ref('monthly')
function openSalaryTable(period,person=null){
  salaryCandidateId.value=person?.id||''
  salaryFocusPeriod.value=period||'monthly'
  salaryDialog.value=true
}
async function reloadSalaries(){const id=props.project.id;try{const current=await api.get(`/business-finance/recruitment/project/${id}`);if(props.project.id!==id)return;salaryCandidates.value=current.candidate_salaries||[];regroupSalaries()}catch(error){ElMessage.error(error.detail||'薪资刷新失败，请重新打开价格与付款窗口')}}
const activeTab=ref('order')
watch(()=>props.project,()=>activeTab.value='order')
const effectiveMode=computed(()=>props.project.billed_by_parent?props.project.effective_settlement_mode:model.value.settlement.payment_method)
const grouped=computed(()=>['monthly','sub_client','special'].includes(effectiveMode.value))
const paymentState=ref({dirty:false,busy:false})
function setPaymentState(value){paymentState.value=value;emit('payment-state',value)}
async function leaveTab(){if(paymentState.value.busy)return false;if(paymentState.value.dirty){try{await ElMessageBox.confirm('当前付款尚未保存，是否放弃并切换？','付款尚未保存',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})}catch{return false}}return true}
const recruitment=computed(()=>props.module==='recruitment')
const units=['个','条','份','页','字','次','人','秒','分钟','小时','天','月','周','项','其他']
const {formatFinanceAmount,formatFinanceUnitPrice}=financeFormatter(()=>props.project.client_id)
const modeHints={individual:'每个项目单独结算。',monthly:'同客户、同月份项目合并制作对账单。',sub_client:'按当前子客户合并制作对账单。',special:'对账单保留独立设置，单内调整不回写项目收费。'}
watch(()=>[model.value,model.value.salary_pricing,model.value.settlement.pricing_mode],()=>{if(!recruitment.value||model.value.settlement.pricing_mode==='fixed')return;if(model.value.salary_pricing){initializeSalaryGroups(model.value);regroupSalaries()}if(!model.value.rates.length&&(!model.value.salary_pricing||!salaryCandidates.value.length))addRate()},{immediate:true})
const taxBases=computed(()=>[{key:'excl',value:'excl_tax',label:'不含税'},{key:'incl',value:'incl_tax',label:'含税'},...(model.value.settlement.tax_basis==='legacy'?[{key:'legacy',value:'legacy',label:'税口径未确认'}]:[])])
const amountCurrencies=computed(()=>[...new Set([...(model.value.rates||[]).map(row=>row.currency),...additionalFeeLines(model.value.additional_fees,{counts:model.value.workload_counts,rates:model.value.rates}).map(row=>row.currency),...(model.value.settlement_adjustments||[]).map(row=>row.currency),...(props.aggregateChildren||[]).flatMap(row=>row.amount_currencies||[]),...(model.value.settlement.pricing_mode==='fixed'?['CNY']:[])])])
const amounts=(basis,adjust=true)=>businessAmounts(model.value,basis,props.aggregating&&model.value.settlement.pricing_mode!=='fixed'?props.aggregateChildren:null,adjust&&!dispatchActive.value)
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
const scopeKey=row=>JSON.stringify([row.project_type||'',row.source_language_id||'',row.target_language_id||''])
function bindScope(price,key){const scope=props.project.pricing_scope_choices.find(item=>scopeKey(item)===key);if(scope)Object.assign(price,{project_type:scope.project_type,source_language_id:scope.source_language_id,target_language_id:scope.target_language_id,direction:scope.label})}
function addRate(){model.value.rates.push({direction:recruitment.value?(props.project.position_title||'招聘服务费'):'收费明细',currency:'CNY',amount:undefined,quantity:recruitment.value?(props.project.headcount_min??props.project.headcount_max??undefined):undefined,unit:recruitment.value?'人':props.module==='development'?'项':'个',taxPrices:taxPriceForm(),...(!recruitment.value&&props.project.pricing_scope_choices?.length?{project_type:props.project.pricing_scope_choices[0].project_type,source_language_id:props.project.pricing_scope_choices[0].source_language_id,target_language_id:props.project.pricing_scope_choices[0].target_language_id,direction:props.project.pricing_scope_choices[0].label}:{}),...(recruitment.value&&model.value.salary_pricing?{salary_group:true,salary_period:model.value.salary_period||'monthly',salary_basis:undefined,salary_multiplier:model.value.salary_multiplier??undefined}:{})})}
</script>

<style scoped>
.recruitment-finance-tabs{min-width:0}.finance-order-config{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:12px;margin:16px 0}.finance-pricing-region{min-width:0;margin:0 0 16px;padding:16px;border:1px solid var(--el-border-color);border-radius:8px}.finance-order-config>.finance-pricing-region{margin:0;min-width:0}.finance-pricing-region h3{margin:0 0 12px;font-size:14px}.finance-payment-methods{display:grid;gap:10px}.finance-payment-methods>div{display:grid}.finance-payment-methods small{padding-left:24px}.salary-fields,.customer-setting-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.document-actions{display:flex;gap:12px;flex-wrap:wrap;width:100%}.document-actions .el-button{margin:0}.region-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px}.region-heading h3{margin:0}.billing-mode{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.finance-help,small{color:var(--el-text-color-secondary);font-size:12px;line-height:1.6}.finance-help{margin:0 0 14px}.recruitment-rate{padding:14px 0;border-bottom:1px solid var(--el-border-color-lighter)}.rate-fields{display:grid;grid-template-columns:minmax(180px,2fr) repeat(3,minmax(100px,1fr));gap:14px}.rate-actions{display:flex;justify-content:flex-end}.legacy-unit{max-width:320px}.finance-settlement-section{padding-top:20px}.finance-settlement-row{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:24px}.currency-totals,.finance-notes-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.finance-notes-grid>small{grid-column:1/-1}.currency-totals+.currency-totals{margin-top:16px}.tax-total{min-width:0}.tax-total h4{display:inline-block;margin:0 0 12px;padding:5px 0;font-size:14px;font-weight:500}.tax-total h4 small{margin-left:6px}.tax-total h4.total-filled{padding:5px 8px;border-radius:4px;background:#111;color:#fff;font-weight:600}.tax-total h4.total-filled small{color:inherit}.total-inputs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.total-inputs :deep(.el-form-item__label){font-size:12px}.recruitment-finance-tabs :deep(.el-input-number),.recruitment-finance-tabs :deep(.el-select),.recruitment-finance-tabs :deep(.el-date-editor.el-input){width:100%}
@media(max-width:1100px){.finance-settlement-row{grid-template-columns:minmax(0,1fr)}}
@media(max-width:880px){.finance-order-config{grid-template-columns:minmax(0,1fr)}.finance-order-config>.finance-pricing-region:first-child{grid-row:auto}}
@media(max-width:650px){.finance-order-config,.salary-fields,.customer-setting-fields,.finance-notes-grid,.currency-totals{grid-template-columns:minmax(0,1fr)}.rate-fields{grid-template-columns:repeat(2,minmax(0,1fr))}.rate-fields>.el-form-item:first-child{grid-column:1/-1}.finance-pricing-region{padding:12px}.region-heading{align-items:flex-start}}
</style>

<style scoped>.recruitment-rate>h4{margin:0 0 14px;font-size:13px;font-weight:500}.reference-sync-warning{color:var(--el-color-danger);font-size:13px;line-height:1.6}</style>

<style scoped>.salary-combination{border:1px solid var(--el-border-color-light);border-radius:8px;padding:14px;margin:12px 0}.salary-combination h4{margin:0 0 12px;font-weight:700}.add-salary-combination{font-weight:700;margin:8px 0}.salary-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}@media(max-width:600px){.salary-fields{grid-template-columns:minmax(0,1fr)}}</style>

<style scoped>.dispatch-summary{display:grid;gap:8px;padding:12px;background:var(--el-fill-color-light);margin:12px 0}.dispatch-summary h4{margin:0}.salary-follow-up{margin-left:16px}.salary-group-heading{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}.salary-group-heading h4{margin:0}.salary-person{display:flex;align-items:center;gap:6px}.salary-person .el-select{width:88px}.salary-person .el-button{margin:0}
.finance-pricing-controls{min-width:0;margin-top:20px;padding-top:16px;border-top:1px solid var(--el-border-color-lighter)}
</style>
