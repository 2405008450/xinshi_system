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
    <FinanceWorkflowHelp v-model="helpVisible" />
    <FinanceInvoiceWorkspace v-if="multiVisible" v-model="multiVisible" module="multi" @saved="mainTable?.reloadProjects?.()" />
    <BusinessFinanceLedgerDialog v-if="ledgerVisible" v-model="ledgerVisible" @saved="mainTable?.reloadProjects?.()" />
    <RevenueStatisticsDialog v-model="revenueVisible" />
    <ProjectNotices v-if="activeModule === 'notices'" module="finance" module-label="财务" route-section=""
      description="笔译、口译、标注和招聘共用。可按栏目查看和维护计价、结算、开票与收款流程。" />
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
import RouteSectionNavigation from '@/components/common/RouteSectionNavigation.vue'
import FinanceWorkflowHelp from '@/components/common/FinanceWorkflowHelp.vue'
import RevenueStatisticsDialog from '@/components/common/RevenueStatisticsDialog.vue'

const BusinessFinanceLedgerDialog=defineAsyncComponent(()=>import('@/components/common/BusinessFinanceLedgerDialog.vue'))
const FinanceInvoiceWorkspace=defineAsyncComponent(()=>import('@/components/common/FinanceInvoiceWorkspace.vue'))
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
]
const sections = [
  ...projectTypes.map(type => ({ path: `/finance-management/${type.value}`, label: type.label })),
  { path: '/finance-management/notices', label: '财务须知' },
]
const views = {
  annotation:defineAsyncComponent(()=>import('./BusinessFinance.vue')),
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
:global(.main-content:has(.finance-workspace)) { padding-bottom: 0; }
</style>
