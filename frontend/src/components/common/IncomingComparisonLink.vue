<template>
  <el-popover
    :ref="el=>el?popovers.set(item,el):popovers.delete(item)"
    :trigger="viewing===item||price?.item===item?'focus':'click'" placement="left" :width="760" :persistent="false"
    :popper-style="{maxWidth:'calc(100vw - 32px)',height:'min(600px, calc(100vh - 32px))'}"
    title="人工进账核对" @show="load(!data&&!row.comparison_ref&&(row.amount||row.ocr_income)?'current':'saved')">
    <template #reference><button type="button" :class="shortcut?'manual-check':'detail-link'" @click.stop>{{item.text}}</button></template>
    <div v-if="loading" role="status">{{data?'正在查询当前台账…':'正在读取进账核对明细…'}}</div>
    <div v-else-if="stale" role="alert">这笔流水的核对结果已更新，请刷新列表后再打开明细。无需再次核对。</div>
    <div v-else-if="error">{{error}} <el-button link type="primary" @click="load(data?'current':'saved')">重试</el-button></div>
    <div v-else-if="data?.missing">
      未找到本次核对保存的明细。已保留原统计，尚未查询当前台账。
      <el-button type="primary" link @click.stop="load('current')">按当前台账查询（只读）</el-button>
    </div>
    <IncomingComparison v-else-if="data" :data="data" :row="row" :kind="shortcut?firstComparisonTab(data,row.account):item.detail"
      :load-orders="loadOrders" @current="load('current')"
      @price="order=>openPrice(item,order)"
      @viewing="viewing=$event?item:null"
      :on-candidate="onCandidate?candidate=>{popovers.get(item)?.hide();onCandidate(candidate)}:undefined"/>
  </el-popover>
</template>

<script setup>
import {inject,toRefs} from 'vue'
import IncomingComparison from './IncomingComparison.vue'
import {firstComparisonTab} from '@/utils/incomingComparisonGroups.js'
import {comparisonContext} from './useIncomingComparison'
defineProps({item:{type:Object,required:true},shortcut:Boolean})
const {props,data,loading,error,stale,popovers,viewing,price,load,loadOrders,openPrice}=inject(comparisonContext)
const {row,onCandidate}=toRefs(props)
</script>

<style scoped>
.detail-link { font:inherit;color:inherit;border:0;background:none;text-align:left;padding:0;cursor:pointer;text-decoration:underline;text-underline-offset:3px;white-space:normal }
.manual-check{font:inherit;font-size:13px;font-weight:500;color:var(--el-color-primary);background:var(--el-color-primary-light-9);border:1px solid var(--el-color-primary-light-7);border-radius:4px;padding:2px 6px;cursor:pointer;white-space:nowrap}
.manual-check:hover{background:var(--el-color-primary-light-8)}
</style>
