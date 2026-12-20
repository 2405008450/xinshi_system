<template>
  <div class="finance-billing-filters">
    <slot name="keyword" />
    <el-form-item label="账单月份"><el-date-picker :model-value="month" type="month" value-format="YYYY-MM" placeholder="全部月份" clearable @update:model-value="changeMonth" /></el-form-item>
    <el-form-item><el-checkbox v-model="showPeriod" @change="togglePeriod">显示账期</el-checkbox></el-form-item>
    <el-form-item v-if="showPeriod" label="账期">
      <slot><el-select :model-value="period ?? 'all'" aria-label="账期" style="width:160px" @change="changePeriod"><el-option value="all" label="全部期次" /><el-option value="unassigned" label="未分账期" /><el-option v-for="number in periods" :key="number" :value="number" :label="`第${number}期`" /></el-select></slot>
    </el-form-item>
  </div>
</template>
<script setup>
import {ref} from 'vue'
const props=defineProps({month:String,period:[Number,String],periods:{type:Array,default:()=>[]}})
const emit=defineEmits(['update:month','update:period','change'])
const showPeriod=ref(false)
function togglePeriod(visible){if(!visible){emit('update:period',undefined);emit('change')}}
function changePeriod(value){emit('update:period',value==='all'?undefined:value);emit('change')}
function changeMonth(value){if(value!==props.month)emit('update:period',undefined);emit('update:month',value||'');emit('change')}
</script>
<style scoped>.finance-billing-filters{display:flex;flex-wrap:wrap;gap:0 8px;max-width:100%}.finance-billing-filters :deep(.el-date-editor){max-width:100%;width:210px}</style>
