<template>
  <section class="tag-editor" @keydown.stop>
    <header><strong>设置标签</strong><el-button link type="primary" @click="emit('done')">完成</el-button></header>
    <div v-if="tags.length" class="tag-rows">
      <div v-for="tag in tags" :key="tag.id" class="tag-row">
        <el-checkbox :model-value="tag.keys.includes(sessionKey)" @change="toggle(tag.id, sessionKey)">
          <i :style="{backgroundColor:tag.color}" />{{ tag.name }}
        </el-checkbox>
        <el-button link @click="edit(tag)">编辑</el-button>
      </div>
    </div>
    <strong>{{ editing ? '编辑标签' : '新建标签' }}</strong>
    <el-input v-model="name" maxlength="20" size="small" placeholder="标签名称" aria-label="标签名称" @keyup.enter="submit" />
    <div class="palette">
      <button v-for="[label,value] in tagColors" :key="value" type="button" :style="{backgroundColor:value}"
        :title="label" :aria-label="label" :aria-pressed="color===value" @click="color=value">{{ color===value ? '✓' : '' }}</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="confirming">
      <p>从所有会话移除此标签？会话和消息将保留。</p>
      <footer><el-button size="small" @click="confirming=false">取消</el-button><el-button type="danger" size="small" @click="remove(editing) && edit()">确认删除</el-button></footer>
    </template>
    <footer v-else>
      <el-button v-if="editing" link type="danger" @click="confirming=true">删除标签</el-button>
      <el-button v-if="editing" size="small" @click="edit()">取消</el-button>
      <el-button size="small" type="primary" :disabled="!name.trim()" @click="submit">{{ editing ? '保存' : '新建并添加' }}</el-button>
    </footer>
    <small>仅自己可见，保存在当前浏览器</small>
  </section>
</template>
<script setup>
import { ref } from 'vue'
import { tagColors, useChatSessionTags } from '@/composables/useChatSessionTags'
const props = defineProps({ sessionKey: { type: String, required: true } })
const emit = defineEmits(['done'])
const { tags, save, toggle, remove } = useChatSessionTags()
const editing=ref(''), name=ref(''), color=ref(tagColors[0][1]), error=ref(''), confirming=ref(false)
function edit(tag) {
  editing.value = tag?.id || ''
  name.value = tag?.name || ''
  color.value = tag?.color || tagColors[0][1]
  confirming.value = false
  error.value = ''
}
function submit() {
  if (confirming.value) return
  error.value = save(editing.value, name.value, color.value, props.sessionKey)
  if (!error.value) edit()
}
</script>
<style scoped>
.tag-editor{display:grid;grid-template-columns:minmax(0,1fr);gap:9px;max-height:min(480px,65vh);overflow:auto}
.tag-editor header,.tag-row,.palette,.tag-editor footer{display:flex;justify-content:space-between;align-items:center;gap:5px}
.tag-editor footer{justify-content:flex-end}
.tag-editor footer .el-button{margin:0}
.tag-rows{max-height:180px;overflow:auto;border-bottom:1px solid var(--el-border-color)}
.tag-row .el-checkbox{margin:0;white-space:normal;height:auto;min-height:32px;overflow-wrap:anywhere;min-width:0}
.tag-row i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px}
.palette button{border:0;width:22px;height:22px;border-radius:5px;color:white;cursor:pointer;font-weight:700}
.tag-editor small{color:var(--el-text-color-secondary)}
.tag-editor p{color:var(--el-color-danger);margin:0;font-size:12px}
</style>
