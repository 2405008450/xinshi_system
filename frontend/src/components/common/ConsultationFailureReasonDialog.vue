<template>
  <DraggableFormDialog :model-value="modelValue" title="填写未成交原因" width="min(620px, calc(100vw - 32px))" top="8vh" append-to-body destroy-on-close class="consultation-failure-dialog" @update:model-value="value => emit('update:modelValue', value)" @close="emit('cancel')">
    <AppForm ref="formRef" :model="form" :rules="rules" :disabled="saving" label-width="100px">
      <el-form-item label="未成交原因" prop="reason">
        <el-select v-model="form.reason" filterable :allow-create="canAdd" :loading="loading" default-first-option placeholder="选择原因，或输入自定义原因" style="width:100%" @visible-change="value=>value&&load(true)">
          <el-option v-for="item in options" :key="item" :label="item" :value="item" />
        </el-select>
      </el-form-item>
      <el-form-item :label="requiresDetails ? '具体原因/理由' : '补充说明'" prop="details">
        <el-input v-model="form.details" type="textarea" :rows="4" maxlength="5000" show-word-limit :placeholder="requiresDetails ? '请填写具体原因或理由（必填）' : '可补充未成交情况'" />
      </el-form-item>
    </AppForm>
    <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button link @click="load(true)">重试</el-button></el-alert>
    <DraggableFormDialog v-model="managerVisible" title="未成交原因选项管理" width="min(1050px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close><BusinessOptionManager kind="consultation_failure_reason" title="未成交原因选项" /><template #footer><el-button @click="managerVisible=false">关闭</el-button></template></DraggableFormDialog>
    <template #footer><el-button v-if="canManage" :disabled="saving" @click="managerVisible=true">管理原因选项</el-button><el-button :disabled="saving" @click="emit('update:modelValue', false)">取消</el-button><el-button type="primary" :loading="saving" @click="confirm">确定</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import AppForm from './AppForm.vue'
import BusinessOptionManager from './BusinessOptionManager.vue'
import {useBusinessOptions} from '@/composables/useBusinessOptions'
const props = defineProps({ modelValue: Boolean, initialValue: { type: Object, default: null } })
const emit = defineEmits(['update:modelValue', 'confirm', 'cancel'])
const {items,loading,error,canAdd,canManage,load,add}=useBusinessOptions('consultation_failure_reason')
const managerVisible=ref(false)
const required = new Set(['无法满足客户要求', '自动放弃', '对信实不满意', '自定义添加'])
const form = reactive({ reason: '', details: '' }), formRef = ref(),saving=ref(false)
const options = computed(() => [...new Set([...items.value.map(row=>row.name), ...(props.initialValue?.reason ? [props.initialValue.reason] : [])])])
const requiresDetails = computed(() => required.has(form.reason))
const rules = computed(() => ({
  reason: [{ required: true, whitespace: true, message: '请选择或填写未成交原因', trigger: 'change' }, { max: 100, message: '原因名称不能超过100字', trigger: 'change' }],
  details: [{ required: requiresDetails.value, whitespace: true, message: '请补充具体原因或理由', trigger: ['blur', 'change'] }],
}))
watch(() => props.modelValue, async value => {
  if (!value) return
  form.reason = props.initialValue?.reason || ''; form.details = props.initialValue?.details || ''
  void load(true)
  await nextTick(); formRef.value?.clearValidate()
})
async function confirm() {
  if (saving.value||!await formRef.value.validate().catch(() => false)) return
  const value = { reason: form.reason.trim(), details: form.details.trim() }
  saving.value=true
  try{if(!items.value.some(row=>row.name===value.reason)&&value.reason!==props.initialValue?.reason)value.reason=(await add(value.reason)).name
   emit('confirm', value); emit('update:modelValue', false)
  }catch(e){error.value=e.detail||e.message||'原因选项保存失败，内容已保留'}finally{saving.value=false}
}
</script>
<style>
.consultation-failure-dialog { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; }
.consultation-failure-dialog .el-dialog__header, .consultation-failure-dialog .el-dialog__footer { flex-shrink: 0; }
.consultation-failure-dialog .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
.consultation-failure-dialog .el-dialog__footer { border-top: 1px solid var(--el-border-color-lighter); background: var(--el-fill-color-extra-light); }
</style>
