<template>
  <el-select :model-value="modelValue ?? 'unset'" @change="value => emit('change', value === 'unset' ? null : value)">
    <template #label="{ label }">
      <span v-if="effectiveMode === 'mixed'" title="各子订单采用了不同的计费口径">混合口径</span>
      <span v-else-if="!modelValue && effectiveMode" :title="`未手动填写，实际按${billingTaxLabel(effectiveMode)}计费`">
        未填写<small> · {{billingTaxLabel(effectiveMode)}}</small>
      </span>
      <span v-else>{{ label }}</span>
    </template>
    <el-option label="未填写" value="unset" />
    <el-option label="不含税" value="excl_tax" />
    <el-option label="含税" value="incl_tax" />
  </el-select>
</template>

<script setup>
import {billingTaxLabel} from '@/utils/billingTaxMode'

defineProps({modelValue:String, effectiveMode:String})
const emit = defineEmits(['change'])
</script>
