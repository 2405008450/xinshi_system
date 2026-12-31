<template>
  <div class="breakdown">
    <component v-for="group in report.sections" :is="group.foldable?'details':'div'" :key="group.label" class="check">
      <summary v-if="group.foldable" :title="row.display_update?updateTip:undefined" :style="row.display_update?{color:'#00695c'}:undefined">
        <strong>{{group.label}}</strong><template v-if="group.first">：<span :class="{alert:group.first.warning}">{{group.first.text}}</span></template>
      </summary>
      <strong v-if="!group.foldable">{{group.label}}：</strong>
      <div>
        <div v-for="item in group.items" :key="item.detail||item.text" :title="row.display_update&&item.detail?updateTip:undefined" :class="{alert:item.warning, matched:item.matched, near:item.near}">
          <button v-if="item.disabled" type="button" class="unavailable" disabled title="此账户未提供客户名">{{item.text}}</button>
          <IncomingComparisonLink v-else-if="interactive && item.detail && row.receipt && !row.archived_override" :item="item"/>
          <template v-else>{{item.text}}</template>
          <slot v-if="item.text.startsWith('跨四类项目核对应收')" name="query"/>
        </div>
        <details v-if="group.other?.length" :key="group.label">
          <summary>其他{{group.label}}情况（{{group.other.length}}）</summary>
          <small>本账户未涉及或未记录的情况，仅供核实。</small>
          <ol>
            <li v-for="text in group.other" :key="text">{{text}}</li>
          </ol>
        </details>
      </div>
    </component>
  </div>
</template>

<script setup>
import { computed, inject } from 'vue'
import IncomingComparisonLink from './IncomingComparisonLink.vue'
import { incomingBreakdown } from '@/utils/incomingMatchDetails'
import {comparisonContext} from './useIncomingComparison'
import { formatBusinessDateTime } from '@/utils/dateTime'
import { updateTip } from '@/utils/incomingOcr'
const props=defineProps({row:{type:Object,required:true},interactive:Boolean})
const comparison=inject(comparisonContext,null)
const report=computed(()=>{
  const row=props.row
  const result=incomingBreakdown(row,!row.at?'':row.date_only?row.at.slice(0,10):formatBusinessDateTime(row.at),props.interactive?comparison?.data.value:null)
  for(const group of result.sections){
    if(['交叉匹配','核对说明'].includes(group.label)){
      group.foldable=true
      continue
    }
    if(!['金额','客户名','日期'].includes(group.label)||!group.items.length)continue
    group.foldable=true
    group.first=group.items[0]
    // 星号客户等记录的首行也可能是明细入口，展开后保留可点击链接。
    if(!group.first.detail)group.items=group.items.slice(1)
  }
  return result
})
</script>

<style scoped>
.breakdown { overflow-wrap:anywhere; line-height:1.55; }
.check { margin-block:5px; }
div.check { display:flex; }
details.check>summary { color:inherit; }
details.check>div { padding-inline-start:1.25em; }
.check strong { flex:none; }
.alert { color:var(--el-color-danger); }
.matched { color:var(--el-color-success); }
.near { color:var(--el-color-warning); }
.unavailable{font:inherit;text-align:left;border:0;background:none;color:var(--el-text-color-disabled);padding:0;cursor:not-allowed}
details { margin-block:6px; color:var(--el-text-color-regular); }
summary { cursor:pointer; color:var(--el-color-primary); }
ol { margin:4px 0; padding-left:1.6em; }
li { margin:4px 0; }
</style>
