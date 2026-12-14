<template>
  <el-popover trigger="click" placement="bottom-end" :width="218" popper-class="chat-session-popover chat-tag-filter">
    <template #reference>
      <el-button link size="small" :type="selected.length ? 'primary' : 'default'" aria-label="筛选标签" @mousedown.stop>
        <el-icon><Filter /></el-icon>标签{{ selected.length ? ' (' + selected.length + ')' : '' }}
      </el-button>
    </template>
    <div class="tag-filter-head"><strong>筛选标签</strong><el-button link type="primary" @click="selected=[]">清空</el-button></div>
    <div v-if="!tags.length" class="tag-note">点击会话右侧的 ⋯，选择“设置标签”即可新建。</div>
    <template v-else>
      <p class="tag-note">匹配任一所选标签</p>
      <el-checkbox-group v-model="selected" class="tag-options">
        <el-checkbox v-for="tag in tags" :key="tag.id" :value="tag.id">
          <i :style="{backgroundColor:tag.color}" />{{ tag.name }}
        </el-checkbox>
      </el-checkbox-group>
    </template>
  </el-popover>
</template>
<script setup>
import { watch } from 'vue'
import { Filter } from '@element-plus/icons-vue'
import { useChatSessionTags } from '@/composables/useChatSessionTags'
const selected = defineModel({ type: Array, required: true })
const { tags } = useChatSessionTags()
watch(tags, rows => { selected.value = selected.value.filter(id => rows.some(tag => tag.id === id)) })
</script>
<style scoped>
.tag-filter-head{display:flex;justify-content:space-between;align-items:center}
.tag-options{display:grid;max-height:min(300px,45vh);overflow-y:auto}
.tag-options .el-checkbox{margin:0;height:auto;min-height:30px;white-space:normal;overflow-wrap:anywhere}
.tag-options i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}
.tag-note{font-size:12px;color:var(--el-text-color-secondary);margin:6px 0}
</style>
<style>.chat-tag-filter.el-popper{z-index:100030!important}</style>
