<template>
  <section
    ref="overviewPanelRef"
    class="talent-overview-panel"
    :class="{ 'is-fallback-fullscreen': fallbackFullscreen }"
  >
    <el-card class="common-page-card talent-overview-card compact-list-card">
      <template #header>
        <div class="card-header">
          <div class="title-block">
            <span class="page-title">人才概览</span><span v-if="poolLoading" role="status">更新中…</span>
            <span class="page-subtitle">
              语种与方言资源快照，共 {{ filteredRows.length }} 项<span v-if="hasActiveFilters">（全部 {{ displayedRows.length }} 项）</span>
            </span>
            <span v-if="updatedAt" class="update-meta">
              最近由 {{ updatedByName || '未知用户' }} 编辑于 {{ formatDateTimeMinute(updatedAt) }}
            </span>
          </div>
          <div class="header-actions">
            <TalentOverviewColumnSettings v-if="overviewColumns.length && !editing" :columns="configurableColumns" :defaults="defaultColumnKeys" @change="selectedColumnKeys = $event" />
            <el-button v-if="hasActiveFilters" @click="clearAllFilters">清空筛选</el-button>
            <el-button :loading="poolLoading" :disabled="editing || loading || saving" @click="fetchPoolStatistics">刷新总库统计</el-button>
            <el-button :icon="FullScreen" @click="toggleFullscreen">
              {{ fullscreenActive ? '退出全屏' : '全屏显示' }}
            </el-button>
            <template v-if="editing">
              <el-button :icon="Plus" @click="addRow">新增行</el-button>
              <el-button :icon="Plus" @click="openAddColumn">新增列</el-button>
              <el-button :disabled="saving" @click="cancelEditing">取消</el-button>
              <el-button type="primary" :loading="saving" :disabled="!isDirty" @click="saveOverview">
                保存
              </el-button>
            </template>
            <el-button v-else-if="canWrite" type="primary" :icon="Edit" :disabled="loading || poolLoading" @click="startEditing">
              编辑
            </el-button>
          </div>
        </div>
      </template>

      <TalentResourceNav />

      <div class="overview-note">
        合计为原表各单元格相加，不代表去重后的人才人数；空白表示原表未填写，明确的零保留显示为 0。
        <template v-if="editing"> 当前为编辑模式，修改将在点击“保存”后统一生效。</template>
      </div>
      <CollapsibleHint><div class="overview-note">展开语种可管理多个企微项目大群。项目群人数单独汇总，未去重，各群统计日期可能不同；不计入原表合计或人才总库人数。</div></CollapsibleHint>

      <div class="overview-note pool-statistics-note" v-loading="poolLoading">
        <strong>人才总库自动统计：</strong>
        <template v-if="poolStatistics">
          共 {{ formatTalentCount(poolStatistics.totalPeople) }} 人，已登记语言 {{ formatTalentCount(poolStatistics.withLanguagePeople) }} 人，
          未登记语言 {{ formatTalentCount(poolStatistics.withoutLanguagePeople) }} 人。
        </template>
        <span v-else>统计暂不可用，请刷新重试。</span>
        按档案 ID 去重，同一人多语种分别计数（含母语、外语、方言/少数民族语，不限熟练度及人才状态）；不计入原表合计。
        总库新增语种会在打开概览或刷新统计时自动补行，来源列留空，可按实际来源填写。
        英语母语者同时计入英语行；底部为当前筛选行的人次相加，不是去重人数。
        <el-popover title="人才筛选" v-if="poolStatistics?.unmatched?.length" trigger="click" placement="bottom-start" :width="360">
          <template #reference><el-button link type="warning">语种数据待核对（{{ poolStatistics.unmatched.length }}）</el-button></template>
          <CollapsibleHint><p>以下登记含历史占位名称或别名冲突，请先在共享语种目录核对，修正后刷新统计即可自动对应。</p></CollapsibleHint>
          <el-table :data="poolStatistics.unmatched" max-height="320" size="small">
            <el-table-column prop="language" label="语种/方言" />
            <el-table-column prop="peopleCount" label="总库人数" width="100" />
          </el-table>
        </el-popover>
      </div>

      <el-table
        ref="overviewTableRef"
        :data="pagedRows"
        v-loading="loading || saving"
        row-key="overviewKey"
        border
        stripe
        show-summary
        :summary-method="summaryMethod"
        :height="tableHeight"
        class="overview-table"
      >
<OrderedTableColumns settings-key="talent-overview">
        <el-table-column type="expand" width="52" fixed="left">
          <template #default="{ row }">
            <TalentOverviewWecomGroups v-if="tableRows.some(item => item.overviewKey === row.overviewKey)" :overview-key="row.overviewKey" :language="row.language" :writable="canWrite && !editing" @changed="refreshGroupSummaries" />
            <p v-else class="overview-note">请先保存新增语种行，再管理企微项目大群。</p>
          </template>
        </el-table-column>
        <el-table-column column-key="language" v-if="editing || isColumnVisible('language')" prop="language" label="语种/方言" width="190" fixed="left" show-overflow-tooltip>
          <template #header>
            <ConfiguredColumnHeaderFilter
              v-model="filterValues.language"
              :definition="languageFilterDefinition"
            />
          </template>
          <template #default="{ row }">
            <span>{{ row.language }}</span>
          </template>
        </el-table-column>

        <el-table-column column-key="updatedAt" v-if="editing || isColumnVisible('updatedAt')" prop="updatedAt" label="更新日期" width="132" fixed="left" align="center">
          <template #header>
            <ConfiguredColumnHeaderFilter
              v-model="filterValues.updatedAt"
              :definition="updatedAtFilterDefinition"
            />
          </template>
          <template #default="{ row }">
            <el-date-picker
              v-if="isActive(`row:${row.overviewKey}:updatedAt`)"
              :ref="captureActiveEditor"
              v-model="row.updatedAt"
              type="date"
              value-format="YYYY-MM-DD"
              size="small"
              clearable
              @change="finishActiveEditor"
              @keydown.esc.prevent="cancelActiveEditor"
            />
            <button
              v-else-if="editing"
              type="button"
              class="editable-cell editable-cell--center"
              @click="activateEditor(`row:${row.overviewKey}:updatedAt`, row.updatedAt, value => { row.updatedAt = value })"
            >
              {{ row.updatedAt || '点击填写' }}
            </button>
            <span v-else>{{ row.updatedAt || '' }}</span>
          </template>
        </el-table-column>

        <el-table-column v-if="editing || isColumnVisible('poolPeopleCount')" column-key="poolPeopleCount" label="人才总库 · 自动统计" header-align="center">
          <el-table-column prop="poolPeopleCount" label="总库人数" width="140" align="right" class-name="pool-statistics-cell">
            <template #header>
              <ConfiguredColumnHeaderFilter v-model="poolCountFilter" :definition="poolCountFilterDefinition" />
            </template>
            <template #default="{ row }">{{ poolStatistics ? formatTalentCount(poolCounts[row.overviewKey] || 0) : '—' }}</template>
          </el-table-column>
        </el-table-column>

        <el-table-column column-key="wecomGroupCounts" v-if="!editing && isColumnVisible('wecomGroupCounts')" prop="wecomGroupCounts" label="项目群（已建/未建）" width="175" align="center">
          <template #default="{ row }">{{ row.wecomSummary?.builtGroupCount || 0 }} / {{ row.wecomSummary?.unbuiltGroupCount || 0 }}</template>
        </el-table-column>
        <el-table-column column-key="wecomPeopleCount" v-if="!editing && isColumnVisible('wecomPeopleCount')" prop="wecomPeopleCount" label="项目群人数（未去重）" width="190" align="right">
          <template #default="{ row }">{{ formatOverviewCount(row.wecomSummary?.peopleCountTotal) }}<small class="wecom-count-coverage">已登记 {{ row.wecomSummary?.recordedGroupCount || 0 }}/{{ row.wecomSummary?.builtGroupCount || 0 }} 群</small></template>
        </el-table-column>
        <el-table-column column-key="wecomStatisticsDate" v-if="!editing && isColumnVisible('wecomStatisticsDate')" prop="wecomStatisticsDate" label="项目群最新统计日期" width="175">
          <template #default="{ row }">{{ formatOverviewDate(row.wecomSummary?.latestStatisticsDate) }}</template>
        </el-table-column>

        <el-table-column
          v-for="group in orderedColumnGroups"
          :column-key="group.orderKey"
          :key="group.key"
          :label="group.label"
          header-align="center"
        >
          <el-table-column
            v-for="column in group.columns"
            :key="column.key"
            :prop="`counts.${column.key}`"
            :column-key="`source:${column.key}`"
            :width="column.width"
            align="right"
            header-align="center"
          >
            <template #header>
              <ConfiguredColumnHeaderFilter
                :definition="countFilterDefinitions[column.key]"
                :model-value="filterValues.counts[column.key] || []"
                @update:model-value="filterValues.counts[column.key] = $event"
              >
                <template #label>
                  <el-input
                    v-if="isActive(`column:${column.key}`)"
                    :ref="captureActiveEditor"
                    v-model="column.label"
                    size="small"
                    maxlength="100"
                    @blur="finishActiveEditor"
                    @keydown.enter.prevent="finishActiveEditor"
                    @keydown.esc.prevent="cancelActiveEditor"
                  />
                  <button
                    v-else-if="editing"
                    type="button"
                    class="editable-header"
                    @click="activateEditor(`column:${column.key}`, column.label, value => { column.label = value })"
                  >
                    {{ column.label || '点击填写' }}
                  </button>
                  <span v-else>{{ column.label }}</span>
                </template>
              </ConfiguredColumnHeaderFilter>
            </template>
            <template #default="{ row }">
              <el-input-number
                v-if="isActive(`row:${row.overviewKey}:count:${column.key}`)"
                :ref="captureActiveEditor"
                v-model="row.counts[column.key]"
                :controls="false"
                :min="0"
                :max="2147483647"
                :precision="0"
                size="small"
                @blur="finishActiveEditor"
                @keydown.enter.prevent="finishActiveEditor"
                @keydown.esc.prevent="cancelActiveEditor"
              />
              <button
                v-else-if="editing"
                type="button"
                class="editable-cell editable-cell--number"
                @click="activateEditor(`row:${row.overviewKey}:count:${column.key}`, row.counts[column.key], value => { row.counts[column.key] = value })"
              >
                {{ formatTalentCount(row.counts[column.key]) || '空' }}
              </button>
              <span v-else>{{ formatTalentCount(row.counts[column.key]) }}</span>
            </template>
          </el-table-column>
        </el-table-column>

        <el-table-column v-if="editing" width="98" fixed="right" align="center">
          <template #header>
            <el-button type="primary" link :icon="Plus" @click="openAddColumn">新增列</el-button>
          </template>
          <template #default><span class="structure-placeholder">—</span></template>
        </el-table-column>

        <el-table-column column-key="rowTotal" v-if="editing || isColumnVisible('rowTotal')" prop="rowTotal" label="原表合计" width="112" fixed="right" align="right" header-align="center">
          <template #header>
            <ConfiguredColumnHeaderFilter
              v-model="filterValues.rowTotal"
              :definition="rowTotalFilterDefinition"
              placement="bottom-end"
            />
          </template>
          <template #default="{ row }">{{ formatTalentCount(calculateTalentRowTotal(row, displayedColumns)) }}</template>
        </el-table-column>
        <el-table-column label="详情" width="108" fixed="right">
          <template #default="{ row }"><TalentOverviewManagementDetail v-if="tableRows.some(item => item.overviewKey === row.overviewKey)" :overview-key="row.overviewKey" :language="row.language" :reload-token="groupReloadToken" /></template>
        </el-table-column>
        <el-table-column v-if="!editing" label="操作" width="108" fixed="right">
          <template #default="{ row }"><el-button link type="primary" @click="overviewTableRef?.toggleRowExpansion(row)">管理群</el-button></template>
        </el-table-column>

        <template v-if="editing" #append>
          <button type="button" class="add-row-button" @click="addRow">
            <el-icon><Plus /></el-icon>
            新增行
          </button>
        </template>
      </OrderedTableColumns>
</el-table>
      <el-pagination v-model:current-page="pagination.page" v-model:page-size="pagination.limit" :page-sizes="[10,20,50]" :total="filteredRows.length" layout="total, sizes, prev, pager, next, jumper" class="pagination" @current-change="handlePageChange" @size-change="handlePageSizeChange" />
    </el-card>

    <DraggableFormDialog
      v-model="addRowVisible"
      title="新增人才概览语种行"
      width="min(520px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      @closed="resetAddRowForm"
    >
      <AppForm ref="addRowFormRef" :model="addRowForm" :rules="addRowRules" label-width="96px">
        <el-form-item label="语种/方言" prop="languageId">
          <el-select v-model="addRowForm.languageId" filterable placeholder="从共享语种目录选择" style="width: 100%">
            <el-option v-for="item in availableLanguages" :key="item.id" :label="item.label" :value="item.id" />
          </el-select>
        </el-form-item>
      </AppForm>
      <CollapsibleHint><p class="overview-note">目录中没有所需语种时，请先在语种/方言设置中新增，再返回选择。</p></CollapsibleHint>
      <template #footer>
        <el-button @click="addRowVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmAddRow">确定</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="addColumnVisible"
      title="新增人才来源列"
      width="min(520px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      @closed="resetAddColumnForm"
    >
      <AppForm ref="addColumnFormRef" :model="addColumnForm" :rules="addColumnRules" label-width="96px">
        <el-form-item label="列名称" prop="label">
          <el-input v-model="addColumnForm.label" maxlength="100" placeholder="请输入来源列名称" />
        </el-form-item>
        <el-form-item label="所属分组" prop="group">
          <el-radio-group v-model="addColumnForm.group">
            <el-radio value="sheet">人才资料表</el-radio>
            <el-radio value="wecom">企业微信</el-radio>
          </el-radio-group>
        </el-form-item>
      </AppForm>
      <template #footer>
        <el-button @click="addColumnVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmAddColumn">确定</el-button>
      </template>
    </DraggableFormDialog>
  </section>
</template>

<script setup>
import { createUuid } from '@/utils/uuid'
import { useFilterSession } from '@/composables/useFilterSession'


import { listResultTicket } from '@/utils/listResultCache'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
import OrderedTableColumns from '@/components/common/OrderedTableColumns.vue'
import { useTableColumnOrder } from '@/composables/useTableColumnOrder'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Edit, FullScreen, Plus } from '@element-plus/icons-vue'
import AppForm from '@/components/common/AppForm.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import { getTalentOverview, getTalentPoolStatistics, saveTalentOverview } from '@/api/talents'
import { getProjectLanguages } from '@/api/projectLanguages'
import TalentResourceNav from '@/views/resource/components/TalentResourceNav.vue'
import TalentOverviewWecomGroups from '@/views/resource/components/TalentOverviewWecomGroups.vue'
import TalentOverviewManagementDetail from '@/views/resource/components/TalentOverviewManagementDetail.vue'
import TalentOverviewColumnSettings from '@/views/resource/components/TalentOverviewColumnSettings.vue'
import { formatOverviewDate, formatOverviewCount } from '@/utils/talentOverviewWecom'
import { hasPermission } from '@/utils/permission'
import { formatDateTimeMinute } from '@/utils/dateTime'
import { isBlankFilter, isBlankValue } from '@/utils/listFieldFilters'
import {
  appendTalentOverviewColumn,
  appendTalentOverviewRow,
  calculateTalentColumnTotals,
  calculateTalentGrandTotal,
  calculateTalentRowTotal,
  cloneTalentOverview,
  filterTalentOverviewRows,
  formatTalentCount,
  matchesTalentOverviewFilter,
} from '@/utils/talentOverview'

const overviewPanelRef = ref(null)
const overviewTableRef = ref(null)
const loading = ref(false)
const poolLoading = ref(false)
const poolStatistics = ref(null)
const poolCountFilter = ref([])
const poolCounts = computed(() => Object.fromEntries((poolStatistics.value?.rows || []).map(row => [row.overviewKey, row.peopleCount])))
const poolCountFilterDefinition = computed(() => ({
  key: 'poolPeopleCount', label: '总库人数', type: 'select', headerWidth: 260,
  options: buildFilterOptions(displayedRows.value.map(row => poolStatistics.value ? (poolCounts.value[row.overviewKey] || 0) : null), formatTalentCount),
}))
const saving = ref(false)
const editing = ref(false)
const tableRows = ref([])
const overviewColumns = ref([])
const groupReloadToken = ref(0)
const defaultColumnKeys = ['language', 'poolPeopleCount', 'rowTotal', 'wecomGroupCounts', 'wecomPeopleCount', 'wecomStatisticsDate']
const selectedColumnKeys = ref([...defaultColumnKeys])
const isColumnVisible = key => selectedColumnKeys.value.includes(key)
const configurableColumns = computed(() => [
  { key: 'language', label: '语种/方言' }, { key: 'updatedAt', label: '原表更新日期' },
  { key: 'poolPeopleCount', label: '总库人数' }, { key: 'rowTotal', label: '原表合计' },
  { key: 'wecomGroupCounts', label: '项目群（已建/未建）' },
  { key: 'wecomPeopleCount', label: '项目群人数（未去重）' },
  { key: 'wecomStatisticsDate', label: '项目群最新统计日期' },
  ...overviewColumns.value.map(column => ({ key: `source:${column.key}`, label: column.label })),
])
const draftRows = ref([])
const draftColumns = ref([])
const revision = ref(1)
const updatedAt = ref(null)
const updatedByName = ref('')
const draftBaseline = ref('')
const activeEditorKey = ref('')
const activeEditorOriginal = ref(null)
const activeEditorSetter = ref(null)
const activeEditorRef = ref(null)
const nativeFullscreen = ref(false)
const fallbackFullscreen = ref(false)
const addColumnVisible = ref(false)
const addRowVisible = ref(false)
const addRowFormRef = ref(null)
const addRowForm = reactive({ languageId: '' })
const languageOptions = ref([])
const addColumnFormRef = ref(null)
const addColumnForm = reactive({ label: '', group: 'sheet' })
const filterValues = reactive({ language: [], updatedAt: [], rowTotal: [], counts: {} })
useFilterSession("views/resource/TalentOverview.vue", { filterValues })


const groupLabels = { sheet: '人才资料表', wecom: '企业微信来源' }
const canWrite = computed(() => hasPermission(['talents:write', 'translators:write']))
const displayedRows = computed(() => editing.value ? draftRows.value : tableRows.value)
const invalidOverviewLanguageLabels = new Set(['中', '英', '无'])
const availableLanguages = computed(() => languageOptions.value.filter(item => (
  !item.talentOverviewKey
  && !invalidOverviewLanguageLabels.has(item.label)
  && !draftRows.value.some(row => row.language === item.label)
)))
const displayedColumns = computed(() => editing.value ? draftColumns.value : overviewColumns.value)
const filteredRows = computed(() => filterTalentOverviewRows(
  displayedRows.value,
  displayedColumns.value,
  filterValues,
).filter(row => matchesTalentOverviewFilter(
  poolCountFilter.value, poolStatistics.value ? (poolCounts.value[row.overviewKey] || 0) : null,
)))
const pagination=reactive({page:1,limit:20})
const pagedRows=computed(()=>filteredRows.value.slice((pagination.page-1)*pagination.limit,pagination.page*pagination.limit))
watch([filterValues,poolCountFilter,editing],()=>{pagination.page=1},{deep:true,flush:'sync'})
watch(()=>filteredRows.value.length,total=>{pagination.page=Math.min(pagination.page,Math.max(1,Math.ceil(total/pagination.limit)))},{flush:'sync'})
function handlePageChange(){finishActiveEditor();overviewTableRef.value?.setScrollTop?.(0)}
function handlePageSizeChange(){pagination.page=1;handlePageChange()}
const columnGroups = computed(() => Object.entries(groupLabels).map(([key, label]) => ({
  key,
  label,
  columns: displayedColumns.value.filter(column => column.group === key && (editing.value || isColumnVisible(`source:${column.key}`))),
})).filter(group => group.columns.length))
const { custom: hasColumnOrder } = useTableColumnOrder('talent-overview')
const orderedColumnGroups = computed(() => hasColumnOrder.value && !editing.value
  ? columnGroups.value.flatMap(group => group.columns.map(column => ({ ...group, key: `source:${column.key}`, orderKey: `source:${column.key}`, columns: [column] })))
  : columnGroups.value)
const draftSignature = computed(() => JSON.stringify({ columns: draftColumns.value, rows: draftRows.value }))
const isDirty = computed(() => editing.value && draftSignature.value !== draftBaseline.value)
const fullscreenActive = computed(() => nativeFullscreen.value || fallbackFullscreen.value)
const tableHeight = computed(() => fullscreenActive.value ? 'calc(100vh - 374px)' : 'calc(100vh - 376px)')
const liveColumnTotals = computed(() => calculateTalentColumnTotals(filteredRows.value, displayedColumns.value))
const liveGrandTotal = computed(() => calculateTalentGrandTotal(filteredRows.value, displayedColumns.value))
const hasActiveFilters = computed(() => [poolCountFilter.value, filterValues.language, filterValues.updatedAt,
  filterValues.rowTotal, ...Object.values(filterValues.counts)].some(value => isBlankFilter(value) || value?.length))


function buildFilterOptions(values, formatter = value => String(value)) {
  const uniqueValues = new Map()
  values.filter(value => !isBlankValue(value)).forEach(value => {
    uniqueValues.set(`${typeof value}:${String(value)}`, value)
  })
  return [...uniqueValues.values()]
    .sort((left, right) => {
      if (typeof left === 'number' && typeof right === 'number') return left - right
      return String(left).localeCompare(String(right), 'zh-CN', { numeric: true })
    })
    .map(value => ({
      value,
      label: formatter(value),
    }))
}

const languageFilterDefinition = computed(() => ({
  key: 'language',
  label: '语种/方言',
  type: 'select',
  headerWidth: 300,
  options: buildFilterOptions(displayedRows.value.map(row => row.language)),
}))
const updatedAtFilterDefinition = computed(() => ({
  key: 'updatedAt',
  label: '更新日期',
  type: 'select',
  headerWidth: 280,
  options: buildFilterOptions(displayedRows.value.map(row => row.updatedAt)),
}))
const countFilterDefinitions = computed(() => Object.fromEntries(displayedColumns.value.map(column => [
  column.key,
  {
    key: column.key,
    label: column.label,
    type: 'select',
    headerWidth: 260,
    options: buildFilterOptions(
      displayedRows.value.map(row => row.counts?.[column.key]),
      formatTalentCount,
    ),
  },
])))
const rowTotalFilterDefinition = computed(() => ({
  key: 'rowTotal',
  label: '合计',
  type: 'select',
  headerWidth: 260,
  options: buildFilterOptions(
    displayedRows.value.map(row => calculateTalentRowTotal(row, displayedColumns.value)),
    formatTalentCount,
  ),
}))

const addColumnRules = {
  label: [
    { required: true, message: '请输入列名称', trigger: 'blur' },
    { max: 100, message: '列名称不能超过 100 个字符', trigger: 'blur' },
  ],
  group: [{ required: true, message: '请选择所属分组', trigger: 'change' }],
}
const addRowRules = {
  languageId: [{ required: true, message: '请选择共享语种目录中的语种/方言', trigger: 'change' }],
}

const uuid = createUuid

function todayValue() {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
    timeZone: 'Asia/Hong_Kong', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(new Date()).filter(item => item.type !== 'literal').map(item => [item.type, item.value]))
  return `${parts.year}-${parts.month}-${parts.day}`
}

function applyOverview(result) {
  overviewColumns.value = result.columns || []
  tableRows.value = result.rows || []
  revision.value = result.revision || 1
  updatedAt.value = result.updatedAt || null
  updatedByName.value = result.updatedByName || ''
}

async function fetchOverview() {
  loading.value = true
  try {
    const cached = listResultTicket('talent-overview').read()
    if (cached) { poolStatistics.value = cached; applyOverview(cached.overview); loading.value = false }
    await fetchPoolStatistics()
    if (!poolStatistics.value) applyOverview(await getTalentOverview())
  } catch (error) {
    ElMessage.error(error?.detail || '人才概览加载失败')
  } finally {
    loading.value = false
  }
}

let groupSummarySequence = 0
async function refreshGroupSummaries() {
  const seq = ++groupSummarySequence
  try {
    const result = await getTalentOverview()
    if (seq !== groupSummarySequence) return
    groupReloadToken.value++
    if (editing.value) return
    applyOverview(result)
  } catch { ElMessage.error('群已保存，但概览汇总刷新失败，请刷新页面') }
}

async function fetchPoolStatistics() {
  if (poolLoading.value) return
  poolLoading.value = true
  try {
    const ticket = listResultTicket('talent-overview')
    const result = await getTalentPoolStatistics()
    ticket.write(result)
    poolStatistics.value = result
    // 同一次响应更新语种行、修订号与人数，刷新时也能看到新补齐的行。
    if (!editing.value && poolStatistics.value.overview) applyOverview(poolStatistics.value.overview)
  } catch (error) {
    if ([401, 403].includes(error.response?.status)) {
      poolStatistics.value = null
      tableRows.value = []
    }
    ElMessage.error('人才总库统计加载失败，请刷新重试')
  } finally {
    poolLoading.value = false
  }
}

async function startEditing() {
  loading.value = true
  try { applyOverview(await getTalentOverview()) }
  catch { ElMessage.error('获取最新概览失败，请重试'); return }
  finally { loading.value = false }
  const cloned = cloneTalentOverview(overviewColumns.value, tableRows.value)
  draftColumns.value = cloned.columns
  draftRows.value = cloned.rows
  draftBaseline.value = JSON.stringify(cloned)
  editing.value = true
}

async function confirmDiscard() {
  if (!isDirty.value) return true
  try {
    await ElMessageBox.confirm('当前人才概览存在未保存修改，确定放弃吗？', '未保存修改', {
      type: 'warning', confirmButtonText: '放弃修改', cancelButtonText: '继续编辑',
    })
    return true
  } catch {
    return false
  }
}

async function cancelEditing() {
  if (!await confirmDiscard()) return
  finishActiveEditor()
  editing.value = false
  draftColumns.value = []
  draftRows.value = []
}

function validateDraft() {
  const columns = draftColumns.value.map(column => column.label.trim())
  const languages = draftRows.value.map(row => row.language.trim())
  if (columns.some(label => !label)) return '来源列名称不能为空'
  if (languages.some(label => !label)) return '语种/方言不能为空'
  if (new Set(columns.map(label => label.toLocaleLowerCase())).size !== columns.length) return '来源列名称不能重复'
  if (new Set(languages.map(label => label.toLocaleLowerCase())).size !== languages.length) return '语种/方言名称不能重复'
  draftColumns.value.forEach((column, index) => { column.label = columns[index] })
  draftRows.value.forEach((row, index) => { row.language = languages[index] })
  return ''
}

async function saveOverview() {
  finishActiveEditor()
  const validationError = validateDraft()
  if (validationError) return ElMessage.warning(validationError)
  if (saving.value) return
  saving.value = true
  try {
    const result = await saveTalentOverview({
      expectedRevision: revision.value,
      columns: draftColumns.value,
      rows: draftRows.value,
    })
    applyOverview(result)
    await fetchPoolStatistics()
    editing.value = false
    draftColumns.value = []
    draftRows.value = []
    ElMessage.success('人才概览已保存')
  } catch (error) {
    if (error?.response?.status === 409) {
      try {
        await ElMessageBox.confirm(
          '人才概览已被其他人更新。重新加载会放弃当前草稿，是否加载最新数据？',
          '保存冲突',
          { type: 'warning', confirmButtonText: '重新加载', cancelButtonText: '保留草稿' },
        )
        editing.value = false
        await fetchOverview()
      } catch {
        // 用户选择保留当前草稿，便于人工核对后再处理。
      }
    } else {
      ElMessage.error(error?.detail || '人才概览保存失败')
    }
  } finally {
    saving.value = false
  }
}

function isActive(key) {
  return activeEditorKey.value === key
}

function activateEditor(key, value, setter) {
  if (!editing.value) return
  finishActiveEditor()
  activeEditorKey.value = key
  activeEditorOriginal.value = value
  activeEditorSetter.value = setter
  nextTick(() => activeEditorRef.value?.focus?.())
}

function captureActiveEditor(element) {
  if (element) activeEditorRef.value = element
}

function finishActiveEditor() {
  activeEditorKey.value = ''
  activeEditorOriginal.value = null
  activeEditorSetter.value = null
  activeEditorRef.value = null
}

function cancelActiveEditor() {
  activeEditorSetter.value?.(activeEditorOriginal.value)
  finishActiveEditor()
}

function openAddColumn() {
  finishActiveEditor()
  addColumnVisible.value = true
}

function resetAddColumnForm() {
  Object.assign(addColumnForm, { label: '', group: 'sheet' })
  addColumnFormRef.value?.clearValidate?.()
}

async function confirmAddColumn() {
  const valid = await addColumnFormRef.value?.validate().catch(() => false)
  if (!valid) return
  const label = addColumnForm.label.trim()
  if (draftColumns.value.some(column => column.label.trim().toLocaleLowerCase() === label.toLocaleLowerCase())) {
    return ElMessage.warning('来源列名称不能重复')
  }
  const next = appendTalentOverviewColumn(draftColumns.value, draftRows.value, {
    key: `col-${uuid()}`,
    label,
    group: addColumnForm.group,
    width: 120,
  })
  draftColumns.value = next.columns
  draftRows.value = next.rows
  addColumnVisible.value = false
}

function clearOverviewFilters() {
  filterValues.language = []
  filterValues.updatedAt = []
  filterValues.rowTotal = []
  filterValues.counts = {}
}

function clearAllFilters() {
  poolCountFilter.value = []
  clearOverviewFilters()
}

async function addRow() {
  finishActiveEditor()
  try {
    languageOptions.value = await getProjectLanguages()
    addRowVisible.value = true
  } catch (error) {
    ElMessage.error(error?.detail || '共享语种目录加载失败')
  }
}

function resetAddRowForm() {
  addRowForm.languageId = ''
  addRowFormRef.value?.clearValidate?.()
}

async function confirmAddRow() {
  const valid = await addRowFormRef.value?.validate().catch(() => false)
  if (!valid) return
  const selected = availableLanguages.value.find(item => item.id === addRowForm.languageId)
  if (!selected) return ElMessage.warning('请选择尚未关联人才概览的语种/方言')
  const overviewKey = `row-${uuid()}`
  draftRows.value = appendTalentOverviewRow(draftRows.value, draftColumns.value, {
    overviewKey,
    language: selected.label,
    languageId: selected.id,
    aliases: [],
    updatedAt: todayValue(),
  })
  addRowVisible.value = false
  if (!filteredRows.value.some(row => row.overviewKey === overviewKey)) clearOverviewFilters()
  pagination.page=Math.max(1,Math.ceil(filteredRows.value.length/pagination.limit))
  await nextTick()
  overviewTableRef.value?.setScrollTop?.(Number.MAX_SAFE_INTEGER)
}

function summaryMethod({ columns }) {
  return columns.map(column => {
    if (column.property === 'wecomPeopleCount') {
      const values = filteredRows.value.map(row => row.wecomSummary?.peopleCountTotal).filter(value => value !== null && value !== undefined)
      return values.length ? `${formatOverviewCount(values.reduce((sum, value) => sum + value, 0))} 人次` : '-'
    }
    if (column.property === 'wecomGroupCounts') {
      const built = filteredRows.value.reduce((sum, row) => sum + (row.wecomSummary?.builtGroupCount || 0), 0)
      const unbuilt = filteredRows.value.reduce((sum, row) => sum + (row.wecomSummary?.unbuiltGroupCount || 0), 0)
      return `${built} / ${unbuilt}`
    }
    if (column.property === 'poolPeopleCount') return poolStatistics.value
      ? `${formatTalentCount(filteredRows.value.reduce((sum, row) => sum + (poolCounts.value[row.overviewKey] || 0), 0))} 人次`
      : '—'
    if (column.property === 'language') return '合计'
    if (column.property === 'updatedAt') return ''
    if (column.property === 'rowTotal') return formatTalentCount(liveGrandTotal.value)
    const key = column.property?.replace(/^counts\./, '')
    return key && displayedColumns.value.some(item => item.key === key)
      ? formatTalentCount(liveColumnTotals.value[key])
      : ''
  })
}

async function toggleFullscreen() {
  if (fallbackFullscreen.value) {
    fallbackFullscreen.value = false
    return
  }
  if (document.fullscreenElement) {
    await document.exitFullscreen()
    return
  }
  if (!overviewPanelRef.value?.requestFullscreen) {
    fallbackFullscreen.value = true
    return
  }
  try {
    await overviewPanelRef.value.requestFullscreen()
    if (!document.fullscreenElement) fallbackFullscreen.value = true
  } catch {
    fallbackFullscreen.value = true
  }
}

function handleFullscreenChange() {
  nativeFullscreen.value = document.fullscreenElement === overviewPanelRef.value
}

function handleKeydown(event) {
  if (event.key === 'Escape' && fallbackFullscreen.value) fallbackFullscreen.value = false
}

function handleBeforeUnload(event) {
  if (!isDirty.value) return
  event.preventDefault()
  event.returnValue = ''
}

onBeforeRouteLeave(async () => await confirmDiscard())

onMounted(() => {
  document.addEventListener('fullscreenchange', handleFullscreenChange)
  document.addEventListener('keydown', handleKeydown)
  window.addEventListener('beforeunload', handleBeforeUnload)
  fetchOverview()
})

onBeforeUnmount(() => {
  document.removeEventListener('fullscreenchange', handleFullscreenChange)
  document.removeEventListener('keydown', handleKeydown)
  window.removeEventListener('beforeunload', handleBeforeUnload)
})
</script>

<style scoped>
.wecom-count-coverage { display: block; color: var(--el-text-color-secondary); font-size: 11px; }
.talent-overview-panel {
  min-height: 0;
  background: var(--el-bg-color-page);
}

.card-header,
.header-actions {
  display: flex;
  align-items: center;
}

.card-header {
  justify-content: space-between;
  gap: 16px;
}

.title-block {
  min-width: 0;
}

.header-actions {
  flex-shrink: 0;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.header-actions .el-button + .el-button {
  margin-left: 0;
}

.page-title {
  font-size: 18px;
  font-weight: 600;
}

.page-subtitle,
.update-meta {
  margin-left: 12px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.update-meta {
  padding-left: 12px;
  border-left: 1px solid var(--el-border-color);
}

.overview-note {
  margin-bottom: 12px;
  padding: 9px 12px;
  border: 1px solid var(--el-color-info-light-7);
  border-radius: var(--el-border-radius-base);
  background: var(--el-color-info-light-9);
  color: var(--el-text-color-regular);
  font-size: 13px;
  line-height: 1.5;
}

.overview-table {
  min-height: 360px;
}

.pool-statistics-note {
  border-color: var(--el-color-primary-light-7);
  background: var(--el-color-primary-light-9);
}

.overview-table :deep(.pool-statistics-cell) {
  color: var(--el-color-primary);
  font-weight: 600;
}

.overview-table :deep(.el-table__header-wrapper th) {
  background: var(--el-fill-color-light);
}

.overview-table :deep(.el-table__header-wrapper .cell) {
  white-space: normal;
  line-height: 1.35;
}

.overview-table :deep(.el-table__footer-wrapper td) {
  background: var(--el-fill-color-light);
  color: var(--el-text-color-primary);
  font-weight: 600;
}

.editable-cell,
.editable-header,
.add-row-button {
  width: 100%;
  border: 1px dashed transparent;
  background: transparent;
  color: inherit;
  cursor: text;
  font: inherit;
}

.editable-cell {
  min-height: 28px;
  padding: 4px 7px;
  border-radius: var(--el-border-radius-small);
}

.editable-cell:hover,
.editable-header:hover {
  border-color: var(--el-color-primary-light-5);
  background: var(--el-color-primary-light-9);
}

.editable-cell--text {
  overflow: hidden;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.editable-cell--center {
  text-align: center;
}

.editable-cell--number {
  text-align: right;
}

.editable-header {
  min-height: 30px;
  padding: 3px 5px;
  border-radius: var(--el-border-radius-small);
  text-align: center;
}

.overview-table :deep(.el-input-number),
.overview-table :deep(.el-date-editor.el-input) {
  width: 100%;
}

.structure-placeholder {
  color: var(--el-text-color-placeholder);
}

.add-row-button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 42px;
  border-color: var(--el-border-color);
  color: var(--el-color-primary);
  cursor: pointer;
}

.add-row-button:hover {
  background: var(--el-color-primary-light-9);
}

.talent-overview-panel:fullscreen,
.talent-overview-panel.is-fallback-fullscreen {
  width: 100vw;
  height: 100vh;
  min-height: 100vh;
  padding: 16px;
  overflow: hidden;
  background: var(--el-bg-color-page);
}

.talent-overview-panel.is-fallback-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 3000;
}

.talent-overview-panel:fullscreen .talent-overview-card,
.talent-overview-panel.is-fallback-fullscreen .talent-overview-card {
  height: 100%;
}

@media (max-width: 768px) {
  .card-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .header-actions {
    justify-content: flex-start;
    width: 100%;
  }

  .page-subtitle,
  .update-meta {
    display: block;
    margin: 4px 0 0;
    padding-left: 0;
    border-left: 0;
  }

  .overview-note {
    font-size: 12px;
  }

  .talent-overview-panel:fullscreen,
  .talent-overview-panel.is-fallback-fullscreen {
    padding: 8px;
  }
}
</style>
