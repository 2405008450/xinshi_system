<template>
  <DraggableFormDialog :model-value="true" title="人工进账核对" help-scope="none"
    append-to-body width="min(900px, calc(100vw - 32px))" top="5vh"
    @update:model-value="value=>{if(!value)closeComparison()}">
    <IncomingCurrentMatch v-if="loading||stale||error||data?.missing" :row="row" :status="status"/>
    <div v-if="loading" role="status">{{data?'正在查询当前台账…':'正在读取进账核对明细…'}}</div>
    <div v-else-if="stale" role="alert">这笔流水的核对结果已更新，请刷新列表后再打开明细。无需再次核对。</div>
    <div v-else-if="error">{{error}} <el-button link type="primary" @click="load(data?'current':'saved')">重试</el-button></div>
    <div v-else-if="data?.missing">
      未找到本次核对保存的明细。已保留原统计，尚未查询当前台账。
      <el-button type="primary" link @click.stop="load('current')">按当前台账查询（只读）</el-button>
    </div>
    <IncomingComparison v-else-if="data" :data="data" :row="row" :status="status" :kind="entry.shortcut?firstComparisonTab(data,row.account):entry.detail"
      :load-orders="loadOrders" @current="load('current')"
      @price="openPrice"
      :on-candidate="onCandidate?candidate=>{closeComparison();onCandidate(candidate)}:undefined"/>
  </DraggableFormDialog>
</template>

<script setup>
import {inject,toRefs} from 'vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import IncomingCurrentMatch from './IncomingCurrentMatch.vue'
import IncomingComparison from './IncomingComparison.vue'
import {firstComparisonTab} from '@/utils/incomingComparisonGroups.js'
import {comparisonContext} from './useIncomingComparison'
defineProps({entry:{type:Object,required:true}})
const {props,data,loading,error,stale,load,loadOrders,openPrice,closeComparison}=inject(comparisonContext)
const {row,onCandidate,status}=toRefs(props)
</script>

<style scoped>
.comparison{height:min(600px, 72vh)}
</style>
