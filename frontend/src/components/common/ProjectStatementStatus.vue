<template>
  <span v-if="!items.length">{{emptyLabel}}</span>
  <span v-else class="project-statement-links"><RouterLink v-for="item in items" :key="`${item.boardId}:${item.month}:${item.periodNumber}`" :to="{name:'CustomerStatementPage',params:{clientId:item.clientId,boardId:item.boardId},query:{month:item.month}}" :title="`${item.boardName} · ${item.month}${item.periodsMerged?'（合并账期）':''}（打开对账单页面）`" @click.stop>{{detailed?item.boardName+' · ':''}}{{item.month}}<template v-if="detailed||item.periodsMerged"> · {{item.periodNumber?`第 ${item.periodNumber} 期`:'未分账期'}}</template><template v-if="item.periodsMerged">（合并账期）</template></RouterLink></span>
</template>
<script setup>
import {computed} from 'vue'
import {RouterLink} from 'vue-router'
import {statementPeriods} from '@/utils/statementPeriods'
const props=defineProps({value:{type:Array,default:()=>[]},detailed:Boolean,emptyLabel:{type:String,default:'无'}})
const items=computed(()=>props.value.flatMap(board=>statementPeriods(board).map(period=>({...board,...period,periodsMerged:board.periodsMerged||board.periods_merged}))))
</script>
<style scoped>.project-statement-links{display:flex;flex-wrap:wrap;gap:4px 10px}.project-statement-links a{color:var(--el-color-primary);text-decoration:none}.project-statement-links a:hover{text-decoration:underline}</style>
