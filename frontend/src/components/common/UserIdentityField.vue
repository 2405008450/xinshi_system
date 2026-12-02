<template><div><el-checkbox v-model="enabled">管培生</el-checkbox><CollapsibleHint><p class="identity-hint">独立人员身份，不改变现有角色与权限。管培生免扣20分钟晚餐时间，请假仍按全部班次内时段计算。</p></CollapsibleHint></div></template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
const enabled=defineModel({type:Boolean,default:false})</script>
<style scoped>.identity-hint{font-size:12px;color:#64748b;line-height:1.7;margin:4px 0}</style>
