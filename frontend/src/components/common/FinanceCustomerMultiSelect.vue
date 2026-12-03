<template>
  <el-select :model-value="modelValue" multiple filterable clearable collapse-tags collapse-tags-tooltip :multiple-limit="100" :loading="loading" :placeholder="placeholder" :aria-label="placeholder" style="width:100%;min-width:200px" @update:model-value="$emit('update:modelValue',$event)" @change="$emit('change',$event)">
    <el-option v-for="option in options" :key="option.id" :value="option.id" :label="customerOptionLabel(option)" />
  </el-select>
</template>
<script setup>
import {customerOptionLabel} from '@/utils/financeCustomerOptions'
defineProps({modelValue:{type:Array,default:()=>[]},options:{type:Array,default:()=>[]},loading:Boolean,placeholder:{type:String,default:'选择当前筛选结果中的客户（可多选）'}})
defineEmits(['update:modelValue','change'])
</script>
