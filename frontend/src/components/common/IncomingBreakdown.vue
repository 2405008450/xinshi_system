<template>
  <div class="breakdown">
    <div v-for="group in report.sections" :key="group.label" class="check">
      <strong>{{group.label}}：</strong>
      <div>
        <div v-for="item in group.items" :key="item.text" :class="{alert:item.warning}">
          {{item.text}}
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
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { incomingBreakdown } from '@/utils/incomingMatchDetails'
import { formatBusinessDateTime } from '@/utils/dateTime'
const props=defineProps({row:{type:Object,required:true}})
const report=computed(()=>{
  const row=props.row
  return incomingBreakdown(row,!row.at?'':row.date_only?row.at.slice(0,10):formatBusinessDateTime(row.at))
})
</script>

<style scoped>
.breakdown { overflow-wrap:anywhere; line-height:1.55; }
.check { display:flex; margin-block:5px; }
.check strong { flex:none; }
.alert { color:var(--el-color-danger); }
details { margin-block:6px; color:var(--el-text-color-regular); }
summary { cursor:pointer; color:var(--el-color-primary); }
ol { margin:4px 0; padding-left:1.6em; }
li { margin:4px 0; }
</style>
