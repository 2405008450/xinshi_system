<template>
  <DraggableFormDialog :model-value="modelValue" :title="bill ? '编辑账单' : '新增账单'" width="min(560px, calc(100vw - 32px))" append-to-body help-scope="none" @update:model-value="$emit('update:modelValue', $event)">
    <div v-if="account" class="bill-head"><b>{{ account.plan_name }}</b><span>{{ account.provider }} · {{ account.account }}</span></div>
    <AppForm ref="formRef" :model="form" :rules="rules" label-position="top">
      <div class="bill-row">
        <el-form-item label="账单月份" prop="month"><el-date-picker v-model="form.month" type="month" value-format="YYYY-MM" format="YYYY 年 MM 月" :clearable="false" /></el-form-item>
        <el-form-item label="扣费日期" prop="bill_date"><el-date-picker v-model="form.bill_date" type="date" value-format="YYYY-MM-DD" placeholder="可不填" /></el-form-item>
        <el-form-item label="类型" prop="kind"><el-select v-model="form.kind"><el-option v-for="k in store.options.bill_kinds" :key="k" :value="k" :label="k" /></el-select></el-form-item>
        <el-form-item label="状态" prop="status"><el-radio-group v-model="form.status"><el-radio-button value="已付">已付</el-radio-button><el-radio-button value="未结">未结</el-radio-button></el-radio-group></el-form-item>
        <el-form-item label="本笔对应套餐" prop="plan_name"><el-select v-model="form.plan_name" filterable allow-create default-first-option placeholder="当时的套餐名称"><el-option v-for="p in planOptions" :key="p" :value="p" :label="p" /></el-select></el-form-item>
        <el-form-item label="账单 / 发票号" prop="invoice_no"><el-input v-model="form.invoice_no" maxlength="100" placeholder="如 XPOKBCOR-0015" /></el-form-item>
        <el-form-item label="金额" prop="amount"><el-input-number v-model="form.amount" :min="0" :precision="2" controls-position="right" /></el-form-item>
        <el-form-item label="币种" prop="currency"><el-select v-model="form.currency"><el-option v-for="c in store.options.currencies" :key="c" :value="c" :label="c" /></el-select></el-form-item>
      </div>
      <el-form-item label="备注" prop="note"><el-input v-model="form.note" maxlength="255" placeholder="如 按量计费明细、首月优惠、汇率差" /></el-form-item>
      <p v-if="form.kind === '退款'" class="bill-tip">退款金额填正数，统计时会自动从合计中扣除。</p>
    </AppForm>
    <template #footer>
      <div class="bill-foot">
        <el-button v-if="bill" type="danger" link @click="remove">删除账单</el-button>
        <span class="grow"></span>
        <el-button @click="$emit('update:modelValue', false)">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </div>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'

const props = defineProps({ modelValue: Boolean, store: { type: Object, required: true }, account: Object, bill: Object, month: String, plans: { type: Array, default: () => [] } })
const emit = defineEmits(['update:modelValue', 'saved', 'removed'])
const formRef = ref()
const saving = ref(false)
const form = reactive({})
const rules = { month: [{ required: true, message: '请选择月份', trigger: 'change' }], amount: [{ required: true, message: '请填写金额', trigger: 'change' }] }
const planOptions = computed(() => [...new Set([props.account?.plan_name, ...props.plans].filter(Boolean))])

watch(() => props.modelValue, open => {
  if (!open) return
  const a = props.account || {}
  Object.assign(form, props.bill
    ? { ...props.bill }
    : { month: props.month, bill_date: null, kind: '订阅', status: '已付', plan_name: a.plan_name || '', invoice_no: '', amount: a.monthly_fee, currency: a.currency || 'USD', note: '' })
  formRef.value?.clearValidate?.()
}, { immediate: true })

async function submit() {
  try { await formRef.value.validate() } catch { return }
  saving.value = true
  try {
    const { month, bill_date, kind, status, plan_name, invoice_no, amount, currency, note } = form
    const saved = await props.store.saveBill(props.account.id, { month, bill_date, kind, status, plan_name, invoice_no, amount, currency, note }, props.bill?.id)
    emit('saved', saved)
    emit('update:modelValue', false)
    ElMessage.success('账单已保存')
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { saving.value = false }
}
async function remove() {
  try { await ElMessageBox.confirm('删除后不可恢复，是否继续？', '删除账单', { type: 'warning', confirmButtonText: '删除' }) } catch { return }
  try { const bill = props.bill; await props.store.removeBill(bill.id); emit('update:modelValue', false); emit('removed', bill); ElMessage.success('已删除') } catch { ElMessage.error('删除失败') }
}
</script>

<style scoped>
.bill-head { display: flex; flex-direction: column; gap: 2px; margin-bottom: 12px; padding: 10px 12px; border-radius: 10px; background: #f6f7fb; }
.bill-head span { font-size: 12px; color: #64748b; }
.bill-row { display: grid; gap: 0 16px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.bill-row :deep(.el-select), .bill-row :deep(.el-input-number), .bill-row :deep(.el-date-editor) { width: 100%; }
.bill-tip { margin: 0; font-size: 12px; color: #b45309; }
.bill-foot { display: flex; align-items: center; gap: 8px; }
.grow { flex: 1; }
@media (max-width: 560px) { .bill-row { grid-template-columns: minmax(0, 1fr); } }
</style>
