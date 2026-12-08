<template>
  <section v-if="clientId" class="client-settlement-settings">
    <header><strong>{{heading}}</strong><el-button v-if="canRead" link type="primary" :disabled="disabled" @click="openSettings">客户管理 · 客户结算设置</el-button></header>
    <details v-if="canRead">
      <summary>查看客户自身设置</summary>
      <p>以下为客户自身的设置；子客户的独立设置另行显示，不会相互覆盖。</p>
      <CustomerStatementTaxPreference v-if="module==='translation'" :client-id="String(clientId)" :can-write="false" :key="revision" />
      <InterpretationCustomerPreferences v-else :module="module" :client-id="String(clientId)" :can-write="false" :key="revision" />
    </details>
    <p v-else>暂无客户管理查看权限。</p>
  </section>
  <DraggableFormDialog v-model="readonlyVisible" :title="`客户管理 · ${{translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'}[module]}结算设置`" width="min(1040px, calc(100vw - 32px))" top="5vh" append-to-body class="client-settlement-readonly">
    <template v-if="readonlyVisible">
      <CustomerStatementTaxPreference v-if="module==='translation'" :client-id="String(clientId)" :can-write="false" />
      <InterpretationCustomerPreferences v-else :module="module" :client-id="String(clientId)" :can-write="false" />
    </template>
    <template #footer><el-button @click="readonlyVisible=false">关闭</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {defineAsyncComponent,onBeforeUnmount,ref} from 'vue'
import {invoicePartiesEvent} from '@/api/invoiceParties'
import CustomerStatementTaxPreference from './CustomerStatementTaxPreference.vue'
import InterpretationCustomerPreferences from './InterpretationCustomerPreferences.vue'
import {clientManagementTarget} from '@/utils/clientManagementWindow'
import {hasPermission} from '@/utils/permission'
const props=defineProps({clientId:[String,Number],module:{type:String,default:'translation'},disabled:Boolean,heading:{type:String,default:'客户结算设置'}})
const DraggableFormDialog=defineAsyncComponent(()=>import('./DraggableFormDialog.vue'))
const readonlyVisible=ref(false),revision=ref(0)
function changed(event){if(!event.detail?.clientId||String(event.detail.clientId)===String(props.clientId))revision.value++}
window.addEventListener(invoicePartiesEvent,changed)
window.addEventListener('customer-statement-preference-saved',changed)
window.addEventListener('interpretation-settlement-settings-changed',changed)
onBeforeUnmount(()=>{window.removeEventListener(invoicePartiesEvent,changed);window.removeEventListener('customer-statement-preference-saved',changed);window.removeEventListener('interpretation-settlement-settings-changed',changed)})
const canRead=hasPermission('clients:read')||hasPermission('clients:write')
function openSettings(){if(!hasPermission('clients:write')){readonlyVisible.value=true;return}clientManagementTarget.value={client_id:String(props.clientId),financeSection:'settings',financeModule:props.module}}
</script>
<style scoped>
.client-settlement-settings{padding:10px 12px;border:1px solid var(--el-border-color);border-radius:6px;margin-bottom:8px}header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}summary{cursor:pointer;margin-top:6px}p{font-size:12px;color:var(--el-text-color-secondary)}
</style>
<style>
.client-settlement-readonly{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.client-settlement-readonly>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.client-settlement-readonly>.el-dialog__header,.client-settlement-readonly>.el-dialog__footer{flex:none}
</style>
