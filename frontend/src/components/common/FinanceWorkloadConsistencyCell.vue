<template>
  <div class="workload-match-results"><el-popover v-for="group in groups" :key="group.key" trigger="click" placement="left" :width="760" :title="group.label" popper-class="finance-workload-issues">
    <template #reference><el-button link :type="group.match==='none'?'danger':'warning'">{{group.label}}（{{group.count}} 个子订单）</el-button></template>
    <div class="workload-issues-body"><section v-for="issue in group.issues" :key="issue.parentId+issue.kind"><p>{{issue.parentOrderNo}}：{{issue.reason}}</p><el-table :data="issue.orders" border size="small"><el-table-column label="子订单号" min-width="170"><template #default="{row:item}">{{item.row.order_no}}</template></el-table-column><el-table-column label="项目名称" min-width="180"><template #default="{row:item}">{{item.row.project_name}}</template></el-table-column><el-table-column prop="unitLabel" label="选用单位" min-width="150"/><el-table-column prop="statisticsLabel" label="统计口径" min-width="190"/><el-table-column label="操作" width="150"><template #default="{row:item}"><FinanceProcessWorkloadEditor v-if="module==='translation'&&issue.kind==='statistics'" :row="item.row" label="修改统计口径"/><el-button v-else link type="primary" @click="emit('price',item.row)">修改</el-button></template></el-table-column></el-table></section></div>
  </el-popover></div>
</template>
<script setup>
import {computed} from 'vue'
import FinanceProcessWorkloadEditor from './FinanceProcessWorkloadEditor.vue'
const props=defineProps({row:{type:Object,required:true},module:{type:String,default:'translation'}})
const emit=defineEmits(['price'])
const groups=computed(()=>['units','statistics'].flatMap(kind=>['none','partial'].map(match=>{
  const issues=(props.row.workloadIssues||[]).filter(issue=>issue.kind===kind&&issue.match===match)
  return {key:kind+match,match,issues,label:(kind==='units'?'选用单位':'统计口径')+' · '+(match==='none'?'完全不符':'部分相符'),count:new Set(issues.flatMap(issue=>issue.orders.map(item=>item.row.id))).size}
})).filter(group=>group.issues.length))
</script>
<style scoped>.workload-match-results{display:flex;flex-direction:column;align-items:flex-start;gap:6px;margin-top:6px}.workload-match-results .el-button{white-space:normal;line-height:1.6;height:auto;text-align:left}.workload-issues-body{max-height:560px;overflow:auto}.workload-issues-body section+section{margin-top:14px}.workload-issues-body :deep(.cell){white-space:normal;overflow-wrap:anywhere}</style>
<style>.finance-workload-issues{max-width:calc(100vw - 32px)}</style>
