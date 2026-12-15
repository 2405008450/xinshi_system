<template>
  <section v-loading="loading" class="materials-list">
    <el-alert v-if="error" type="error" :closable="false" :title="error">
      <el-button link type="primary" @click="load">重新加载</el-button>
    </el-alert>
    <template v-else-if="!loading">
      <div v-if="canEdit" class="add-row">
        <el-input v-model="name" :placeholder="label + '名称'" :maxlength="100" :disabled="adding"
          clearable @keyup.enter="add" />
        <el-button type="primary" :loading="adding" :disabled="!name.trim()" @click="add">新增{{ label }}</el-button>
      </div>
      <p v-if="!rows.length" class="empty">暂无{{ label }}</p>
      <details v-for="row in rows" :key="row.id" @toggle="openRow(row, $event)">
        <summary>{{ row.title }} <small v-if="!category">{{ row.children.length }} 个项目</small></summary>
        <div v-if="visited.has(row.id)" class="body">
          <BidDescription :row="row" :adapter="adapter" :can-edit="canEdit" :label="label" />
          <DocumentSectionAttachments :section-id="row.id" :adapter="adapter.attachments"
            :title="label + '附件'" :entity-label="label" :can-edit="canEdit" :extra-extensions="extraExtensions" />
          <template v-if="!category">
            <h4>招投标项目</h4>
            <BidMaterials :category="row" />
          </template>
        </div>
      </details>
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { hasPermission } from '@/utils/permission'
import { createProjectNoticeAdapter } from '@/api/projectNotices'
import DocumentSectionAttachments from '@/components/common/DocumentSectionAttachments.vue'
import BidDescription from './BidDescription.vue'

const props = defineProps({ category: Object })
const adapter = createProjectNoticeAdapter('bids')
const extraExtensions = '.odt .ods .odp .rtf .wps .et .dps .ofd .md .docm .xlsm .pptm .tif .tiff .gif .bmp .heic .heif .avif .psd .eps .cdr .indd .dwg .dxf .svg'.split(' ')
const canEdit = computed(() => hasPermission('projects:write'))
const label = props.category ? '招投标项目' : '项目类别'
const rows = ref(props.category?.children || [])
const visited = ref(new Set())
const name = ref('')
const adding = ref(false)
const loading = ref(false)
const error = ref('')

function openRow(row, event) {
  if (event.target.open) visited.value.add(row.id)
}

async function load() {
  if (props.category) return
  loading.value = true
  error.value = ''
  try {
    rows.value = await adapter.tree()
  } catch {
    error.value = '招投标资料加载失败'
  } finally {
    loading.value = false
  }
}

async function add() {
  if (adding.value || !name.value.trim()) return
  adding.value = true
  try {
    const row = await adapter.create({ title: name.value.trim(), parentId: props.category?.id, hasContent: true })
    rows.value.push({ ...row, children: [] })
    name.value = ''
    ElMessage.success(label + '已新增，展开即可编辑说明和上传资料')
  } catch {
    ElMessage.error('新增' + label + '失败')
  } finally {
    adding.value = false
  }
}
onMounted(load)
</script>

<style scoped>
.materials-list, .body { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; }
.add-row { display: flex; gap: 10px; max-width: 640px; }
details { border: 1px solid var(--el-border-color-light); border-radius: 8px; }
summary { padding: 12px 14px; cursor: pointer; font-weight: 600; overflow-wrap: anywhere; background: var(--el-fill-color-lighter); }
small, .empty { color: var(--el-text-color-secondary); font-weight: normal; margin-left: 10px; }
.body { padding: clamp(8px, 1.5vw, 18px); }
h4 { margin: 0; padding-top: 14px; border-top: 1px solid var(--el-border-color-light); }
</style>
