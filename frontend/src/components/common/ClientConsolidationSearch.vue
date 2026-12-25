<template>
  <div v-click-outside="close" class="consolidation-search" @keydown.esc="close">
    <el-input v-model="keyword" :disabled="busy" clearable placeholder="搜索客户编号、简称或全称" :aria-label="split ? '查找要拆分的客户' : '查找要合并的客户'"
      @input="schedule" @keydown.enter.prevent="query()" @focus="!visible && schedule(keyword)" />
    <el-button :disabled="busy" @click="query()">查询</el-button>
    <div v-if="visible" class="search-results">
      <div v-if="loading" role="status">正在查找客户…</div>
      <div v-else-if="error" role="alert">{{ error }}</div>
      <div v-else-if="!options.length" role="status">没有匹配的客户，请换个关键词。</div>
      <template v-else>
        <div v-if="options.length === 50">仅显示前 50 名客户，可补充关键词缩小范围。</div>
        <button v-for="row in options" :key="row.id" type="button"
          :disabled="busy || included.includes(row.id)" @click="add(row.id)">
          <span>
            <strong>{{ row.client_short_name || row.client_name }}</strong>
            <span v-if="row.client_name && row.client_name !== row.client_short_name">{{ row.client_name }}</span>
            <small>{{ row.client_code }}</small>
          </span>
          <span v-if="split">{{ included.includes(row.id) ? '已选择' : '选择' }}</span>
          <span v-else>{{ included.includes(row.id) ? '已加入' : '加入' }}</span>
        </button>
      </template>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref } from 'vue'
import vClickOutside from 'element-plus/es/directives/click-outside/index.mjs'
import { getClientOptions } from '@/api/clients'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'

defineProps({ included: { type: Array, required: true }, busy: Boolean, split: Boolean })
const emit = defineEmits(['add'])
const keyword = defineModel({ type: String, default: '' })
const visible = ref(false)
const options = ref([])
const error = ref('')
const loading = ref(false)
let timer
let controller

function cancel() {
  clearTimeout(timer)
  controller?.abort()
  controller = null
}
function close() {
  cancel()
  visible.value = false
}
function add(id) {
  close()
  keyword.value = ''
  emit('add', id)
}
function schedule(value) {
  cancel()
  visible.value = loading.value = true
  if (!value.trim()) return query('')
  timer = setTimeout(query, 400)
}
async function query(search = keyword.value) {
  cancel()
  const request = controller = new AbortController()
  visible.value = loading.value = true
  error.value = ''
  try {
    const result = await getClientOptions({ keyword: search.trim() }, { signal: request.signal })
    if (request === controller) options.value = result
  } catch (e) {
    if (request === controller) error.value = getLocalizedErrorMessage(e, '查询失败，请重试。')
  } finally {
    if (request === controller) loading.value = false
  }
}
onBeforeUnmount(cancel)
</script>

<style scoped>
.consolidation-search { position: relative; display: flex; gap: 8px; flex: 0 1 390px; min-width: 0 }
.search-results { position: absolute; top: calc(100% + 6px); left: 0; z-index: 4; box-sizing: border-box; width: 100%; max-height: min(46vh, 420px); overflow-y: auto; background: white; border: 1px solid var(--el-border-color-light); border-radius: 8px; box-shadow: var(--el-box-shadow-light) }
.search-results > div, .search-results button { padding: 10px 14px; font-size: 14px; color: var(--el-text-color-secondary) }
.search-results button { display: flex; width: 100%; align-items: center; gap: 14px; text-align: left; justify-content: space-between; background: transparent; color: var(--el-text-color-primary); border: none; cursor: pointer }
.search-results button + button { border-top: 1px solid var(--el-border-color-lighter) }
.search-results button:disabled { cursor: default; color: var(--el-text-color-secondary) }
.search-results button:enabled:is(:hover, :focus-visible) { background: var(--el-fill-color-light) }
.search-results button > span:first-child { display: grid; gap: 3px; overflow-wrap: anywhere }
.search-results button > span:last-child { flex: none; color: var(--el-color-primary) }
.search-results small { font-size: 13px; color: var(--el-text-color-secondary) }
</style>
