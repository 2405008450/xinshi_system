<template>
 <div class="finance-manager-basis">
  <el-radio-group v-model="basis" aria-label="经理筛选口径" data-auto-draft="off">
   <el-radio value="customer">仅客户主负责人</el-radio>
   <el-radio value="project">仅项目登记经理</el-radio>
   <el-radio value="either">客户主负责人或项目登记经理</el-radio>
  </el-radio-group>
  <p>客户经理默认为客户主负责人。仅客户主负责人：包含其他经理登记的该客户项目；仅项目登记经理：按订单登记归属筛选；选择“或”时任一身份匹配即可，同一项目不会重复显示。不指定人时显示全部订单。</p>
 </div>
</template>
<script setup>const basis=defineModel({type:String,default:'customer'})</script>
<style scoped>.finance-manager-basis .el-radio-group{display:flex;flex-direction:column;align-items:flex-start;max-width:100%}.finance-manager-basis .el-radio{margin-right:0;max-width:100%;height:auto;min-height:32px;white-space:normal}.finance-manager-basis :deep(.el-radio__label){white-space:normal;line-height:1.6}.finance-manager-basis p{font-size:13px;line-height:1.7;color:var(--el-text-color-secondary);margin:8px 0 12px}</style>
