<template>
  <el-radio-group v-model="scope" aria-label="客户经理范围" data-auto-draft="off" class="statement-manager-choices">
    <el-radio value="self">本人（{{ selfName }}）</el-radio>
    <el-radio value="all">不指定人（全部订单）</el-radio>
    <el-radio value="name">指定客户经理</el-radio>
  </el-radio-group>
  <FinanceManagerBasisSelect v-model="basis" />
  <CustomerDepartmentManagerSelect v-if="scope==='name'" v-model="ids"
    :scope-key="scopeKey" data-auto-draft="off" @options="emit('options', $event)" />
</template>

<script setup>
import FinanceManagerBasisSelect from './FinanceManagerBasisSelect.vue'
import CustomerDepartmentManagerSelect from './CustomerDepartmentManagerSelect.vue'

defineProps({ selfName: String, scopeKey: { type: String, required: true } })
const emit = defineEmits(['options'])
const scope = defineModel('scope', { type: String, required: true })
const basis = defineModel('basis', { type: String, required: true })
const ids = defineModel('ids', { type: Array, required: true })
</script>

<style scoped>
.statement-manager-choices {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  flex-wrap: nowrap;
  margin-bottom: 12px;
}
.statement-manager-choices .el-radio {
  margin-right: 0;
  max-width: 100%;
  min-height: 32px;
  height: auto;
  white-space: normal;
}
.statement-manager-choices :deep(.el-radio__label) {
  white-space: normal;
  overflow-wrap: anywhere;
  line-height: 1.6;
}
</style>
