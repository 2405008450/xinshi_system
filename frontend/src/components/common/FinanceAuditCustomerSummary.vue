<template>
  <el-table :data="visible" border max-height="240" @sort-change="sort=$event">
    <el-table-column v-for="column in columns" :key="column.key" :prop="column.key" sortable="custom" :min-width="column.key==='name'?200:150">
      <template #header><ConfiguredColumnHeaderFilter v-model="filters[column.key]" :definition="{key:column.key,label:column.label,type:'text'}"/></template>
      <template #default="{row}">{{value(row,column.key)||'—'}}</template>
    </el-table-column>
  </el-table>
</template>
<script setup>
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
import {computed,reactive,ref} from 'vue'
import {matchesSearchFields} from '@/utils/searchMatching'
import ConfiguredColumnHeaderFilter from './ConfiguredColumnHeaderFilter.vue'
const props=defineProps({module:[String,Array],rows:{type:Array,default:()=>[]}})
const filters=reactive({}),sort=ref({})
const columns=[{key:'name',label:'客户'},{key:'projectCount',label:'项目数'},{key:'invoiceTotals',label:'需开票金额'}]
const value=(row,key)=>key==='invoiceTotals'?formatFinanceMoney(row.invoiceTotals,props.module,'—',row):row[key]
const visible=computed(()=>{const rows=props.rows.filter(row=>Object.entries(filters).every(([key,filter])=>filter?.op==='is_empty'?!String(value(row,key)??'').trim():matchesSearchFields([String(value(row,key)??'')],String(filter??''))));if(sort.value.prop&&sort.value.order)rows.sort((a,b)=>String(value(a,sort.value.prop)??'').localeCompare(String(value(b,sort.value.prop)??''),'zh-CN',{numeric:true})*(sort.value.order==='descending'?-1:1));return rows})
</script>
