<template><div class="finance-notes-list"><section v-for="(row,index) in rows" :key="row.id||row.orderNo||row.order_no||index"><strong v-if="rows.length>1">{{row.orderNo||row.order_no||row.projectName||row.project_name}}</strong><FinanceNoteCell :row="row" :module="module" /></section><span v-if="!rows.length">-</span></div></template>
<script setup>
import FinanceNoteCell from './FinanceNoteCell.vue'
defineProps({rows:{type:Array,default:()=>[]},module:{type:String,required:true}})
</script>
<style scoped>.finance-notes-list{max-height:260px;overflow:auto;min-width:0}.finance-notes-list>section+section{border-top:1px solid var(--el-border-color-lighter);margin-top:8px;padding-top:8px}.finance-notes-list strong{display:block;font-size:12px;margin-bottom:4px}</style>
