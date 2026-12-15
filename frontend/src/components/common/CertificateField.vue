<template>
  <div class="certificate-field">
    <el-select :model-value="model?.category" :disabled="disabled" filterable :clearable="clearable"
      aria-label="文件类型二级" placeholder="请选择证件类型"
      @update:model-value="category => model = certificateSelection({ category, variant: model?.variant })">
      <el-option v-for="name in certificateTypes" :key="name" :label="name" :value="name" />
    </el-select>
    <BankVariantSelect v-if="model?.category === '银行流水'" :model-value="model.variant"
      :disabled="disabled" class="bank-variant" @update:model-value="variant => model = certificateSelection({ ...model, variant })" />
    <strong v-if="model?.review">需人工核实</strong>
    <el-button v-if="model?.review && !disabled" type="primary" link size="small"
      @click="model=certificateSelection({...model, review:false})">已核实</el-button>
  </div>
</template>
<script setup>
import { certificateTypes, certificateSelection } from '@/utils/translationCertificate'
import BankVariantSelect from './BankVariantSelect.vue'
defineProps({ disabled:Boolean, clearable:{type:Boolean,default:true} })
const model = defineModel({ type:Object, default:null })
</script>
<style scoped>
.certificate-field{min-width:168px;max-width:290px}
.bank-variant{margin-top:6px}
strong{color:#c62828;font-size:13px}
</style>
