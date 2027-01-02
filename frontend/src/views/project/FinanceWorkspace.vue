<template>
  <div class="finance-workspace">
    <RouteSectionNavigation :items="sections" label="财务管理分类">
      <template #actions>
        <el-button link type="primary" @click="helpVisible=true">帮助</el-button>
        <el-button class="revenue-entry" size="small" @click="multiVisible=true">多类项目</el-button>
        <el-button size="small" @click="ledgerVisible=true">查账追账</el-button>
        <el-button size="small" @click="revenueVisible=true">营收统计</el-button>
      </template>
    </RouteSectionNavigation>
    <DeferredWindow :active="helpVisible"><FinanceWorkflowHelp v-model="helpVisible" /></DeferredWindow>
    <FinanceInvoiceWorkspace v-if="multiVisible" v-model="multiVisible" module="multi" @saved="mainTable?.reloadProjects?.()" />
    <BusinessFinanceLedgerDialog v-if="ledgerVisible" v-model="ledgerVisible" @saved="mainTable?.reloadProjects?.()" />
    <DeferredWindow :active="revenueVisible"><RevenueStatisticsDialog v-model="revenueVisible" /></DeferredWindow>
    <el-card v-if="activeModule === 'payments' && canManageHr()" shadow="never" class="payment-management">
      <details>
        <summary>项目付款</summary>
        <details v-for="type in projectTypes" @toggle="paymentCategory(type.value,$event)" :key="type.value" class="payment-category">
          <summary>{{ type.label }}</summary>
          <DispatchPayments v-if="type.value==='recruitment' && paymentsOpened"/>
          <RouterLink :to="`/finance-management/${type.value}`">查看{{ type.label.replace(/项目$/, '') }}项目财务</RouterLink>
        </details>
      </details>
    </el-card>
    <ProjectNotices v-else-if="activeModule === 'notices'" module="finance" module-label="财务" route-section=""
      description="笔译、口译、标注、招聘和开发/AI项目共用。可按栏目查看和维护计价、结算、开票与收款流程。" />
    <component ref="mainTable" :is="activeComponent" v-else-if="activeComponent" :key="activeModule"
      v-bind="activeModule === 'translation' ? { progressive: true } : {}">
      <template v-if="activeModule === 'translation'" #project-type-filter>
        <el-form-item label="项目类型">
          <el-select model-value="translation" aria-label="项目类型" style="width: 160px">
            <el-option v-for="type in projectTypes" :key="type.value" :value="type.value"
              :label="type.label" :disabled="!type.available" />
          </el-select>
        </el-form-item>
      </template>
    </component>
    <el-card v-if="activeProjectType && !activeProjectType.available" shadow="never">
      <el-empty :description="activeProjectType.label" />
    </el-card>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, ref } from 'vue'
import { useRoute } from 'vue-router'
import { canManageHr } from '@/utils/permission.js'
import RouteSectionNavigation from '@/components/common/RouteSectionNavigation.vue'
import DeferredWindow from '@/components/common/DeferredWindow.js'
const FinanceWorkflowHelp=defineAsyncComponent(()=>import('@/components/common/FinanceWorkflowHelp.vue'))
const RevenueStatisticsDialog=defineAsyncComponent(()=>import('@/components/common/RevenueStatisticsDialog.vue'))

const BusinessFinanceLedgerDialog=defineAsyncComponent(()=>import('@/components/common/BusinessFinanceLedgerDialog.vue'))
const FinanceInvoiceWorkspace=defineAsyncComponent(()=>import('@/components/common/FinanceInvoiceWorkspace.vue'))
const DispatchPayments=defineAsyncComponent(()=>import('./recruitment/DispatchPayments.vue'))
const paymentsOpened=ref(false)
function paymentCategory(type,event){if(type==='recruitment')paymentsOpened.value=event.target.open}
const multiVisible=ref(false)
const ProjectNotices = defineAsyncComponent(() => import('./ProjectNotices.vue'))
const ledgerVisible=ref(false),mainTable=ref()
const route = useRoute()
const helpVisible=ref(false)
const revenueVisible=ref(false)
const projectTypes = [
  { value: 'translation', label: '笔译', available: true },
  { value: 'interpretation', label: '口译', available: true },
  { value: 'annotation', label: '标注', available: true },
  { value: 'recruitment', label: '招聘', available: true },
  { value: 'development', label: '开发/AI项目', available: true },
]
const sections = computed(() => [
  ...projectTypes.map(type => ({ path: `/finance-management/${type.value}`, label: type.label })),
  ...(canManageHr() ? [{ path: '/finance-management/payments', label: '付款管理' }] : []),
  { path: '/finance-management/notices', label: '财务须知' },
])
const views = {
  annotation:defineAsyncComponent(()=>import('./BusinessFinance.vue')),
  development:defineAsyncComponent(()=>import('./BusinessFinance.vue')),
  recruitment:defineAsyncComponent(()=>import('./BusinessFinance.vue')),
  permissions:defineAsyncComponent(()=>import('../finance/StatementPermissions.vue')),
  translation: defineAsyncComponent(() => import('./translation/CustomerFinance.vue')),
  interpretation: defineAsyncComponent(() => import('./interpretation/CustomerFinance.vue')),
}
const activeModule = computed(() => route.params.module)
const activeProjectType = computed(() => projectTypes.find(type => type.value === activeModule.value))
const activeComponent = computed(() => views[activeModule.value])
</script>

<style scoped>
.finance-workspace { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.finance-workspace .revenue-entry { margin-inline-start: auto; }
.payment-management summary { cursor: pointer; font-weight: 600; line-height: 32px; color: var(--el-text-color-primary); }
.payment-category { margin: 8px 0 0 20px; padding: 8px 12px; border: 1px solid var(--el-border-color-light); border-radius: 6px; }
.payment-category a { display: inline-block; margin: 6px 0 6px 20px; color: var(--el-color-primary); }
:global(.main-content:has(.finance-workspace)) { padding-bottom: 0; }
</style>
