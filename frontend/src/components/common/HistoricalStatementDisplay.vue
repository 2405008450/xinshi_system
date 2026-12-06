<template>
 <section v-if="boards.length" class="historical-statement-display" aria-label="主展示区历史对账单">
  <article v-for="board in boards" :key="board.displayKey" class="historical-statement-card" :data-history-statement="board.displayKey">
   <header><strong>{{board.name}} · 历史版本 {{board.versionLabel}}</strong><el-tag :type="board.status==='active'?'success':'danger'">{{board.status==='active'?'有效':'废除'}}</el-tag><el-button link @click="emit('remove',board.displayKey)">移出主展示区</el-button></header>
   <div class="historical-paper"><strong v-if="board.status!=='active'" class="void-statement-status">废除</strong><CustomerStatementPaper :statement="board.statement" /></div>
  </article>
 </section>
</template>
<script setup>
import CustomerStatementPaper from './CustomerStatementPaper.vue'
defineProps({boards:{type:Array,default:()=>[]}})
const emit=defineEmits(['remove'])
</script>
<style scoped>
.historical-statement-display{display:flex;flex-wrap:wrap;gap:20px;margin-top:16px;align-items:flex-start}.historical-statement-card{width:980px;max-width:100%;border:1px solid var(--el-border-color);border-radius:8px;overflow:hidden}.historical-statement-card>header{display:flex;align-items:center;flex-wrap:wrap;gap:12px;padding:12px;background:var(--el-fill-color-light)}.historical-paper{position:relative;max-height:760px;overflow:auto;padding:16px}.void-statement-status{display:block;text-align:right;color:#dc2626;font-size:24px;margin-bottom:8px}
</style>
