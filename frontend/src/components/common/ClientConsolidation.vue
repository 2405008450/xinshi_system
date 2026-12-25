<template>
  <section class="client-consolidation" :class="{ 'with-profiles': clients.length }" aria-label="客户合并">
    <header class="merge-heading">
      <h3>客户合并</h3>
      <details class="instructions">
        <summary>使用说明</summary>
        <ol>
          <li>同一客户有多份档案时，先加入要保留的目标客户，再逐个加入来源客户。点击「设为目标」可切换目标，切换后需重新选择资料。</li>
          <li>勾选资料或将其拖到目标客户。全称、地址等单项以最后选择的来源为准。联系人可多选，同名时补充缺项，资料冲突时需先核实。备注和合作信息会追加。</li>
          <li>只转移项目时，选择「全部项目」。项目涉及的子客户按原层级和名称匹配，缺少时新建。仅加入对比、未选中任何内容的客户不受影响。</li>
          <li>在「预览合并」中核对资料、订单号和新旧归属，确认无误后再提交。来源档案保留，双方均可在「调整/修改记录」中查看变更。</li>
          <li>刷新或离开后会恢复本账号未完成的对比和勾选。正式合并成功或点击「清空对比」会清除合并草稿。</li>
        </ol>
      </details>
    </header>
    <div class="toolbar">
      <ClientConsolidationSearch v-model="keyword" :key="searchRevision" :included="ids" :busy="locked || !!restoreError" @add="add" />
      <el-button :disabled="!clients.length || locked" :loading="loading" @click="compare(ids)">刷新资料</el-button>
      <el-button :disabled="(!clients.length && !keyword && !restoreError) || locked" @click="clear">清空对比</el-button>
      <span v-if="recovering" role="status">正在恢复合并草稿…</span>
      <span v-else-if="recovered" role="status">已恢复合并草稿</span>
      <div v-if="canWrite" class="review-actions">
        <span aria-live="polite">已选 {{ selected.length }} 项</span>
        <el-button link :disabled="!selected.length || locked" @click="resetSelection">取消选择</el-button>
        <el-button type="primary" :disabled="!selected.length || locked" :loading="reviewing" @click="review">预览合并</el-button>
      </div>
    </div>
    <p v-if="canWrite" class="merge-notice">选中来源客户的任一项资料，确认合并后，该客户的<strong>全部项目</strong>都会转给目标客户，即使资料重复也会转移。</p>
    <p v-else class="merge-notice">您可对比客户资料、查看调整记录。合并需客户管理写入权限。</p>
    <el-alert v-if="error" :title="error" type="error" @close="error = ''" />
    <el-alert v-if="restoreError" :title="'合并草稿仍保留。' + restoreError" type="warning" :closable="false">
      <el-button type="primary" link @click="draft.retry">重新恢复</el-button>
    </el-alert>
    <div v-if="!clients.length" class="empty">
      <strong>搜索并加入需要对比的客户</strong>
      <span>左侧固定目标客户，右侧可并排查看多份档案。只显示已填写的资料。</span>
    </div>
    <div v-else ref="board" class="board">
      <article v-for="client in columns" :key="client.id" class="profile"
        :class="{ target: client.target, dropping: client.target && dragging }"
        @dragover="allowDrop($event, client)" @drop="drop($event, client)">
        <header>
          <div class="profile-title">
            <el-tag v-if="client.target" effect="dark">目标客户</el-tag>
            <el-button v-else type="primary" plain size="small" :disabled="locked" @click="setTarget(client.id)">设为目标</el-button>
            <strong>{{ client.client_short_name || client.client_name }}</strong>
            <el-button link :disabled="locked" @click="remove(client.id)">移除</el-button>
          </div>
          <p v-if="client.client_name && client.client_name !== client.client_short_name">{{ client.client_name }}</p>
          <div class="profile-code">
            <span>{{ client.client_code }}</span>
            <el-button type="primary" link :disabled="locked" @click="history = client">调整/修改记录</el-button>
          </div>
          <div v-if="client.target && canWrite" class="drop-hint">
            {{ dragging ? '松开即可加入「' + dragging.item.section + '」' : '拖到此处，自动归入对应位置' }}
          </div>
          <div v-else-if="client.projects && canWrite" class="project-hint" :class="{ transferring: client.transferring }">
            {{ client.transferring ? client.projects.label + '将转给目标客户' : '勾选资料时，全部项目随之转移' }}
          </div>
        </header>
        <div class="profile-body">
          <p v-if="!client.groups.length" class="no-items">暂无已填写的资料</p>
          <details v-for="group in client.groups" :key="group.section" open
            :class="{ destination: client.target && dragging?.item.section === group.section }">
            <summary>{{ group.section }}</summary>
            <label v-for="row in group.rows" :key="row.item.key" class="data-row"
              :class="{ draggable: row.enabled, chosen: row.checked, replacing: row.replacing }"
              :draggable="row.enabled" @dragstart="startDrag($event, client, row)" @dragend="dragging = null">
              <input v-if="!client.target && canWrite && row.item.selectable" type="checkbox"
                :checked="row.checked" :disabled="!row.enabled" :aria-label="row.item.label"
                @change="select(client.id, row.item, $event.target.checked)" />
              <span class="cell">
                <span class="item-title">{{ row.item.label }} <small v-if="row.note">{{ row.note }}</small></span>
                <span class="value">{{ row.item.value }}</span>
              </span>
            </label>
            <div v-for="entry in group.pending" :key="entry.source_id + ':' + entry.key" class="data-row pending">
              <span class="cell">
                <span class="item-title">{{ entry.item.label }} · 待并入</span>
                <span class="value">{{ entry.item.value }}</span>
                <small>来自 {{ entry.sourceCode }}</small>
              </span>
              <el-button link :disabled="locked" @click="select(entry.source_id, entry.item, false)">撤销</el-button>
            </div>
          </details>
        </div>
      </article>
      <div v-if="clients.length === 1" class="empty">请继续搜索并加入来源客户</div>
    </div>
  </section>

  <ClientSplit :can-write="canWrite" @saved="onSplitSaved" @history="history = $event" @open-client="emit('open-client', $event)" />

  <ClientConsolidationHistory v-if="history" :client="history" @close="history = null" />
  <DraggableFormDialog v-if="preview" :model-value="true" title="合并预览" class="client-consolidation-dialog consolidation-preview"
    width="min(960px, calc(100vw - 32px))" top="6vh" append-to-body help-scope="local"
    :close-on-click-modal="false" :before-close="done => !saving && done()" @update:model-value="closePreview">
    <template #usage>请逐项核对目标客户、变动内容及项目原归属。如有不符，返回对比后调整选择。确认合并后可在双方档案的调整/修改记录中查看。</template>
    <h3>目标客户　{{ target.client_name || target.client_short_name }}（{{ target.client_code }}）</h3>
    <p>资料变更 {{ preview.changes.length - projectCount }} 项，<strong>本次转移 {{ projectCount }} 个项目</strong>。</p>
    <div v-if="projectCount || preview.warnings.length" class="warnings" role="alert">
      <strong>请核对以下提示</strong>
      <div v-if="projectCount">即使勾选的资料与目标重复，该来源客户的全部项目仍会转移。</div>
      <div v-for="(notice, index) in preview.warnings" :key="index">{{ notice }}</div>
    </div>
    <ClientConsolidationChanges v-if="preview.changes.length" :changes="preview.changes" />
    <p v-else>没有可合并的变更，请返回对比。</p>
    <template #footer>
      <el-alert v-if="saveError" :title="saveError" type="error" :closable="false" />
      <label v-if="preview.changes.length" class="acknowledge">
        <input v-model="acknowledged" type="checkbox" :disabled="saving || stale" />
        已核对合并内容{{ projectCount || preview.warnings.length ? '及风险提示' : '' }}{{ projectCount ? '，同意转移 ' + projectCount + ' 个项目' : '' }}
      </label>
      <el-button :disabled="saving" @click="closePreview">返回对比</el-button>
      <el-button type="primary" :loading="saving" :disabled="!canApply" @click="apply">确认合并</el-button>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { compareClients, previewConsolidation, applyConsolidation } from '@/api/clientConsolidation'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { draftHash } from '@/utils/autoDraftStore'
import { useClientWorkspaceDraft } from '@/composables/useClientWorkspaceDraft'
import ClientConsolidationChanges from './ClientConsolidationChanges.vue'
import ClientConsolidationHistory from './ClientConsolidationHistory.vue'
import ClientConsolidationSearch from './ClientConsolidationSearch.vue'
import ClientSplit from './ClientSplit.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'

const props = defineProps({ canWrite: Boolean })
const emit = defineEmits(['saved', 'open-client'])
const clients = ref([])
const board = ref(null)
const ids = computed(() => clients.value.map(c => c.id))
const targetId = ref('')
const target = computed(() => clients.value.find(c => c.id === targetId.value))
const history = ref(null)
const keyword = ref('')
const searchRevision = ref(0)
const selected = ref([])
const dragging = ref(null)
const loading = ref(false)
const reviewing = ref(false)
const saving = ref(false)
const error = ref('')
const saveError = ref('')
const preview = ref(null)
const projectCount = computed(() => preview.value?.changes.filter(row => row.section === '关联项目').length || 0)
const stale = ref(false)
const acknowledged = ref(false)
const operating = computed(() => loading.value || reviewing.value || !!preview.value || saving.value)
const locked = computed(() => operating.value || recovering.value)
const canApply = computed(() => props.canWrite && preview.value?.token && preview.value.changes.length &&
  acknowledged.value && !saving.value && !stale.value)

function sameItem(a, b) {
  return a.section === b.section && a.label === b.label && a.value === b.value
}

const itemStamp = item => draftHash([item.section, item.label, item.value, item.multiple])
const draft = useClientWorkspaceDraft({
  namespace: 'client-consolidation', enabled: () => props.canWrite, busy: () => operating.value,
  valid: data => Array.isArray(data.ids) && data.ids.every(id => typeof id === 'string') &&
    (!data.ids.length || data.ids.includes(data.target)) && Array.isArray(data.picks),
  async restore(data, signal) {
    const list = data?.ids || []
    const result = list.length ? await compareClients(list, signal) : { clients: [] }
    if (signal.aborted) return
    const records = list.map(id => result.clients.find(c => c.id === id))
    if (records.some(c => !c)) throw new Error('部分客户已不可用，请清空对比后重新选择。')
    keyword.value = data?.keyword || ''
    clients.value = records
    targetId.value = data?.target || ''
    selected.value = []
    for (const pick of data?.picks || []) {
      const item = records.find(c => c.id === pick.source_id)?.items.find(i => i.key === pick.key)
      if (item && itemStamp(item) === pick.stamp) select(pick.source_id, item, true, true)
    }
    if (selected.value.length < data?.picks.length) ElMessage.warning('部分资料已变化，请重新核对未恢复的勾选。')
  },
})
const { recovering, recovered, restoreError } = draft
function remember() {
  if (operating.value || recovering.value) return
  draft.remember(ids.value.length || keyword.value ? {
    keyword: keyword.value, ids: ids.value, target: targetId.value,
    picks: selected.value.map(({ source_id, key, item }) => ({ source_id, key, stamp: itemStamp(item) })),
  } : null)
}
watch([keyword, targetId, selected], remember, { flush: 'sync' })

const selectedSources = computed(() => new Set(selected.value.map(s => s.source_id)))

function describeRow(client, item, isTarget, restoring = false) {
  const explicit = selected.value.some(s => s.source_id === client.id && s.key === item.key)
  const automatic = item.key === 'projects:all' && !explicit && selectedSources.value.has(client.id)
  const replacing = isTarget && !item.multiple && selected.value.some(s => s.key === item.key)
  let note = ''
  if (replacing) note = '将替换'
  else if (!item.selectable) note = '只读'
  else if (automatic) note = '随资料转移'
  // 多值项显示相同的「[截图]」「[附件]」时，实际文件仍可能不同，由服务端按原始内容去重。
  else if (!isTarget && !item.multiple && target.value.items.some(t => t.key === item.key && sameItem(t, item))) note = '目标已有'
  return { item, checked: explicit || automatic, replacing, note, enabled: !isTarget && !note && props.canWrite && (restoring || !locked.value) }
}

const columns = computed(() => {
  if (!target.value) return []
  return [target.value, ...clients.value.filter(c => c.id !== targetId.value)].map(client => {
    const isTarget = client.id === targetId.value
    const groups = new Map()
    function group(section) {
      if (!groups.has(section)) groups.set(section, { section, rows: [], pending: [] })
      return groups.get(section)
    }
    for (const item of client.items) {
      if (String(item.value ?? '').trim()) group(item.section).rows.push(describeRow(client, item, isTarget))
    }
    if (isTarget) {
      for (const entry of selected.value) group(entry.item.section).pending.push(entry)
    }
    const projects = client.items.find(i => i.key === 'projects:all')
    return { ...client, target: isTarget, projects, transferring: selectedSources.value.has(client.id), groups: [...groups.values()] }
  })
})

function onSplitSaved(updatedIds) {
  emit('saved', updatedIds)
  if (ids.value.some(id => updatedIds.includes(id))) compare(ids.value)
}

async function compare(clientIds) {
  if (locked.value || !clientIds.length) return
  loading.value = true
  error.value = ''
  try {
    const result = await compareClients(clientIds)
    const records = clientIds.map(id => result.clients.find(c => c.id === id))
    if (records.some(c => !c)) {
      error.value = '部分客户已不可用，请移除后重新对比。'
      return
    }
    clients.value = records
    if (!target.value) targetId.value = records[0].id
    // 资料可能在重新比对时被更新。只有仍属同一客户、内容一致的选择可以保留。
    const retained = selected.value.filter(s => {
      const source = records.find(c => c.id === s.source_id)
      const item = source?.items.find(i => i.key === s.key)
      return item?.selectable && sameItem(s.item, item) &&
        (item.multiple || !target.value.items.some(t => t.key === item.key && sameItem(t, item)))
    })
    if (retained.length < selected.value.length) {
      selected.value = retained
      loading.value = false
      remember()
      ElMessage.warning('已取消发生变化或目标已有的资料项，请重新核对。')
    }
  } catch (e) {
    error.value = getLocalizedErrorMessage(e, '资料加载失败，请重新查询。')
  } finally {
    loading.value = false
  }
}

async function add(id) {
  if (ids.value.includes(id)) return
  await compare([...ids.value, id])
  if (ids.value.includes(id)) remember()
  await nextTick()
  if (board.value && ids.value.includes(id)) board.value.scrollLeft = board.value.scrollWidth
}
function resetSelection() {
  selected.value = []
  error.value = ''
  dragging.value = null
}
function clear() {
  resetSelection()
  clients.value = []
  targetId.value = ''
  keyword.value = ''
  draft.clear()
  searchRevision.value++
}
function setTarget(id) {
  if (selected.value.length) ElMessage.info('目标客户已改变，请重新选择要合并的资料。')
  resetSelection()
  targetId.value = id
  if (board.value) board.value.scrollLeft = 0
}
function remove(id) {
  clients.value = clients.value.filter(c => c.id !== id)
  if (id === targetId.value) setTarget(ids.value[0] || '')
  else selected.value = selected.value.filter(s => s.source_id !== id)
  error.value = ''
}
function select(sourceId, item, checked, restoring = false) {
  if ((!restoring && locked.value) || !props.canWrite) return
  const remaining = selected.value.filter(s => s.source_id !== sourceId || s.key !== item.key)
  if (!checked) {
    selected.value = remaining
    return
  }
  const source = clients.value.find(c => c.id === sourceId)
  if (!source || sourceId === targetId.value || !describeRow(source, item, false, restoring).enabled) return
  const next = item.multiple ? remaining : remaining.filter(s => s.key !== item.key)
  if (next.length < remaining.length) ElMessage.info('已改用「' + source.client_code + '」的' + item.label)
  selected.value = [...next, { source_id: sourceId, key: item.key, sourceCode: source.client_code, item }]
}

function startDrag(event, client, row) {
  if (!row.enabled) return event.preventDefault()
  dragging.value = { id: client.id, item: row.item }
  event.dataTransfer.effectAllowed = 'copy'
  event.dataTransfer.setData('text/plain', row.item.label)
}
function allowDrop(event, client) {
  if (!client.target || !dragging.value) return
  event.preventDefault()
  event.dataTransfer.dropEffect = 'copy'
}
function drop(event, client) {
  if (!client.target || !dragging.value) return
  event.preventDefault()
  select(dragging.value.id, dragging.value.item, true)
  dragging.value = null
}

// 本次没有更名时，预览也提醒核对原本同名的客户。与档案查重一致，忽略大小写和空白。
function matchingSourceCodes() {
  const names = row => [row.client_name, row.client_short_name]
    .map(value => (value || '').toLowerCase().replace(/\s/g, '')).filter(Boolean)
  const current = names(target.value)
  return clients.value.filter(row => selectedSources.value.has(row.id) && names(row).some(name => current.includes(name)))
    .map(row => row.client_code)
}

async function review() {
  if (locked.value || !props.canWrite || !selected.value.length) return
  reviewing.value = true
  error.value = saveError.value = ''
  stale.value = acknowledged.value = false
  const request = {
    target_id: targetId.value,
    selections: selected.value.map(({ source_id, key }) => ({ source_id, key })),
  }
  try {
    const result = await previewConsolidation(request)
    const warnings = [...result.warnings]
    if (!request.selections.some(s => ['client_name', 'client_short_name'].includes(s.key))) {
      const codes = matchingSourceCodes()
      if (codes.length) warnings.unshift('以下来源客户与目标客户的全称或简称相同，请核对编号。' + codes.join('、'))
    }
    preview.value = { ...result, warnings, request }
  } catch (e) {
    error.value = getLocalizedErrorMessage(e, '无法预览，请刷新资料后重试。')
  } finally {
    reviewing.value = false
  }
}

function closePreview() {
  if (saving.value) return
  preview.value = null
  if (stale.value) compare(ids.value)
}

async function apply() {
  if (!canApply.value) return
  saving.value = true
  saveError.value = ''
  try {
    const { request, token } = preview.value
    const result = await applyConsolidation({ ...request, token })
    preview.value = null
    resetSelection()
    keyword.value = ''
    draft.clear()
    searchRevision.value++
    emit('saved', [request.target_id, ...new Set(request.selections.map(s => s.source_id))])
    ElMessage.success(result.message || '资料已合并。')
  } catch (e) {
    stale.value = e.response?.status === 409
    acknowledged.value = false
    saveError.value = getLocalizedErrorMessage(e, '合并失败，请重试。') +
      (stale.value ? ' 返回对比后将重新加载资料。' : '')
    return
  } finally {
    saving.value = false
  }
  await compare(ids.value)
}
</script>

<style scoped>
.client-consolidation { flex: none; min-width: 0; padding: 14px; border: 1px solid var(--el-border-color); border-radius: 8px; color: var(--el-text-color-primary); font-size: 14px }
.client-consolidation { display: flex; flex-direction: column; gap: 12px; container-type: inline-size }
.client-consolidation.with-profiles { flex: 1 0 auto }
.merge-heading { display: flex; align-items: baseline; gap: 14px }
.merge-heading h3 { flex: none; margin: 0; font-size: 16px; line-height: 24px }
.instructions { min-width: 0; padding: 0; color: var(--el-text-color-regular); line-height: 1.7 }
.instructions summary { width: fit-content; padding: 0; color: var(--el-color-primary); font-weight: 400 }
.instructions ol { margin: 6px 0 0; padding-left: 1.6em }
.merge-notice { margin: 0; line-height: 1.6; color: #8c4a05 }
.toolbar, .review-actions, .profile-title, .profile-code, .acknowledge { display: flex; align-items: center; gap: 10px }
.toolbar, .profile-title, .profile-code { flex-wrap: wrap }
.toolbar :deep(.el-button + .el-button) { margin-left: 0 }
.review-actions { margin-left: auto }
.client-consolidation > .empty { min-height: 130px; box-sizing: border-box }
.empty { flex: 1; display: grid; gap: 8px; place-content: center; color: var(--el-text-color-secondary); text-align: center; line-height: 1.6; padding: 20px; border: 1px dashed var(--el-border-color); border-radius: 8px }
.empty strong { color: var(--el-text-color-primary); font-size: 16px }
.board { flex: 1 0 320px; display: flex; min-height: 0; gap: 14px; overflow-x: auto; padding-bottom: 6px }
.profile { flex: 1 0 max(300px, 30%); min-width: 0; box-sizing: border-box; background: white; border: 1px solid var(--el-border-color); border-radius: 8px; display: flex; flex-direction: column; overflow: hidden; overflow-wrap: anywhere }
.target { position: sticky; left: 0; z-index: 1; border-color: var(--el-color-primary-light-5); box-shadow: 4px 0 10px rgb(15 23 42 / 6%) }
.profile header { padding: 14px 16px 12px; border-bottom: 1px solid var(--el-border-color-light) }
.target header { background: var(--el-fill-color-light) }
.profile-title strong { flex: 1; font-size: 16px }
.profile header p { margin: 8px 0 0; line-height: 1.5 }
.profile-code { justify-content: space-between; margin-top: 8px; font-size: 13px; color: var(--el-text-color-secondary) }
.profile-code :deep(.el-button) { font-size: 13px }
.drop-hint, .project-hint { margin-top: 12px; border: 1px dashed var(--el-color-primary-light-5); color: var(--el-color-primary); border-radius: 6px; padding: 7px 10px; text-align: center; font-size: 13px }
.project-hint { border: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-regular) }
.project-hint.transferring { color: #8c4a05; background: var(--el-color-warning-light-9); border-color: var(--el-color-warning-light-7) }
.dropping { border-color: var(--el-color-success) }
.dropping .drop-hint, .destination summary { background: var(--el-color-success-light-9); color: #226139 }
.profile-body { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain }
.no-items { text-align: center; color: var(--el-text-color-secondary) }
details { padding: 10px 12px }
details + details { border-top: 1px solid var(--el-border-color-light) }
summary { padding: 4px; font-weight: 600; cursor: pointer }
.data-row { margin-top: 4px; padding: 7px 8px; border-radius: 6px; display: flex; gap: 8px; line-height: 1.5; align-items: flex-start }
.data-row.draggable { cursor: grab }
.draggable:not(.chosen):hover { background: var(--el-fill-color-light) }
.chosen, .pending { background: var(--el-color-success-light-9) }
input[type=checkbox] { flex: none; width: 16px; height: 16px; accent-color: var(--el-color-primary); margin: 2px 0; cursor: pointer }
input:disabled { cursor: default }
.cell { flex: 1; display: grid; gap: 2px; min-width: 0 }
.item-title, .cell small { color: var(--el-text-color-secondary); font-size: 13px }
.item-title small { float: right; font-size: 12px }
.pending .item-title { color: #226139 }
.replacing small { color: #994902 }
.value { white-space: pre-wrap }
h3, .warnings { overflow-wrap: anywhere; margin: 0 0 12px }
.warnings { padding: 12px 14px; background: var(--el-color-warning-light-9); color: #8c4a05; line-height: 1.7; border-radius: 6px }
.acknowledge { margin-right: auto; text-align: left; cursor: pointer; font-size: 14px; line-height: 1.5 }
:global(.client-consolidation-dialog.el-dialog) { display: flex; flex-direction: column; max-width: calc(100vw - 32px) !important; max-height: 90vh; overflow: hidden }
:global(.client-consolidation-dialog > .el-dialog__header) { flex: none }
:global(.client-consolidation-dialog > .el-dialog__body) { flex: 1; min-height: 0; overflow-y: auto }
:global(.client-consolidation-dialog > .el-dialog__footer) { flex: none; display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 8px }
@container (max-width: 760px) {
  .board { flex-direction: column; overflow-y: auto; min-height: 400px }
  .profile { flex: 0 0 auto; max-height: 58vh }
  .target { position: static }
  .review-actions { margin: 0 }
}
</style>
