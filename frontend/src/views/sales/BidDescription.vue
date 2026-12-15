<template>
  <div v-loading="loading">
    <div class="heading">
      <strong>{{ label }}说明</strong>
      <el-button v-if="failed" link type="primary" @click="load">重新加载说明</el-button>
      <el-button v-else-if="canEdit" size="small" type="primary" :disabled="text === saved" :loading="saving" @click="save">保存说明</el-button>
    </div>
    <el-input v-if="canEdit && !failed" v-model="text" type="textarea" :rows="4" :disabled="saving || loading"
      :placeholder="'填写' + label + '说明'" maxlength="30000" show-word-limit />
    <p v-else>{{ failed ? '说明加载失败' : text || '暂无说明' }}</p>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
const props = defineProps({ row: Object, adapter: Object, canEdit: Boolean, label: String })
const text = ref('')
const saved = ref('')
const version = ref(null)
const loading = ref(true)
const failed = ref(false)
const saving = ref(false)

async function load() {
  loading.value = true
  try {
    const detail = await props.adapter.detail(props.row.id)
    version.value = detail.updatedAt
    text.value = saved.value = detail.contentJson?.content?.map(p => p.content?.map(node => node.text).join('') || '').join('\n') || ''
    failed.value = false
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

async function save() {
  if (saving.value || loading.value || failed.value) return
  saving.value = true
  try {
    const doc = { type: 'doc', content: [{ type: 'paragraph', content: text.value ? [{ type: 'text', text: text.value }] : [] }] }
    const result = await props.adapter.saveContent(props.row.id, doc, version.value)
    version.value = result.updatedAt
    saved.value = text.value
    ElMessage.success('说明已保存')
  } catch (error) {
    ElMessage.error(error.response?.status === 409 ? '说明已被其他人更新，请复制当前内容后刷新' : '说明保存失败')
  } finally {
    saving.value = false
  }
}
onMounted(load)
</script>

<style scoped>
.heading { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
p { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
