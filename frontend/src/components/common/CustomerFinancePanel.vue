<template>
  <section>
    <el-empty v-if="!clientId" description="请先保存客户，再维护各类项目的财务信息" />
    <el-tabs v-else v-model="active" class="customer-finance-tabs" :before-leave="canLeaveContracts"
      :addable="missingModules.length > 0" @tab-remove="removeTemporaryModule">
      <template #add-icon>
        <el-dropdown trigger="click" placement="bottom-end" @command="openTab">
          <el-button size="small" :icon="Plus" title="仅在本次查看时显示，关闭窗口后重置">临时添加选项卡</el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-for="key in missingModules" :key="key" :command="key">
                {{ moduleLabels[key] }}
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </template>
      <el-tab-pane v-for="key in visibleModules" :key="key" :label="moduleLabels[key]" :name="key" :closable="isTemporary(key)">
        <div v-if="active===key" class="customer-finance-section">
          <ClientFinanceRates :module="key" :client-id="clientId" :can-write="canWrite" :sub-clients="subClients"
            :open-rates="initialSection==='rates' && key===(initialModule||'translation')" :revision="revision"
            @expand="loadSubClients" @saved="revision++" />
          <ClientFinanceProjects :module="key" :client-id="clientId" :can-read-statements="canReadStatements" :revision="revision" />
        </div>
      </el-tab-pane>
      <el-tab-pane label="报价单" name="quotations">
        <el-empty v-if="active==='quotations'" description="待开发" />
      </el-tab-pane>
      <el-tab-pane label="对账单" name="statements">
        <div data-dialog-field-search-label="对账单">
          <el-empty v-if="!clientId" description="请先保存客户，再查看对账单" />
          <el-empty v-else-if="!canReadStatements" description="暂无财务对账单查看权限" />
          <ClientStatementSections v-else-if="active==='statements'" :key="clientId" :client-id="clientId" />
        </div>
      </el-tab-pane>
      <el-tab-pane label="客户合同" name="contracts">
        <CustomerContracts v-if="active==='contracts'" ref="contracts" :key="clientId" :client-id="clientId" :can-write="canWrite" />
      </el-tab-pane>
      <el-tab-pane label="发票" name="invoice"><CustomerInvoiceManagement v-if="active==='invoice'" :client-id="clientId" :can-write="canWrite" /></el-tab-pane>
      <el-tab-pane label="客户财务设置" name="settings">
        <div v-if="active==='settings'" class="customer-finance-section">
          <el-card shadow="never">
            <template #header><strong>客户结算设置</strong></template>
            <InterpretationCustomerPreferences module="all" :client-id="clientId" :can-write="canWrite" />
          </el-card>
          <ClientAmountSettings class="finance-extra" :client-id="clientId" />
          <details class="finance-extra" @toggle="termsOpen=$event.target.open">
            <summary><strong>客户付款账期</strong></summary>
            <div v-if="termsOpen" class="terms-row">
              <div v-for="key in ['interpretation','annotation','recruitment','development']" :key="key">
                <strong>{{moduleLabels[key]}}</strong>
                <InterpretationCustomerPreferences terms-only :module="key" :client-id="clientId" :can-write="canWrite" />
              </div>
            </div>
          </details>
          <details v-if="subClients.length" class="finance-extra" :open="!!initialSubClientId" @toggle="subSettingsOpen=$event.target.open">
            <summary><strong>子客户结算设置</strong></summary>
            <template v-if="subSettingsOpen">
              <div class="sub-client-finance-selectors">
                <el-select v-model="subClientId" aria-label="子客户" placeholder="选择子客户" filterable>
                  <el-option v-for="child in subClients" :key="child.id" :value="child.id" :label="buyerLabel(child)" />
                </el-select>
                <el-select v-model="subModule" aria-label="子客户结算项目类型">
                  <el-option v-for="key in moduleKeys" :key="key" :label="moduleLabels[key]" :value="key" />
                </el-select>
                <el-date-picker v-model="subClientMonth" type="month" value-format="YYYY-MM" placeholder="选择账单月份"
                  aria-label="子客户账单月份" @change="subClientPeriod=undefined" />
                <StatementPeriodSelect v-if="subClientMonth && subModule==='translation'" :month="subClientMonth"
                  :client-id="clientId" v-model="subClientPeriod" all-label="整月（不分期）" />
                <el-input-number v-else-if="subClientMonth" v-model="subClientPeriod" :min="1" :max="999"
                  :controls="false" placeholder="期次（空为整月）" />
              </div>
              <SubClientFinancePreferences v-if="subClientId" :key="subModule" :sub-client-id="subClientId"
                :module="subModule" :can-write="canWrite" :month="subClientMonth || undefined" :period="subClientPeriod" />
            </template>
          </details>
          <CustomerStatementTaxPreference history-only :client-id="clientId" />
        </div>
      </el-tab-pane>
    </el-tabs>
    <el-alert v-if="buyersError" type="error" :title="buyersError" :closable="false">
      <el-button link @click="loadSubClients">重新加载子客户</el-button>
    </el-alert>
  </section>
</template>
<script setup>
import {computed,defineAsyncComponent,onBeforeUnmount,ref,watch} from 'vue'
import {Plus} from '@element-plus/icons-vue'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import CustomerInvoiceManagement from './CustomerInvoiceManagement.vue'
import CustomerContracts from './CustomerContracts.vue'
import ClientFinanceRates from './ClientFinanceRates.vue'
import ClientAmountSettings from './ClientAmountSettings.vue'
import ClientFinanceProjects from './ClientFinanceProjects.vue'
import CustomerStatementTaxPreference from './CustomerStatementTaxPreference.vue'
import SubClientFinancePreferences from './SubClientFinancePreferences.vue'
import InterpretationCustomerPreferences from './InterpretationCustomerPreferences.vue'
import StatementPeriodSelect from './StatementPeriodSelect.vue'
import {buyerLabel,getClientInvoiceBuyers} from '@/api/invoiceParties'
const props=defineProps({clientId:{type:[String,Number],default:''},canWrite:Boolean,initialSection:String,initialModule:String,initialSubClientId:String,projectModules:Array})
const moduleLabels = {translation:'笔译', interpretation:'口译', annotation:'标注', recruitment:'招聘', development:'开发/AI'}
const moduleKeys = Object.keys(moduleLabels)
const temporaryModules = defineModel('temporaryModules', {type:Array, default:()=>[]})
// 旧接口未返回类型时保留原入口。空数组才表示该客户没有项目。
const existingModules = computed(() => props.projectModules ?? moduleKeys)
const visibleModules = computed(() => moduleKeys.filter(key =>
  existingModules.value.includes(key) || temporaryModules.value.includes(key)))
const missingModules = computed(() => moduleKeys.filter(key => !visibleModules.value.includes(key)))
const isTemporary = key => !existingModules.value.includes(key) && temporaryModules.value.includes(key)
const revision = ref(0)
const active = ref('')
const contracts = ref(null)
const canLeaveContracts = () => contracts.value?.canLeave() ?? true
const saveContracts = () => contracts.value?.save() ?? true
defineExpose({canLeaveContracts, saveContracts})
async function openTab(key) {
  if (active.value !== key && contracts.value && !await canLeaveContracts()) return
  if (missingModules.value.includes(key)) temporaryModules.value = [...temporaryModules.value, key]
  active.value = key
}
function removeTemporaryModule(key) {
  if (!isTemporary(key)) return
  if (active.value === key) active.value = visibleModules.value.find(item => item !== key) || 'invoice'
  temporaryModules.value = temporaryModules.value.filter(item => item !== key)
}
watch(() => [props.clientId, props.initialSection, props.initialModule], () => {
  // 从项目跳转到指定结算设置或单价时，即使尚无该类项目，也要能直接打开。
  if (props.initialSection === 'contracts') openTab('contracts')
  else if (props.initialSection === 'invoice') openTab('invoice')
  else if (props.initialSection === 'settings') openTab('settings')
  else if (moduleKeys.includes(props.initialModule)) openTab(props.initialModule)
  else if (props.initialSection === 'rates') openTab('translation')
  else openTab(visibleModules.value[0] || 'invoice')
}, {immediate:true})
watch(visibleModules, keys => {
  if (moduleKeys.includes(active.value) && !keys.includes(active.value)) active.value = keys[0] || 'invoice'
})
const termsOpen=ref(false),subSettingsOpen=ref(false)
const subModule=ref(props.initialModule||'translation')
const subClients=ref([]),subClientId=ref(props.initialSubClientId||''),subClientMonth=ref(),subClientPeriod=ref()
const buyersError=ref('')
let buyersRequest
async function loadSubClients(){
  if(!props.clientId||buyersRequest)return
  buyersError.value=''
  const request=buyersRequest=new AbortController()
  try{
    const result=await getClientInvoiceBuyers(props.clientId,{signal:request.signal})
    if(request.signal.aborted)return
    subClients.value=result.sub_clients||[]
    if(!subClients.value.some(child=>child.id===subClientId.value))subClientId.value=subClients.value[0]?.id||''
  }catch(error){
    if(!request.signal.aborted){
      buyersRequest=null
      buyersError.value=getLocalizedErrorMessage(error,'子客户加载失败')
    }
  }
}
watch(subModule,()=>{subClientMonth.value=undefined;subClientPeriod.value=undefined})
watch(()=>[props.clientId,active.value],([id,tab],previous)=>{
  if(previous && previous[0]!==id){
    buyersRequest?.abort()
    buyersRequest=null
    subClients.value=[]
  }
  if(tab==='settings')void loadSubClients()
},{immediate:true})
onBeforeUnmount(()=>buyersRequest?.abort())
const canReadStatements=hasPermission('projects:read')
const ClientStatementSections=defineAsyncComponent(()=>import('./ClientStatementSections.vue'))
</script>
<style scoped>
.customer-finance-tabs > :deep(.el-tabs__header > .el-tabs__new-tab) {
  width: auto;
  height: auto;
  margin: 0 0 0 10px;
  border: 0;
}
.customer-finance-section{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;min-width:0}
.finance-extra{min-width:0;border:1px solid var(--el-border-color-light);padding:14px 20px;border-radius:6px}
.finance-extra summary{cursor:pointer}
.finance-extra[open] summary{margin-bottom:12px}
.terms-row{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr))}
.sub-client-finance-selectors{display:flex;flex-wrap:wrap;gap:8px 12px}.sub-client-finance-selectors .el-select{width:240px;max-width:100%}
</style>
