<template>
  <div class="client-workspace">
    <div v-if="settlementScope==='special'" class="special-client-actions"><el-button @click="emit('invoice',{id:client.id,name:client.shortName||client.name,month})">发票</el-button></div>
    <CustomerStatementWorkspace :key="selectedSubClient" :client-id="client.id" :sub-client-id="selectedSubClient||undefined"
      :enforce-statement-requirement="!!subClientId&&settlementScope!=='special'" :settlement-scope="settlementScope" :manager-query="managerQuery" :period-number="periodNumber" :billing-month="month" :lock-month="!!periodNumber"
      :project-selection="options=>projectTable?.statementSelection(options)" :project-reload="()=>projectTable?.reloadProjects()" :project-preview="()=>projectTable?.previewProjects()">
      <template #customer-projects="{months,periodNumber:selectedPeriod,mode,reload,selectionChanged,previewChanged}">
        <StatementClientFinance ref="projectTable" :client-id="client.id" :sub-client-id="selectedSubClient||undefined"
          :require-statement-for-selection="!!subClientId&&settlementScope!=='special'" :settlement-scope="settlementScope" :period-number="selectedPeriod" hide-special-payment client-scope statement-client-view :initial-month="month"
          :preview-months="months" :preview-mode="mode" :manager-query="managerQuery" hide-statement-preview
          @statement-selection-change="selectionChanged" @statement-preview-change="previewChanged" @special-payment-saved="reload" />
      </template>
      <template v-if="settlementScope==='special'" #payment-region="{reload}"><SpecialSettlementPayment :client-id="client.id" :month="month" :period-number="periodNumber" :original-totals="projectTable?.specialOriginalTotals" @saved="reload" /></template>
      <template #client-actions="{reload}">
        <CustomerStatementActions :client="workspaceClient" :sub-client-id="subClientId?selectedSubClient:undefined" :settlement-scope="settlementScope" @merged="reload">
          <el-button v-if="!subClientId && canWrite && settlementScope!=='special'" link :disabled="moving"
            @click="emit('move-client',{...client,statementRequired:required,statementBillingMonth:month})">移至{{required?'无需':'需'}}</el-button>
        </CustomerStatementActions>
      </template>
    </CustomerStatementWorkspace>
  </div>
</template>

<script setup>
import SpecialSettlementPayment from './SpecialSettlementPayment.vue'
import {computed,defineAsyncComponent,ref} from 'vue'
import CustomerStatementWorkspace from './CustomerStatementWorkspace.vue'
import CustomerStatementActions from './CustomerStatementActions.vue'
import {hasPermission} from '@/utils/permission'
const StatementClientFinance=defineAsyncComponent(()=>import('@/views/project/translation/CustomerFinance.vue'))
const props=defineProps({client:{type:Object,required:true},month:String,periodNumber:Number,settlementScope:String,
  subClientId:String,required:Boolean,moving:Boolean,managerQuery:{type:Object,default:()=>({})}})
const emit=defineEmits(['move-client','invoice'])
const canWrite=hasPermission('projects:write'),projectTable=ref()
const selectedSubClient=computed(()=>props.subClientId||(props.client.filterSubClients?props.client.subClients?.[0]?.id||'':''))
const workspaceClient=computed(()=>{const child=props.client.subClients?.find(item=>item.id===selectedSubClient.value);return child?{...props.client,subClientId:child.id,subClientName:child.name}:props.client})
</script>

<style scoped>
.special-client-actions{display:flex;justify-content:flex-end;margin:6px 0}.client-workspace{min-width:0;overflow-x:auto}
</style>
