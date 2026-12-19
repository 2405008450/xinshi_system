<template>
  <section class="mine-settings">
    <el-button text class="mine-settings__toggle" :aria-expanded="expanded" @click="expanded = !expanded">左侧导航栏</el-button>
    <div v-if="expanded" class="mine-settings__body">
      <label class="mine-settings__sync">
        <strong>群聊列表跟随分组隐藏</strong>
        <el-switch v-model="syncHiddenGroups" aria-label="群聊列表跟随分组隐藏" />
      </label>
      <p>默认开启。在“会话分组与日期文件夹”中隐藏分组后，近期群聊和全部群聊也会隐藏该分组下的会话。关闭后仅隐藏分组。</p>
      <strong>我的项目 · 默认状态</strong>
      <el-button v-if="!loading&&!failed" link @click="load">刷新项目类型</el-button>
      <p v-if="loading">正在读取项目类型…</p>
      <p v-else-if="failed">项目类型加载失败 <el-button link @click="load">重试</el-button></p>
      <template v-else-if="modules.length">
        <ChatMineStatusFilters v-model="mineStatuses" :modules="modules" />
        <p>各类项目分别筛选，可多选。留空显示该类全部状态。更改自动保存在当前浏览器，仅对本账号生效。</p>
        <el-button link type="primary" @click="mineStatuses = normalizeMineStatuses()">恢复全部状态</el-button>
      </template>
      <p v-else>暂无由你担任客户经理或项目经理的项目会话。</p>
    </div>
  </section>
</template>
<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { chatRequest } from '@/api/projectChat'
import { useChatFolderPreferences } from '@/composables/useChatFolderPreferences'
import { normalizeMineStatuses } from '@/utils/chatMineStatuses'
import ChatMineStatusFilters from './ChatMineStatusFilters.vue'

const { mineStatuses, syncHiddenGroups } = useChatFolderPreferences()
const expanded = ref(false), modules = ref([]), loading = ref(false), failed = ref(false)
let controller, loaded = false
async function load() {
  controller?.abort()
  const current = new AbortController()
  controller = current
  loading.value = true
  failed.value = false
  try {
    const data = await chatRequest('sessions/history', {
      params: { mine: true, groups_only: true, limit: 1 }, signal: current.signal,
    })
    if (!current.signal.aborted) { modules.value = data.mineModules || []; loaded = true }
  } catch {
    if (!current.signal.aborted) failed.value = true
  } finally {
    if (controller === current) loading.value = false
  }
}
watch(expanded, open => { if (open && !loaded) void load() })
onBeforeUnmount(() => controller?.abort())
</script>
<style scoped>
.mine-settings { padding:0 12px 12px }
.mine-settings__sync { display:flex; align-items:center; justify-content:space-between; gap:8px }
.mine-settings__toggle { width:100%; justify-content:flex-start; font-weight:600 }
.mine-settings__body { padding:6px 10px; display:grid; gap:10px; font-size:13px }
.mine-settings__body p { margin:0; color:var(--el-text-color-secondary); line-height:1.6; font-size:12px }
.mine-settings__body .el-button { justify-self:start }
</style>
