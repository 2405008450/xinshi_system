<template>
  <div class="certificate-field">
    <el-select :model-value="model?.category" :disabled="disabled" filterable clearable
      aria-label="文件类型二级" placeholder="请选择证件类型"
      @update:model-value="value => model = value ? {category:value, review:false} : null">
      <el-option v-for="name in certificateTypes" :key="name" :label="name" :value="name" />
    </el-select>
    <strong v-if="model?.review">需人工核实</strong>
    <el-button v-if="model?.review && !disabled" type="primary" link size="small"
      @click="model={...model, review:false}">已核实</el-button>
  </div>
</template>
<script setup>
import { certificateTypes } from '@/utils/translationCertificate'
defineProps({ disabled:Boolean })
const model = defineModel({ type:Object, default:null })
</script>
<style scoped>
.certificate-field{min-width:168px;max-width:290px}
strong{color:#c62828;font-size:13px}
</style>
