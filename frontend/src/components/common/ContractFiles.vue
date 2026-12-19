<template>
  <div class="contract-files">
    <div v-if="!readonly" class="contract-files__tools">
      <input ref="picker" type="file" hidden multiple :accept="editorAttachmentAccept" @change="upload">
      <el-button size="small" :disabled="disabled || uploading" :loading="uploading" @click="picker.click()">
        {{ uploading ? progress : '上传合同文件' }}
      </el-button>
      <span>可多选或追加文件，支持 PDF、Office、图片等，每个文件不超过 20 MB</span>
    </div>
    <span v-else-if="!items.length" class="contract-files__empty">暂无合同文件</span>
    <ul v-if="items.length" class="contract-files__list">
      <li v-for="(item, index) in items" :key="item.id">
        <button type="button" class="contract-files__name" :title="item.name" :disabled="!!opening"
          @click="open(item, true)">{{ item.name }}</button>
        <div class="contract-files__actions">
          <el-button link type="primary" :loading="opening===item.id+'-preview'" :disabled="!!opening"
            @click="open(item, true)">查看</el-button>
          <el-button link type="primary" :loading="opening===item.id+'-download'" :disabled="!!opening"
            @click="open(item, false)">下载</el-button>
          <el-button v-if="!readonly" link type="danger" :disabled="disabled || uploading"
            @click="remove(index)">移除</el-button>
        </div>
      </li>
    </ul>
    <div v-if="error" class="contract-files__error" role="alert">{{ error }}</div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import api from '@/api'
import { checkEditorAttachment, editorAttachmentAccept } from '@/utils/editorAttachmentFiles'
import { downloadBlob, openFilePreview } from '@/utils/filePreview'
import { screenshotIds } from '@/utils/screenshotReferences'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  readonly: Boolean,
  disabled: Boolean,
})
const emit = defineEmits(['update:modelValue', 'uploading-change'])
const picker = ref(null)
const uploading = ref(false)
const progress = ref('')
const opening = ref('')
const error = ref('')
const controller = new AbortController()
const { signal } = controller
const items = computed(() => (props.modelValue || []).map((value, index) => {
  const [id] = screenshotIds(value)
  const name = new URLSearchParams(String(value).split('&').slice(1).join('&')).get('name')
  return { id, name: name || '合同文件 ' + (index + 1) }
}))

function remove(index) {
  emit('update:modelValue', props.modelValue.filter((_, i) => i !== index))
}

async function upload(event) {
  const selected = Array.from(event.target.files || [])
  event.target.value = ''
  if (!selected.length || uploading.value || props.readonly || props.disabled) return
  const account = localStorage.getItem('token')
  const failures = []
  const uploaded = []
  error.value = ''
  uploading.value = true
  emit('uploading-change', true)
  try {
    for (const [index, file] of selected.entries()) {
      if (signal.aborted || account !== localStorage.getItem('token')) return
      progress.value = '上传中 ' + (index + 1) + '/' + selected.length
      try {
        checkEditorAttachment(file)
        const data = new FormData()
        data.append('file', file)
        const saved = await api.post('/editor-screenshots/contract-file', data, {
          headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000, signal, skipDraftSubmit: true,
        })
        if (signal.aborted || account !== localStorage.getItem('token')) return
        if (!screenshotIds(saved?.reference).length) throw new Error('未取得文件引用，请重试')
        uploaded.push(saved.reference)
      } catch (exception) {
        if (signal.aborted || account !== localStorage.getItem('token')) return
        failures.push(file.name + '　' + (exception.detail || exception.message || '上传失败，请重试'))
      }
    }
    if (uploaded.length) emit('update:modelValue', [...(props.modelValue || []), ...uploaded])
    error.value = failures.join('\n')
  } finally {
    if (!signal.aborted) {
      uploading.value = false
      emit('uploading-change', false)
    }
  }
}

async function open(item, preview) {
  if (opening.value) return
  error.value = ''
  opening.value = item.id + (preview ? '-preview' : '-download')
  const account = localStorage.getItem('token')
  try {
    const blob = await api.get('/editor-screenshots/' + item.id, {
      screenshotIds: [item.id], responseType: 'blob', timeout: 120000, signal,
    })
    if (signal.aborted || account !== localStorage.getItem('token')) return
    const name = blob.attachmentName || item.name
    if (preview) openFilePreview(blob, name)
    else downloadBlob(blob, name)
  } catch (exception) {
    if (!signal.aborted) error.value = exception.detail || exception.message || '合同文件读取失败，请重试'
  } finally {
    opening.value = ''
  }
}

onBeforeUnmount(() => {
  controller.abort()
  if (uploading.value) emit('uploading-change', false)
})
</script>

<style scoped>
.contract-files { width: 100%; min-width: 0; font-size: 13px; line-height: 1.6; }
.contract-files__tools, .contract-files__list li { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; }
.contract-files__tools span, .contract-files__empty { color: var(--el-text-color-secondary); font-size: 12px; }
.contract-files__list { max-height: 220px; overflow: auto; padding: 0; margin: 4px 0 0; list-style: none; }
.contract-files__list li { border-bottom: 1px solid var(--el-border-color-lighter); padding: 5px 0; }
.contract-files__name { flex: 1 1 150px; min-width: 0; cursor: pointer; font: inherit; text-align: left; color: var(--el-color-primary); overflow-wrap: anywhere; padding: 0; border: none; background: transparent; }
.contract-files__name:hover { text-decoration: underline; }
.contract-files__actions { display: inline-flex; }
.contract-files__actions .el-button + .el-button { margin-left: 5px; }
.contract-files__error { margin-top: 4px; color: var(--el-color-danger); white-space: pre-line; overflow-wrap: anywhere; }
</style>
