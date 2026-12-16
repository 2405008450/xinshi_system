<template>
  <div class="client-statement-sections">
    <details open>
      <summary>对账单设置</summary>
      <StatementDisplaySettings v-model="settings" module="translation" inline />
    </details>
    <details open>
      <summary>历史有效对账单查看</summary>
      <CustomerStatementHistory :client-id="clientId" client-history-canvas @loaded="onLoaded" />
    </details>
    <details @toggle="historyOpen=$event.currentTarget.open">
      <summary>对账单历史/无效版本查看</summary>
      <CustomerStatementGenerationVersions v-if="historyOpen" :key="revision" inline
        :model-value="true" :client-id="clientId" :display-options="options" />
    </details>
    <details v-if="hasSpecial" @toggle="specialOpen=$event.currentTarget.open">
      <summary>特殊结算对账单</summary>
      <el-button @click="specialDialog=true">打开特殊结算对账单</el-button>
      <CustomerStatementHistory v-if="specialOpen" :client-id="clientId" settlement-scope="special"
        client-history-canvas @loaded="onLoaded" />
    </details>
    <CustomerStatementDialog v-if="specialDialog" v-model="specialDialog" title="特殊结算"
      settlement-scope="special" :client-context="{id:clientId}" />
  </div>
</template>

<script setup>
import {computed,defineAsyncComponent,ref,watch} from 'vue'
import {useStatementDisplayOptions} from '@/composables/useStatementDisplayOptions'
import StatementDisplaySettings from './StatementDisplaySettings.vue'
import CustomerStatementHistory from './CustomerStatementHistory.vue'
import CustomerStatementGenerationVersions from './CustomerStatementGenerationVersions.vue'

const CustomerStatementDialog=defineAsyncComponent(()=>import('./CustomerStatementDialog.vue'))
const props=defineProps({clientId:{type:String,required:true}})
const options=useStatementDisplayOptions('translation',()=>props.clientId)
const settings=computed({get:()=>options,set:value=>Object.assign(options,value)})
const historyOpen=ref(false), specialOpen=ref(false), specialDialog=ref(false)
const hasSpecial=ref(false), revision=ref(0)
function onLoaded(data) {
  if (data.revision < revision.value) return
  revision.value=data.revision
  if (typeof data.has_special_settlement==='boolean') hasSpecial.value=data.has_special_settlement
  else if (data.documents?.some(board=>board.settlement_scope==='special' && board.status!=='void')) hasSpecial.value=true
}
function refresh() {
  window.dispatchEvent(new CustomEvent('customer-statement-history-refresh'))
}
watch(specialDialog, visible=>{if(!visible)refresh()})
</script>

<style scoped>
.client-statement-sections{display:grid;grid-template-columns:minmax(0,1fr);gap:12px}
details{min-width:0;padding:14px 18px;border:1px solid var(--el-border-color-light);border-radius:6px}
summary{cursor:pointer;font-weight:600;color:var(--el-text-color-primary)}
details[open]>summary,details>.el-button{margin-bottom:12px}
@media(max-width:640px){details{padding:10px}}
</style>
