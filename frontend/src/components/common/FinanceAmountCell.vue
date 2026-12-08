<template>
 <div class="finance-unified-amount">
  <el-select v-model="basis" size="small" aria-label="总价展示口径" style="width:100%"><el-option label="不含税总价" value="excl"/><el-option label="含税总价" value="incl"/></el-select>
  <slot :basis="basis" :field="basis==='incl'?'totals_incl_tax':'totals_excl_tax'" :camel-field="basis==='incl'?'totalInclTax':'totalPrice'">
   <ReadonlyField :model-value="money(basis==='incl'?incl:excl)" source="auto" />
  </slot>
  <slot name="project" :basis="basis"><strong class="finance-project-amount">项目金额：{{money(project)}}</strong></slot>
 </div>
</template>
<script setup>
import {ref} from 'vue'
import ReadonlyField from './ReadonlyField.vue'
defineProps({excl:[Object,String,Number],incl:[Object,String,Number],project:[Object,String,Number]})
const basis=defineModel('basis',{type:String,default:'excl'})
function money(value){if(value==null||value==='')return '待计算';if(typeof value!=='object')return String(value);return Object.entries(value).filter(([,v])=>v!=null&&v!=='').map(([c,v])=>c+' '+Number(v).toFixed(2)).join('；')||'待计算'}
</script>
<style scoped>.finance-unified-amount{display:grid;gap:8px;min-width:0}.finance-project-amount{font-size:12px;line-height:1.6;overflow-wrap:anywhere}</style>
