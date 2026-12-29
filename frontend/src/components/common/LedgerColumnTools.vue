<template>
  <div class="ledger-column-tools">
    <span>列显示</span>
    <el-button v-for="group in groups" :key="group.label" size="small" :plain="true"
      :title="columns.filter(c=>group.keys.includes(c.key)).map(c=>c.label).join('、')"
      @click="toggle(group.keys)">{{closed(group.keys)?'展开':'折叠'}}{{group.label}}列</el-button>
    <el-button size="small" v-if="all.length" @click="toggle(all)">{{closed(all)?'展开':'折叠'}}全部{{mode==='process'?'状态':'分组'}}</el-button>
    <el-button size="small" link :disabled="!folded.size" @click="emit('update:folded',new Set())">全部展开</el-button>
    <slot/>
  </div>
</template>
<script setup>
import {computed} from 'vue'
import {ledgerGroups,toggleLedgerColumns} from '@/utils/ledgerColumnLayout'
const props=defineProps({mode:String,columns:Array,folded:Set})
const emit=defineEmits(['update:folded'])
const groups=computed(()=>ledgerGroups(props.mode,props.columns))
const all=computed(()=>groups.value.flatMap(g=>g.keys))
const closed=keys=>keys.every(key=>props.folded.has(key))
function toggle(keys){emit('update:folded',toggleLedgerColumns(props.folded,keys))}
</script>
<style scoped>
.ledger-column-tools{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin:6px 0;font-size:13px;color:var(--el-text-color-secondary)}
.ledger-column-tools :deep(.el-button+.el-button){margin-left:0}
</style>
<style>
.el-table th.ledger-folded .cell{padding:0 2px;white-space:nowrap;text-align:center}
.el-table th.ledger-folded .column-header-filter{gap:0;vertical-align:middle}
.el-table th.ledger-folded .caret-wrapper{width:14px;margin:0}
.el-table th.ledger-folded .sort-caret{left:2px}
.el-table td.ledger-folded .cell{padding:0 4px;text-align:center}
.ledger-fold-preview{display:block;width:100%;white-space:nowrap;text-overflow:ellipsis;overflow:hidden;cursor:pointer;border:0;background:none;padding:0;color:var(--el-color-primary);font:inherit}
</style>
