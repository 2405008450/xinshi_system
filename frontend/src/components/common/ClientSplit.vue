<template>
  <section class="client-split" aria-label="客户拆分">
    <header class="split-heading">
      <h3>客户拆分</h3>
      <details class="instructions">
        <summary>使用说明</summary>
        <ol>
          <li>搜索一份需要拆分的档案。中间上方为原客户，下方为新客户。请修改新客户的全称和简称，英文名可留空。新编号在保存时正式生成。</li>
          <li>把中间的客户简称拖到左右两侧的资料上，也可以直接点击资料旁的 1 或 2。数字只用于区分客户，不会写入名称。左右位置不代表归属。</li>
          <li>所有资料都要分配，每项只能分给一家客户，新客户至少分到一项。标有「联动」的资料会一起分配。重新拖动或点击即可改派，再次点击已选数字可撤销分配。</li>
          <li>项目与关联的咨询、客户要求一起转移。原客户档案、编号和已生成的财务单据保留。本浏览器中的小数位数和对账单画布显示设置留在原客户，新客户使用通用设置。</li>
          <li>点击「预览拆分」核对名称、编号和归属，点击「确认拆分并保存」后才会生效。两家客户都可以查看「调整/修改记录」。</li>
        </ol>
      </details>
    </header>

    <p v-if="!canWrite" class="hint">拆分客户需要客户管理编辑权限。</p>
    <template v-else>
      <div class="split-toolbar">
        <ClientConsolidationSearch :key="searchRevision" split :included="source ? [source.id] : []" :busy="busy" @add="load" />
        <template v-if="source">
          <el-button :disabled="busy" @click="load(source.id)">重新加载</el-button>
          <el-button :disabled="busy" @click="clear">清空</el-button>
          <el-button link type="primary" :disabled="busy" @click="emit('history', source)">调整/修改记录</el-button>
          <div class="split-actions">
            <span aria-live="polite">已分配 {{ items.length - pending.length }} / {{ items.length }} 项</span>
            <el-button v-if="pending.length" link type="primary" :disabled="busy" @click="locatePending">
              定位未分配（{{ pending.length }}）
            </el-button>
            <el-button type="primary" :disabled="busy || !complete || stale" :loading="processing === 'preview'" @click="review">
              预览拆分
            </el-button>
          </div>
        </template>
      </div>

      <el-alert v-if="error && !preview" type="error" :title="error" :closable="!stale" @close="error = ''" />
      <p v-if="processing === 'prepare'" class="hint" role="status">正在读取已填写的客户资料…</p>
      <div v-else-if="lastSplit" class="split-toolbar">
        <strong>已完成拆分</strong>
        <el-button v-for="client in lastSplit" :key="client.id" link type="primary" @click="emit('history', client)">
          {{ client.client_short_name || client.client_name }} · 调整/修改记录
        </el-button>
      </div>
      <p v-else-if="!source" class="hint">选择需要拆分的客户，核对资料后再分配给原客户和新客户。</p>

      <template v-if="source">
        <p class="hint" role="status">
          <template v-if="!items.length">该客户没有可拆分的资料。</template>
          <template v-else-if="!namesReady">请先修改新客户的全称和简称，再将中间的简称拖到资料上，或点击每项旁的 1、2。</template>
          <template v-else-if="pending.length">拖动简称或点击资料旁的 1、2，每项必须分给一家客户。标有「联动」的资料会一起分配。</template>
          <template v-else-if="!complete">请至少为新客户分配一项资料。</template>
          <template v-else>已分配全部资料，请点击「预览拆分」核对归属。</template>
        </p>
        <div ref="board" class="split-board">
          <div class="split-center">
            <article v-for="side in [1, 2]" :key="side" class="identity" :data-side="side">
              <div class="identity-title">
                <strong>{{ side === 1 ? '原客户' : '新客户' }}</strong>
                <span>{{ selected[side].length }} 项</span>
              </div>
              <div class="split-handle" :draggable="assignable" :aria-disabled="!assignable"
                @dragstart="startDrag($event, side)" @dragend="endDrag">
                <b>{{ side }}</b><span>{{ shortName(side) || '待填写简称' }}</span>
                <el-icon v-if="assignable" aria-hidden="true"><Rank /></el-icon>
              </div>
              <label class="code-field">
                <span>客户编号</span>
                <ReadonlyField source="auto" :model-value="side === 1 ? source.client_code : prepared.new_code"
                  :tooltip="side === 1 ? '原客户编号保持不变' : '系统预生成编号，确认保存后生效'" />
              </label>
              <dl v-if="side === 1">
                <template v-for="field in nameFields" :key="field.key">
                  <template v-if="source[field.key]">
                    <dt>{{ field.label }}</dt>
                    <dd>{{ source[field.key] }}</dd>
                  </template>
                </template>
              </dl>
              <AppForm v-else :ref="bindForm" class="split-names" :model="names" :rules="rules" label-position="top"
                data-auto-draft="off" :disabled="busy || stale" :saved-sync-enabled="false">
                <el-form-item v-for="field in nameFields" :key="field.key" :label="field.label" :prop="field.key">
                  <el-input v-model="names[field.key]" :maxlength="field.max" :aria-label="'新客户' + field.label"
                    :placeholder="field.optional ? '选填' : '请修改' + field.label" />
                </el-form-item>
              </AppForm>
            </article>
          </div>

          <section v-for="(column, index) in columns" :key="index" class="split-column"
            :aria-label="index === 0 ? '左侧资料' : '右侧资料'">
            <template v-for="(item, i) in column" :key="item.key">
              <h4 v-if="item.section !== column[i - 1]?.section">{{ item.section }}</h4>
              <article :data-key="item.key" :data-side="assignments[item.key]" class="split-item" tabindex="-1"
                :class="{ 'drop-here': dropKey === item.key, 'is-pending': !assignments[item.key] }"
                @dragover="allowDrop($event, item.key)" @drop="drop($event, item)"
                @dragleave="leave($event, item.key)">
                <div class="item-header">
                  <strong>{{ item.label }}</strong>
                  <small v-if="groups.get(item.group)?.length > 1">联动 {{ groups.get(item.group).length }} 项</small>
                  <div class="assign-buttons">
                    <button v-for="side in [1, 2]" :key="side" type="button" :disabled="!assignable"
                      :aria-pressed="assignments[item.key] === side" :data-choice="side"
                      :title="(assignments[item.key] === side ? '撤销分配' : '分给') + ' ' + side + ' ' + shortName(side)"
                      :aria-label="item.label + '分给' + side + ' ' + shortName(side)"
                      @click="assign(item, assignments[item.key] === side ? null : side)">{{ side }}</button>
                  </div>
                </div>
                <span class="item-value">{{ item.value }}</span>
                <span v-if="assignments[item.key]" class="assigned-name">
                  {{ assignments[item.key] }} {{ shortName(assignments[item.key]) || '待填写简称' }}
                </span>
                <span v-else class="pending-name">未分配</span>
              </article>
            </template>
          </section>
        </div>
      </template>
    </template>

    <DraggableFormDialog v-if="preview" :model-value="true" title="拆分预览" class="client-split-preview"
      width="min(1000px, calc(100vw - 32px))" top="6vh" append-to-body help-scope="local"
      :close-on-click-modal="false" :before-close="done => !saving && done()" @update:model-value="closePreview">
      <template #usage>核对两家客户的名称、编号和资料归属。有误时返回调整，确认保存后将创建新客户并转移分给它的资料。</template>
      <div v-if="preview.warnings?.length" class="preview-warnings">
        <p v-for="(warning, i) in preview.warnings" :key="i">{{ warning }}</p>
      </div>
      <div class="preview-sides">
        <article v-for="side in [1, 2]" :key="side" :data-side="side">
          <h3>{{ side }} {{ shortName(side) }} · {{ side === 1 ? '原客户保留' : '新客户接收' }} {{ selected[side].length }} 项</h3>
          <div>{{ side === 1 ? source.client_code : prepared.new_code }}</div>
          <div>{{ side === 1 ? source.client_name : names.client_name.trim() }}</div>
          <div v-for="key in ['english_name', 'english_short_name']" :key="key">{{ side === 1 ? source[key] : names[key].trim() }}</div>
          <template v-for="(item, i) in selected[side]" :key="item.key">
            <h4 v-if="item.section !== selected[side][i - 1]?.section">{{ item.section }}</h4>
            <div class="preview-item"><strong>{{ item.label }}</strong><span class="item-value">{{ item.value }}</span></div>
          </template>
        </article>
      </div>
      <template #footer>
        <el-alert v-if="error" type="error" :title="error" :closable="false" />
        <el-button :disabled="saving" @click="closePreview">返回调整</el-button>
        <el-button type="primary" :loading="saving" :disabled="saving || stale" @click="save">确认拆分并保存</el-button>
      </template>
    </DraggableFormDialog>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Rank } from '@element-plus/icons-vue'
import { applyClientSplit, prepareClientSplit, previewClientSplit } from '@/api/clientSplit'
import { assignSplitItem, copySplitNames, isChangedName, partitionSplitItems, splitColumns, splitGroups } from '@/utils/clientSplit'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import ClientConsolidationSearch from './ClientConsolidationSearch.vue'
import AppForm from './AppForm.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import ReadonlyField from './ReadonlyField.vue'

const props = defineProps({ canWrite: Boolean })
const emit = defineEmits(['saved', 'history'])
const prepared = shallowRef(null)
const lastSplit = shallowRef(null)
const source = computed(() => prepared.value?.source)
const items = computed(() => prepared.value?.items || [])
const columns = computed(() => splitColumns(items.value))
const groups = computed(() => splitGroups(items.value))
const names = reactive(copySplitNames({}))
const assignments = ref({})
const distribution = computed(() => partitionSplitItems(items.value, assignments.value))
const selected = computed(() => ({ 1: distribution.value.original, 2: distribution.value.created }))
const pending = computed(() => distribution.value.pending)
const error = ref('')
const board = ref(null)
const searchRevision = ref(0)
const stale = ref(false)
const preview = shallowRef(null)
const processing = ref('')
const saving = computed(() => processing.value === 'apply')
const busy = computed(() => !!processing.value || !!preview.value)
const dragSide = ref(null)
const dropKey = ref(null)
let form
function bindForm(value) { form = value }

const nameFields = computed(() => [
  { key: 'client_name', label: '客户全称', max: 255 },
  { key: 'client_short_name', label: '客户简称', max: 100 },
  { key: 'english_name', label: '英文全称', max: 255, optional: true },
  ...(source.value?.english_short_name ? [{ key: 'english_short_name', label: '英文简称', max: 100, optional: true }] : []),
])
const requiredNames = nameFields.value.filter(field => !field.optional)
const rules = Object.fromEntries(requiredNames.map(({ key, label }) => [key, [
  { required: true, whitespace: true, message: '请填写' + label, trigger: 'blur' },
  { validator: (_, value, done) => done(isChangedName(value, source.value?.[key]) ? undefined : new Error('请修改' + label)), trigger: 'blur' },
]]))
const namesReady = computed(() => source.value && requiredNames.every(({ key }) => isChangedName(names[key], source.value[key])))
const assignable = computed(() => props.canWrite && namesReady.value && !busy.value && !stale.value)
const complete = computed(() => namesReady.value && distribution.value.complete)
function shortName(side) {
  return side === 1 ? source.value.client_short_name || source.value.client_name : names.client_short_name.trim()
}

let controller
onBeforeUnmount(() => controller?.abort())

async function discardChanges() {
  if (!source.value || (!Object.keys(assignments.value).length &&
    nameFields.value.every(({ key }) => names[key] === (source.value[key] || '')))) return true
  return ElMessageBox.confirm('当前填写的新客户名称和资料分配将被清空，是否继续？', '放弃本次拆分', {
    type: 'warning', confirmButtonText: '继续', cancelButtonText: '保留当前内容',
  }).then(() => true, () => false)
}

function reset() {
  prepared.value = null
  lastSplit.value = null
  preview.value = null
  assignments.value = {}
  error.value = ''
  stale.value = false
  endDrag()
  searchRevision.value++
}

async function clear() {
  if (!busy.value && await discardChanges()) reset()
}

async function load(id) {
  if (busy.value || !props.canWrite) return
  const reloading = source.value?.id === id
  if (!reloading && !await discardChanges()) return
  const request = controller = new AbortController()
  processing.value = 'prepare'
  try {
    const result = await prepareClientSplit(id, request.signal)
    if (request.signal.aborted) return
    // 编号可能已被其他窗口使用。原档案未变时，保留已核对的分配和新名称。
    if (reloading && result.revision && result.revision === prepared.value.revision) {
      const changed = prepared.value.new_code !== result.new_code
      prepared.value = result
      error.value = ''
      stale.value = false
      if (changed) ElMessage.warning('已更新新客户编号，名称和分配已保留。请重新预览并核对编号。')
      return
    }
    if (reloading && !await discardChanges()) return
    reset()
    prepared.value = result
    Object.assign(names, copySplitNames(result.source))
    await nextTick()
    form?.clearValidate()
    board.value?.closest('.client-split')?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  } catch (e) {
    if (!request.signal.aborted) error.value = getLocalizedErrorMessage(e, '读取资料失败，请重试。')
  } finally {
    processing.value = ''
  }
}

function assign(item, side) {
  if (!assignable.value) return
  error.value = ''
  assignSplitItem(assignments.value, groups.value, item, side)
}

function startDrag(event, side) {
  if (!assignable.value) return event.preventDefault()
  dragSide.value = side
  event.dataTransfer.effectAllowed = 'copy'
  event.dataTransfer.setData('application/x-client-split', String(side))
}

function endDrag() {
  dragSide.value = null
  dropKey.value = null
}

function allowDrop(event, key) {
  if (!dragSide.value || !assignable.value) return
  event.preventDefault()
  event.dataTransfer.dropEffect = 'copy'
  dropKey.value = key
}

function leave(event, key) {
  if (dropKey.value === key && !event.currentTarget.contains(event.relatedTarget)) dropKey.value = null
}

function drop(event, item) {
  if (!dragSide.value || !assignable.value) return
  event.preventDefault()
  assign(item, dragSide.value)
  endDrag()
}

function locatePending() {
  board.value?.querySelector('.split-item.is-pending')?.focus()
}

function reportError(e, fallback) {
  error.value = getLocalizedErrorMessage(e, fallback)
  if (e.response?.status === 409 && /编号|变化|失效|重新加载|已修改/.test(error.value)) {
    stale.value = true
    if (!error.value.includes('重新加载')) error.value += ' 请重新加载客户资料。'
  }
}

async function review() {
  if (!complete.value || !assignable.value || !form) return
  processing.value = 'preview'
  error.value = ''
  const request = controller = new AbortController()
  try {
    if (!await form.validate().catch(() => false) || request.signal.aborted) return
    const payload = {
      client_id: source.value.id,
      new_code: prepared.value.new_code,
      ...Object.fromEntries(Object.entries(names).map(([field, value]) => [field, value.trim()])),
      assignments: { ...assignments.value },
      token: prepared.value.token,
    }
    const result = await previewClientSplit(payload, request.signal)
    if (request.signal.aborted) return
    if (!result.token || result.counts.original !== selected.value[1].length || result.counts.created !== selected.value[2].length) {
      stale.value = true
      error.value = '预览中的资料数量已变化，请重新加载客户资料。'
      return
    }
    preview.value = { warnings: result.warnings, payload: { ...payload, token: result.token } }
  } catch (e) {
    if (!request.signal.aborted) reportError(e, '无法预览拆分，请核对资料后重试。')
  } finally {
    processing.value = ''
  }
}

function closePreview() {
  if (!saving.value) preview.value = null
}

async function save() {
  if (saving.value || stale.value || !preview.value || !props.canWrite) return
  processing.value = 'apply'
  error.value = ''
  try {
    const payload = preview.value.payload
    const result = await applyClientSplit(payload)
    const original = source.value
    reset()
    lastSplit.value = [original, {
      id: result.new_client_id,
      client_code: result.new_code,
      client_name: payload.client_name,
      client_short_name: payload.client_short_name,
    }]
    emit('saved', [original.id, result.new_client_id])
    ElMessage.success(result.message || '已拆分客户，新客户编号为 ' + result.new_code)
  } catch (e) {
    if (['ECONNABORTED', 'ETIMEDOUT', 'ERR_NETWORK'].includes(e.code) || [502, 504].includes(e.response?.status)) {
      stale.value = true
      error.value = '尚未收到保存结果。请返回查看「调整/修改记录」，核对新客户编号后再重新加载，避免重复拆分。'
    } else {
      reportError(e, '保存失败，请核对后重试。')
    }
  } finally {
    processing.value = ''
  }
}
</script>

<style scoped>
.client-split {
  flex: none;
  margin-top: 14px;
  padding: 14px;
  min-width: 0;
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
  color: var(--el-text-color-primary);
  font-size: 14px;
  container-type: inline-size;
}
.split-heading, .split-toolbar, .split-actions, .item-header, .identity-title, .split-handle, .assign-buttons {
  display: flex;
  align-items: center;
  gap: 10px;
}
.split-heading { align-items: baseline; gap: 14px }
.split-heading h3 { margin: 0; font-size: 16px; line-height: 24px; flex: none }
details, .hint { color: var(--el-text-color-regular); line-height: 1.6 }
summary { color: var(--el-color-primary); cursor: pointer; width: fit-content }
ol { margin: 6px 0 0; padding-left: 1.6em }
.split-toolbar, .split-actions { flex-wrap: wrap }
.split-toolbar, .client-split > .el-alert { margin-top: 12px }
.split-toolbar :deep(.el-button + .el-button) { margin-left: 0 }
.split-actions { margin-left: auto }
.hint { margin: 10px 0 0 }
.split-board {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(235px, 1fr) minmax(0, 2fr);
  gap: 12px;
  margin-top: 12px;
  overflow-wrap: anywhere;
}
.split-center { grid-column: 2; grid-row: 1; display: grid; gap: 12px; align-content: start }
.split-column {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 0;
  contain: size;
  overflow-y: auto;
  padding-right: 4px;
  scrollbar-gutter: stable;
}
[data-side="1"], [data-choice="1"] {
  --side-color: var(--el-color-primary);
  --side-tint: var(--el-color-primary-light-9);
  --side-line: var(--el-color-primary-light-5);
}
[data-side="2"], [data-choice="2"] {
  --side-color: #096353;
  --side-tint: #effaf7;
  --side-line: #98d1c5;
}
.identity, .split-item, .preview-sides article { box-sizing: border-box; background: white; border-radius: 8px; padding: 12px; border: 1px solid var(--side-line, var(--el-border-color-light)) }
.identity-title { justify-content: space-between; color: var(--side-color) }
.identity-title strong { font-size: 15px }
.split-handle {
  box-sizing: border-box;
  margin: 10px 0;
  padding: 8px;
  border: 1px dashed var(--side-line);
  border-radius: 6px;
  color: var(--side-color);
  background: var(--side-tint);
  font-weight: 600;
  user-select: none;
}
.split-handle[draggable="true"] { cursor: grab; border-color: var(--side-color) }
.split-handle[draggable="true"]:active { cursor: grabbing }
.split-handle b { flex: none; display: grid; place-items: center; width: 22px; height: 22px; color: white; background: var(--side-color); border-radius: 50% }
.split-handle .el-icon { margin-left: auto }
.code-field, dl { display: grid; margin: 0; gap: 4px; font-size: 13px }
.code-field span, dt { color: var(--el-text-color-regular) }
dt, .split-names { margin-top: 10px }
dd { margin: 0; font-size: 14px }
.split-names :deep(.el-form-item) { margin-bottom: 10px }
.split-names :deep(.el-form-item:last-child) { margin-bottom: 0 }
.split-names :deep(.el-form-item__label) { margin-bottom: 4px; font-size: 13px; line-height: 20px }
.split-names :deep(.el-form-item__error) { position: static }
h4 { font-size: 14px; margin: 6px 0 0 }
.split-item { flex: none; display: grid; gap: 6px; line-height: 1.5; padding: 10px 12px }
.split-item.drop-here, .split-item:focus { outline: 2px solid var(--el-color-primary); outline-offset: -2px; background: var(--el-fill-color-light) }
.item-header { flex-wrap: wrap; gap: 5px 10px }
.item-header small { color: var(--el-text-color-secondary) }
.item-value { white-space: pre-wrap; color: var(--el-text-color-regular); display: block }
.assign-buttons { margin-left: auto; gap: 5px }
.assign-buttons button {
  border: 1px solid var(--side-line);
  background: white;
  color: var(--side-color);
  font-size: 13px;
  border-radius: 6px;
  width: 28px;
  height: 28px;
  cursor: pointer;
}
.assign-buttons button:disabled { cursor: not-allowed; opacity: .55 }
.assign-buttons button:enabled:hover { background: var(--side-tint) }
.assign-buttons button[aria-pressed="true"] { color: white; background: var(--side-color) }
.assigned-name, .pending-name { justify-self: start; padding: 2px 7px; font-size: 13px; color: var(--side-color); border-radius: 4px; background: var(--side-tint) }
.pending-name { color: #8c4a05; background: var(--el-color-warning-light-9) }
.preview-sides { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(300px, 100%), 1fr)); gap: 14px; overflow-wrap: anywhere; line-height: 1.5 }
.preview-sides h3 { color: var(--side-color); font-size: 16px; margin: 0 0 8px }
.preview-sides h4 { margin: 14px 0 2px; color: var(--side-color) }
.preview-item { border-top: 1px solid var(--el-border-color-light); padding: 7px 0 }
.preview-warnings { padding: 10px 14px; margin-bottom: 12px; background: var(--el-color-warning-light-9); color: #8c4a05; border-radius: 6px }
.preview-warnings p { margin: 4px 0; line-height: 1.5 }
:global(.client-split-preview.el-dialog) { display: flex; flex-direction: column; max-width: calc(100vw - 32px) !important; max-height: 90vh; overflow: hidden }
:global(.client-split-preview > .el-dialog__header) { flex: none }
:global(.client-split-preview > .el-dialog__body) { flex: 1; min-height: 0; overflow-y: auto }
:global(.client-split-preview > .el-dialog__footer) { flex: none; display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 8px }
@container (max-width: 850px) {
  .split-actions { margin-left: 0 }
  .split-board { grid-template-columns: repeat(2, minmax(0, 1fr)) }
  .split-center { grid-column: 1/-1; grid-template-columns: repeat(2, minmax(0, 1fr)) }
  .split-column { contain: none; max-height: 70vh }
  .assign-buttons button { width: 36px; height: 36px }
}
@container (max-width: 520px) {
  .split-board, .split-center { grid-template-columns: minmax(0, 1fr) }
  .split-column { max-height: none; overflow: visible; scrollbar-gutter: auto; padding: 0 }
}
</style>
