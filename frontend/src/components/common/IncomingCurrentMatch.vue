<template>
  <div class="current-match">
    <button type="button" class="status" :class="tone" :aria-expanded="expanded" @click.stop="expanded=!expanded">
      {{expanded?'▾':'▸'}} 本笔流水 · {{label}}
    </button>
    <strong v-if="target" class="project">{{target.clientName}} · {{project}}</strong>
    <div v-if="expanded" class="position">
      <template v-if="target">
        <div v-if="target.period||target.matched_order||location?.item.projectName">
          {{[target.period,target.matched_order,location?.item.projectName].filter(Boolean).join(' · ')}}
        </div>
        <template v-if="location">
          <div><b>{{location.rank?'前三推荐 · 第 '+location.rank+' 名':'未进入前三推荐'}}</b></div>
          <div>第 {{location.tabNumber}} 个选项卡「{{location.title}}」 · {{location.group?location.group+' · ':''}}第 {{location.position}} 项</div>
          <small>{{data.saved?'根据核对时保存的明细':'根据当前台账'}}按当前规则还原，未计入搜索筛选。</small>
        </template>
        <div v-else-if="data">当前候选中未找到该项目，无法还原推荐名次和选项卡位置。</div>
        <div v-else>暂无可用于定位的候选明细。</div>
      </template>
      <div v-else>{{row?.reason||'本笔流水尚无关联项目。候选项目的核对状态可能来自其他流水。'}}</div>
    </div>
  </div>
</template>

<script setup>
import {computed,ref} from 'vue'
import {currentMatchLocation} from '@/utils/incomingComparisonGroups.js'
const props=defineProps({row:Object,status:String,data:Object})
const expanded=ref(false)
const target=computed(()=>props.row?.target)
const label=computed(()=>props.status||props.row?.match_status||'需人工核对')
const tone=computed(()=>label.value.startsWith('系统已成功核对')?'auto':
  ['人工已核对','人工已确认','人工已成功核对'].includes(label.value)?'manual':'pending')
const location=computed(()=>currentMatchLocation(props.data,props.row))
const project=computed(()=>target.value.label||target.value.orderNo||target.value.matched_order||
  location.value?.item.label||location.value?.item.orderNo||target.value.key||'项目编号待核实')
</script>

<style scoped>
.current-match{display:flex;align-items:center;flex-wrap:wrap;gap:6px 12px;margin:8px 0 12px}
.status{cursor:pointer;font:inherit;font-weight:600;border:1px solid currentColor;padding:3px 8px;border-radius:5px}
.auto{color:#12633c;background:#effbf4}
.manual{color:#194e93;background:#eff6ff}
.pending{color:#92430b;background:#fff7ed}
.project{overflow-wrap:anywhere}
.position{flex-basis:100%;border-left:3px solid #94a3b8;padding:4px 12px;overflow-wrap:anywhere}
.position small{color:var(--el-text-color-secondary)}
</style>
