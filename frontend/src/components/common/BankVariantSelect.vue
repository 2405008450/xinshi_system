<template>
  <el-select :model-value="model" :disabled="disabled" clearable
    aria-label="银行流水版本" placeholder="请选择银行流水版本"
    @update:model-value="value => model = value || null">
    <el-option v-for="name in bankVariants" :key="name" :value="name" :label="name" />
  </el-select>
</template>

<script setup>
import { bankVariants } from '@/utils/translationCertificate'
defineProps({ disabled: Boolean })
const model = defineModel({ type: String, default: null })
</script>
