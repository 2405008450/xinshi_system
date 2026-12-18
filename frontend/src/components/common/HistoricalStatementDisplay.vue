<template>
  <article class="historical-statement-card">
   <header class="statement-board-header">
     <strong>{{board.name}} · 历史版本 {{board.versionLabel}}</strong>
     <el-tag :type="board.status==='active'?'success':'danger'">{{board.status==='active'?'有效':'废除'}}</el-tag>
     <button type="button" data-board-drag-handle :aria-label="'拖动整张历史对账单：'+board.name">⠿ 拖动整张</button>
     <el-button link @click="emit('remove',board.displayKey)">移出主展示区</el-button>
   </header>
   <div class="historical-paper"><strong v-if="board.status!=='active'" class="void-statement-status">废除</strong><CustomerStatementPaper :client-id="clientId" :statement="board.statement" :can-open-order="false" /></div>
  </article>
</template>
<script setup>
import CustomerStatementPaper from './CustomerStatementPaper.vue'
defineProps({clientId:String,board:{type:Object,required:true}})
const emit=defineEmits(['remove'])
</script>
<style scoped>
.historical-statement-card{display:flex;flex-direction:column;height:100%;box-sizing:border-box;background:white;border:1px solid var(--el-border-color);border-radius:8px;overflow:hidden}
.statement-board-header{display:flex;align-items:center;flex-wrap:wrap;gap:12px;padding:8px 12px;background:var(--el-fill-color-light);cursor:grab;touch-action:none;user-select:none}
.statement-board-header strong{flex:1}
[data-board-drag-handle]{padding:6px 12px;background:white;border:1px solid var(--el-border-color);border-radius:6px;font:inherit;cursor:grab;touch-action:none;color:inherit}
.statement-board-header:active,[data-board-drag-handle]:active{cursor:grabbing}
.historical-paper{position:relative;min-height:0;overflow:auto;overscroll-behavior:contain;padding:16px}
.void-statement-status{display:block;text-align:right;color:#dc2626;font-size:24px;margin-bottom:8px}
</style>
