<template>
  <el-form-item label="对账单／开票主体">
    <el-select v-model="subject" :disabled="disabled" placeholder="选择公司主体" style="width:100%">
      <el-option v-for="(label,key) in invoiceSubjectLabels" :key="key" :value="key" :label="label" />
    </el-select>
    <small>{{special?'特殊结算保留独立设置。':`${autoSave?'选择':'保存'}后同步对应客户或子客户的普通对账单、发票及财务表单。`}}</small>
  </el-form-item>
</template>
<script setup>
import {invoiceSubjectLabels} from '@/api/invoiceParties'
const subject=defineModel({type:String,default:''})
defineProps({special:Boolean,disabled:Boolean,autoSave:Boolean})
</script>
<style scoped>small{display:block;color:var(--el-text-color-secondary);line-height:1.5;margin-top:4px}</style>
