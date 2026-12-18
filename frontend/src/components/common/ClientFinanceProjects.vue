<template>
  <el-card shadow="never" class="client-finance-projects" :class="{ folded: !expanded }">
    <template #header>
      <SectionToggleTitle :expanded="expanded" @toggle="toggleProjects(true)">
        <strong>{{ financeAmountModules[module] }}项目</strong>
      </SectionToggleTitle>
    </template>
    <div v-show="expanded" class="project-sections">
      <el-empty v-if="!canRead" :description="'暂无' + financeAmountModules[module] + '项目财务查看权限'" />
      <template v-else>
        <section>
          <SectionToggleTitle :expanded="listOpen" @toggle="toggleProjects(false)">
            <strong>客户项目</strong>
          </SectionToggleTitle>
          <div v-show="listOpen" class="project-list">
            <component v-if="requested" :is="listComponent" ref="list" :key="module + ':' + clientId"
              v-bind="listProps" :client-id="clientId" client-scope embedded-projects />
          </div>
        </section>
        <section>
          <SectionToggleTitle :expanded="summaryOpen" @toggle="summaryOpen = !summaryOpen">
            <strong>客户金额小计</strong>
          </SectionToggleTitle>
          <div v-if="summaryOpen" v-loading="!summary || summary.loading" class="amount-summary">
            <el-alert v-if="summary?.error" type="error" :closable="false" :title="summary.error">
              <el-button link type="primary" @click="list.reloadProjects()">重试</el-button>
            </el-alert>
            <template v-else-if="summary && !summary.loading">
              <p>当前筛选共 {{ summary.projectCount || 0 }} 个{{ module === 'translation' ? '母订单，子订单不重复计入' : '项目' }}，按币种分别汇总全部匹配结果。</p>
              <el-table :data="amountRows" row-key="currency" border empty-text="暂无客户金额">
                <el-table-column prop="currency" label="币种" min-width="90" />
                <el-table-column prop="excl" label="不含税金额" min-width="135" align="right" />
                <el-table-column prop="incl" label="含税金额" min-width="135" align="right" />
                <el-table-column v-if="summary.billingTotals" prop="billing" label="计费金额" min-width="135" align="right" />
              </el-table>
              <p v-if="summary.incomplete && module === 'translation'">部分订单缺少数量或单价，小计仅包含已计算的金额。</p>
              <p v-else-if="summary.incomplete">{{ summary.incomplete }} 个项目尚未填写计费金额。</p>
              <p v-if="summary.missingTotals?.excl_tax || summary.missingTotals?.incl_tax">未填写的对应税口径金额不参与小计，不视为零税率。</p>
            </template>
          </div>
        </section>
      </template>
    </div>
  </el-card>
</template>

<script setup>
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { financeAmountModules, formatFinanceSubtotal } from '@/utils/financeAmountDisplay'
import SectionToggleTitle from './SectionToggleTitle.vue'

const props = defineProps({
  module: { type: String, required: true },
  clientId: { type: [String, Number], required: true },
  canReadStatements: Boolean,
  revision: Number,
})
const translation = defineAsyncComponent(() => import('@/views/project/translation/CustomerFinance.vue'))
const interpretation = defineAsyncComponent(() => import('@/views/project/interpretation/CustomerFinance.vue'))
const otherProjects = defineAsyncComponent(() => import('@/views/project/ProjectCustomerFinance.vue'))
const listComponent = computed(() => ({ translation, interpretation }[props.module] || otherProjects))
const listProps = computed(() => listComponent.value === otherProjects ? { module: props.module } : {})
// 口译的客户范围列表沿用客户权限，项目操作仍由口译列表单独控制。
const canRead = computed(() => Boolean(props.clientId) && (props.canReadStatements || props.module === 'interpretation'))
const expanded = ref(false)
const listOpen = ref(false)
const summaryOpen = ref(false)
const requested = ref(false)
const list = ref()
const summary = computed(() => list.value?.clientSummary)

async function toggleProjects(outer) {
  const target = outer ? expanded : listOpen
  if (expanded.value && listOpen.value && list.value?.flushTableEdits && !await list.value.flushTableEdits()) return
  target.value = !target.value
}

// 首次展开任一子区才挂载列表，之后保留其筛选、分页和编辑状态。小计直接读取同一次跨页查询。
const visible = computed(() => canRead.value && expanded.value && (listOpen.value || summaryOpen.value))
let loadedRevision
watch(() => [props.clientId, props.module, canRead.value], () => {
  expanded.value = listOpen.value = summaryOpen.value = requested.value = false
})
watch([visible, () => props.revision], ([show, revision]) => {
  if (!show) return
  if (!requested.value) requested.value = true
  else if (revision !== loadedRevision) list.value?.reloadProjects()
  loadedRevision = revision
})
const amountRows = computed(() => {
  const { totalsExclTax: excl, totalsInclTax: incl, billingTotals: billing } = summary.value || {}
  const currencies = new Set([excl, incl, billing].flatMap(amounts => Object.keys(amounts || {})))
  return [...currencies].map(currency => ({
    currency,
    excl: formatFinanceSubtotal(excl?.[currency], props.module, '-', props.clientId),
    incl: formatFinanceSubtotal(incl?.[currency], props.module, '-', props.clientId),
    billing: formatFinanceSubtotal(billing?.[currency], props.module, '-', props.clientId),
  }))
})
</script>

<style scoped>
.client-finance-projects.folded > :deep(.el-card__body) { display: none; }
.client-finance-projects.folded > :deep(.el-card__header) { border-bottom: none; }
.project-sections { display: grid; gap: 12px; }
.project-sections > section { min-width: 0; padding: 12px; border: 1px solid var(--el-border-color-light); border-radius: 6px; }
.project-list, .amount-summary { margin-top: 12px; }
.amount-summary { min-height: 72px; }
.amount-summary p { margin: 8px 0; color: var(--el-text-color-secondary); font-size: 13px; line-height: 1.6; }
.project-list > :deep(.el-card) { border: 0; }
.project-list > :deep(.el-card > .el-card__header) { padding: 0 0 12px; }
.project-list > :deep(.el-card > .el-card__body) { padding: 12px 0 0; }
</style>
