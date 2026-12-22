<template>
  <FinanceSettingsDisclosure
    class="settlement-payment-plan" :class="{ 'is-stale': balance.stale }"
    :title="sectionPrefix + '付款计划' + (balance.stale ? ' · 请核对分期金额' : '')"
    :reset-key="resetKey"
  >
    <el-form-item ref="modeField" label="付款计划" :prop="prefix" :rules="planRules" class="plan-mode">
      <el-radio-group :model-value="plan?.mode" :disabled="disabled || !balance.target"
        :validate-event="false" @update:model-value="selectMode">
        <el-radio value="once">一次性付款</el-radio>
        <el-radio value="installments">分期付款</el-radio>
      </el-radio-group>
      <el-button v-if="plan" link type="primary" :disabled="disabled" @click="selectMode(null)">清除计划</el-button>
    </el-form-item>
    <p v-if="!balance.target" class="plan-tip">
      {{ totals?.length > 1 ? '多币种结算暂不能设置付款计划。' : '请先填写结算单元的应收金额。' }}
    </p>
    <template v-if="plan">
      <el-alert v-if="balance.stale" type="warning" :closable="false" show-icon
        :title="'原分期计划为 ' + showMoney(plan.total, plan.currency) + '，请按当前应收调整各期金额。调整前不会按此计划自动入账。'" />
      <el-form-item :label="plan.mode === 'once' ? '一次性付款金额' : '结算单元应收总额'">
        <ReadonlyField source="auto" :model-value="balance.target && showMoney(balance.target.total, balance.target.currency)"
          placeholder="待确定应收总额" class="plan-total" />
      </el-form-item>
      <PaymentPeriodFields v-if="plan.mode === 'once'" allow-pending :disabled="!canEdit"
        :path="prefix + '.items.0.timing'" :value="plan.items[0].timing ?? {}" @change="changeTiming(0,$event)" />
      <template v-if="plan.mode === 'installments'">
        <div class="plan-stages">
          <div v-for="(item, index) in plan.items" :key="item.stage + ':' + index + ':' + plan.items.length"
            data-dialog-field-search-group :data-dialog-field-search-group-title="stageLabel(item,index)">
          <el-form-item :label="stageLabel(item, index)" :prop="prefix + '.items.' + index + '.amount'" :rules="amountRules(index)">
            <FinanceNumberInput :model-value="item.amount === '' ? null : Number(item.amount)"
              :module="module" :client-id="clientId" :precision="2" :controls="false"
              :disabled="!canEdit" :aria-label="stageLabel(item, index)"
              @update:model-value="changeAmount(index, $event)" />
            <el-button v-if="item.stage === 'mid'" link type="danger" :disabled="!canEdit"
              :aria-label="'删除中期款' + index" @click="removeMid(index)">删除</el-button>
          </el-form-item>
          <PaymentPeriodFields allow-pending :disabled="!canEdit" :path="prefix + '.items.' + index + '.timing'"
            :value="item.timing ?? {}" @change="changeTiming(index,$event)" />
          </div>
        </div>
        <el-button :disabled="!canEdit || plan.items.length >= MAX_PLAN_ITEMS" @click="addMid">新增中期款</el-button>
        <div class="plan-balance" aria-live="polite">
          <span>分期合计 <strong>{{ showMoney(balance.sum, plan.currency) }}</strong></span>
          <template v-if="balance.difference !== null">
            <span v-if="balance.difference === '0.00' && !planError" class="balanced">与应收总额一致</span>
            <strong v-else-if="balance.difference !== '0.00'" class="difference">
              {{ balance.difference.startsWith('-') ? '超出' : '还差' }}
              {{ showMoney(balance.difference.replace('-', ''), plan.currency) }}
            </strong>
          </template>
        </div>
      </template>
      <p class="plan-tip">计划用于进账核对，实际收款请在付款情况中查看。</p>
    </template>
  </FinanceSettingsDisclosure>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import FinanceSettingsDisclosure from './FinanceSettingsDisclosure.vue'
import FinanceNumberInput from './FinanceNumberInput.vue'
import PaymentPeriodFields from './PaymentPeriodFields.vue'
import { validPaymentPeriod } from '@/utils/paymentTiming'
import ReadonlyField from './ReadonlyField.vue'
import { formatFinanceAmount } from '@/utils/financeAmountDisplay'
import {
  MAX_PLAN_ITEMS, createPaymentPlan, paymentPlanAmountError, paymentPlanBalance, paymentPlanError, planForSave,
} from '@/utils/settlementPaymentPlan'

const plan = defineModel({ type: Object, default: null })
const props = defineProps({
  totals: { type: Array, default: () => [] },
  sectionPrefix: { type: String, default: '' },
  resetKey: [String, Number, Boolean],
  prefix: { type: String, default: 'paymentConfirmation.paymentPlan' },
  module: { type: String, default: 'translation' },
  clientId: [String, Number],
  disabled: Boolean,
})
const modeField = ref()
const edited = ref(false)
const balance = computed(() => paymentPlanBalance(plan.value, props.totals))
const planError = computed(() => paymentPlanError(plan.value, props.totals, edited.value))
const canEdit = computed(() => !props.disabled && balance.value.target?.currency === plan.value?.currency)
const planRules = [{
  validator(_rule, _value, done) {
    const itemInvalid = plan.value?.items.some(item => paymentPlanAmountError(item.amount) ||
      (item.timing !== 'pending' && !validPaymentPeriod(item.timing)))
    done(!itemInvalid && planError.value ? new Error(planError.value) : undefined)
  },
}]
function amountRules(index) {
  return [{
    required: true,
    trigger: 'blur',
    validator(_rule, _value, done) {
      const message = paymentPlanAmountError(plan.value?.items[index]?.amount)
      done(message ? new Error(message) : undefined)
    },
  }]
}
function showMoney(amount, currency) {
  const formatted = formatFinanceAmount(amount, props.module, null, '-', 'total', props.clientId)
  const precise = Number(formatted) === Number(amount) ? '' : '（精确金额 ' + amount + '）'
  return currency + ' ' + formatted + precise
}
function stageLabel(item, index) {
  const label = item.stage === 'deposit' ? '定金' : item.stage === 'final' ? '尾款' : '中期款' + index
  return label + '（' + plan.value.currency + '）'
}
function selectMode(mode) {
  edited.value = true
  plan.value = createPaymentPlan(mode, props.totals)
}
function updateItems(items) {
  if (!canEdit.value) return
  edited.value = true
  plan.value = { ...plan.value, ...balance.value.target, items }
}
function changeAmount(index, amount) {
  const next = amount == null ? '' : amount.toFixed(2)
  updateItems(plan.value.items.map((item, i) => i === index ? { ...item, amount: next } : item))
}
function changeTiming(index, timing) {
  updateItems(plan.value.items.map((item, i) => i === index ? { ...item, timing } : item))
}
function addMid() {
  const items = [...plan.value.items]
  if (items.length >= MAX_PLAN_ITEMS) return
  items.splice(-1, 0, { stage: 'mid', amount: '', timing: {} })
  updateItems(items)
}
function removeMid(index) {
  updateItems(plan.value.items.filter((_, i) => i !== index))
}
watch(() => props.resetKey, () => { edited.value = false }, { flush: 'sync' })
watch(planError, () => modeField.value?.clearValidate())
// 切换项目、异步收到应收或重新计价时同步一次性金额，分期原计划留待人工调整。
watch([plan, () => balance.value.target], ([current, target]) => {
  if (!current || !target || props.disabled) return
  if (current.mode === 'once') {
    if (current.currency !== target.currency || current.total !== target.total || current.items[0]?.amount !== target.total)
      plan.value = planForSave(current, props.totals)
  } else if (edited.value && current.currency === target.currency && current.total !== target.total) {
    updateItems(current.items)
  }
}, { immediate: true })
</script>

<style scoped>
.settlement-payment-plan { margin: 16px 0; padding: 16px; border: 1px solid var(--el-border-color); border-radius: 8px; min-width: 0 }
.plan-mode :deep(.el-form-item__content), .plan-stages :deep(.el-form-item__content) { column-gap: 12px }
.plan-total { max-width: 340px }
.plan-stages > div { border-top: 1px solid var(--el-border-color-lighter); padding-top: 14px }
.plan-stages :deep(.el-input-number) { flex: 1; min-width: 0; max-width: 340px }
.plan-balance { display: flex; flex-wrap: wrap; gap: 4px 20px; margin-top: 12px; font-variant-numeric: tabular-nums }
.balanced { color: var(--el-color-success) }
.difference, .is-stale :deep(summary) { color: var(--el-color-danger) }
.plan-tip { margin: 8px 0 0; font-size: 12px; color: var(--el-text-color-secondary) }
.el-alert { margin-bottom: 12px }
@media (max-width: 650px) { .settlement-payment-plan { padding: 12px } }
</style>
