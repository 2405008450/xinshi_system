<template>
 <el-tooltip placement="top" :show-after="150"><template #content><div v-if="status.count" class="report-submission-times"><div v-for="entry in status.entries" :key="entry">{{entry}}</div></div><span v-else>尚未提交报告</span></template><el-tag :type="status.type" size="small" class="report-submission-status" tabindex="0" :aria-label="`报告状态：${status.label}`">{{status.label}}</el-tag></el-tooltip>
</template>
<script setup>
import {computed} from 'vue'
import {workReportSubmission} from '@/utils/workReportSubmission'
const props=defineProps({report:{type:Object,required:true}})
const status=computed(()=>workReportSubmission(props.report))
</script>
<style scoped>.report-submission-status{cursor:help;white-space:nowrap}.report-submission-times{line-height:1.8}</style>
