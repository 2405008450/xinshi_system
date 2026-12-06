<template>
  <WordCountMatrixPopover :model-value="row.wordCountMatrix||row.word_count_matrix||{}" :entity-id="row.id" :entity-type="row.id===(row.rootId||row.root_id||row.id)?'project':'suborder'" :read-only="!canWrite" title="填写工作量统计"><template #reference><el-button link type="primary">{{label}}</el-button></template></WordCountMatrixPopover>
</template>
<script setup>
import WordCountMatrixPopover from './WordCountMatrixPopover.vue'
import {hasPermission} from '@/utils/permission'
defineProps({row:{type:Object,required:true},label:{type:String,default:'填写工作量'}})
const canWrite=hasPermission('projects:write')
</script>
