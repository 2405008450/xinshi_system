<template>
  <section v-loading="loading" class="cooperation-projects">
    <el-empty v-if="!clientId" description="请先保存客户，再查看合作项目" />
    <el-empty v-else-if="!canRead && !canReadReferences" description="暂无项目查看权限" />
    <el-alert v-else-if="error" :title="error" type="error" :closable="false">
      <el-button link type="primary" @click="load">重新加载</el-button>
    </el-alert>
    <template v-else>
      <section v-for="group in groups" :key="group.module" class="project-group">
        <h3>{{ group.label }}（{{ group.items.length }}）</h3>
        <el-table :data="pageRows(group)" border size="small" max-height="360" row-key="id">
          <el-table-column type="index" :index="index => rowIndex(group.module, index)" label="序号" width="64" />
          <el-table-column prop="order_no" label="订单号" min-width="180">
            <template #default="{ row }">
              {{ row.order_no }}
              <div v-if="row.peers" class="shared-hint">同时可查看：{{ row.peers.join('、') }}</div>
            </template>
          </el-table-column>
          <el-table-column prop="project_name" label="项目名称" min-width="240" show-overflow-tooltip />
          <el-table-column label="项目状态" min-width="150">
            <template #default="{ row }">{{ getProjectStatusLabel(group.module, row.project_status) || '-' }}</template>
          </el-table-column>
        </el-table>
        <el-pagination
          v-model:current-page="pagination[group.module].page"
          v-model:page-size="pagination[group.module].limit"
          :total="group.items.length"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next, jumper"
          size="small"
          class="project-pagination"
          @size-change="pagination[group.module].page = 1"
        />
      </section>
      <el-alert v-if="referenceError" type="error" :title="referenceError" :closable="false">
        <el-button link type="primary" @click="load">重新加载</el-button>
      </el-alert>
      <section v-if="references.length" class="project-group">
        <h3>拆分时双选的项目与新咨询</h3>
        <p class="shared-hint">此处仅供查看，项目和新咨询仍归原客户，只统计一次。</p>
        <el-table :data="referencePage" border size="small" max-height="360">
          <el-table-column prop="label" label="类型" width="112" />
          <el-table-column prop="code" label="订单号 / 咨询编号" min-width="168" />
          <el-table-column prop="project_name" label="项目名称" min-width="200" show-overflow-tooltip />
          <el-table-column label="项目状态 / 咨询来源" min-width="160">
            <template #default="{ row }">{{ row.kind === 'consultation' ? row.client_source || '-' : getProjectStatusLabel(row.kind, row.project_status) }}</template>
          </el-table-column>
          <el-table-column label="实际归属" min-width="170">
            <template #default="{ row }">{{ row.owner_name }} · {{ row.owner_code }}</template>
          </el-table-column>
          <el-table-column label="同时可查看" min-width="170">
            <template #default="{ row }">{{ row.peers.join('、') }}</template>
          </el-table-column>
        </el-table>
        <el-pagination v-if="references.length > 10" v-model:current-page="pagination.shared.page"
          v-model:page-size="pagination.shared.limit" :total="references.length" :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next" size="small" class="project-pagination"
          @size-change="pagination.shared.page = 1" />
      </section>
      <el-empty v-if="!loading && !groups.length && !references.length && !referenceError"
        :description="managerKey ? '该客户经理暂无关联项目' : '暂无关联的合作项目'" />
    </template>
  </section>
</template>

<script setup>
import {useProjectStatusSync} from '@/composables/useProjectStatusSync'
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { getClientProjects, getClientSplitReferences } from '@/api/clients'
import { hasPermission } from '@/utils/permission'
import { getProjectStatusLabel } from '@/utils/projectStatus'

const props = defineProps({
  clientId: { type: [String, Number], default: '' },
  managerKey: { type: String, default: '' },
})
const canRead = hasPermission('projects:read')
const canReadReferences = computed(() => !props.managerKey && (canRead || hasPermission('consultations:read')))
const groups = ref([])
const references = ref([])
const referenceError = ref('')
const loading = ref(false)
const error = ref('')
const pagination = reactive(Object.fromEntries(
  ['translation', 'interpretation', 'annotation', 'recruitment','development', 'shared'].map(module => [module, { page: 1, limit: 10 }]),
))
const referencePage = computed(() => pageRows({ module: 'shared', items: references.value }))

// 原客户已有的项目只标注可查看的另一方，不重复列出同一订单。
function attachReferences(items) {
  const owned = new Map()
  for (const group of groups.value) {
    for (const row of group.items) owned.set(group.module + ':' + row.id, row)
  }
  const extra = new Map()
  for (const item of items) {
    const key = item.kind + ':' + item.id
    const row = owned.get(key) || extra.get(key) || item
    if (row === item) extra.set(key, row)
    const peer = item.owner_id === String(props.clientId)
      ? item.peer_name + ' · ' + item.peer_code
      : '本客户'
    row.peers ??= []
    row.peers.push(peer)
  }
  references.value = [...extra.values()]
}

function pageRows(group) {
  const { page, limit } = pagination[group.module]
  return group.items.slice((page - 1) * limit, page * limit)
}

function rowIndex(module, index) {
  const { page, limit } = pagination[module]
  return (page - 1) * limit + index + 1
}

let controller
let requestId = 0

async function load() {
  controller?.abort()
  const current = ++requestId
  groups.value = []
  references.value = []
  referenceError.value = ''
  Object.values(pagination).forEach(state => { state.page = 1; state.limit = 10 })
  error.value = ''
  loading.value = false
  if (!props.clientId || (!canRead && !canReadReferences.value)) return
  controller = new AbortController()
  loading.value = true
  try {
    const { signal } = controller
    const [result, shared] = await Promise.all([
      canRead ? getClientProjects(props.clientId, {
        signal, params: props.managerKey ? { manager_key: props.managerKey } : undefined,
      }) : null,
      canReadReferences.value ? getClientSplitReferences(props.clientId, signal).catch(e => {
        if (current === requestId && !signal.aborted) referenceError.value = e.detail || '加载双选记录失败'
      }) : null,
    ])
    if (current !== requestId) return
    groups.value = (result?.groups || []).filter(group => group.items?.length)
    attachReferences(shared?.items || [])
  } catch (e) {
    if (current === requestId && e?.code !== 'ERR_CANCELED') error.value = e?.detail || '加载合作项目失败，请重试'
  } finally {
    if (current === requestId) loading.value = false
  }
}

watch(() => [props.clientId, props.managerKey], load, { immediate: true })
onBeforeUnmount(() => { ++requestId; controller?.abort() })
useProjectStatusSync('translation',()=>groups.value.flatMap(group=>pageRows(group).map(row=>({...row,_statusModule:group.module}))),{field:'project_status',typeForRow:row=>row._statusModule,onChanged:changes=>{for(const group of groups.value)for(const row of group.items){const status=changes.find(item=>item.projectType===group.module&&item.id===String(row.id));if(status)row.project_status=status.status}}})
useProjectStatusSync('translation', () => referencePage.value.filter(row => row.kind !== 'consultation'),
  { field: 'project_status', typeForRow: row => row.kind })
</script>

<style scoped>
.cooperation-projects { min-height: 240px; }
.project-group { margin-bottom: 24px; }
.project-group h3 { margin: 0 0 12px; font-size: 15px; }
.shared-hint { font-size: 13px; line-height: 1.6; color: var(--el-text-color-secondary); overflow-wrap: anywhere; }
.project-pagination { margin-top: 12px; flex-wrap: wrap; gap: 8px; }
</style>
