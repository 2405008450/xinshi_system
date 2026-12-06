<template><div class="finance-notes-list"><div class="finance-notes-items"><section v-for="(row,index) in visibleRows" :key="row.id||row.orderNo||row.order_no||index"><strong>{{row.orderNo||row.order_no||row.projectName||row.project_name}}</strong><FinanceNoteCell :row="row" :module="module" /></section></div><el-button v-if="rows.length>1" link type="primary" :aria-expanded="expanded" @click="expanded=!expanded">{{expanded?'收起其他订单':'展开其余 '+(rows.length-1)+' 个订单'}}</el-button><span v-if="!rows.length">-</span></div></template>
<script setup>
import {computed,ref,watch} from 'vue'
import FinanceNoteCell from './FinanceNoteCell.vue'
const props=defineProps({rows:{type:Array,default:()=>[]},module:{type:String,required:true}})
const expanded=ref(false)
const visibleRows=computed(()=>expanded.value?props.rows:props.rows.slice(0,1))
watch(()=>props.module+'|'+props.rows.map((row,index)=>row.id||row.orderNo||row.order_no||index).join('|'),()=>{expanded.value=false})
</script>
<style scoped>.finance-notes-list{min-width:0}.finance-notes-items>section+section{border-top:1px solid var(--el-border-color-lighter);margin-top:8px;padding-top:8px}.finance-notes-list strong{display:block;font-size:12px;margin-bottom:4px}.finance-notes-items{max-height:260px;overflow:auto}.finance-notes-list>.el-button{margin-top:6px;white-space:normal;height:auto;text-align:left}</style>
