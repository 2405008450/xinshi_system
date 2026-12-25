<template>
  <div v-if="items.length" class="mention-recipients" aria-label="消息提及人员">
    <span v-for="item in visible" :key="item.id" :class="{ 'is-highlight': item.highlight }">{{ item.label }}</span>
    <button v-if="items.length > limit" type="button" :aria-expanded="expanded" @click.stop="expanded = !expanded">
      {{ expanded ? '收起' : `展开其余 ${items.length - limit} 人` }}
    </button>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { undisplayedMentions } from '@/utils/chatMentions'

const props = defineProps({ message: { type: Object, required: true }, userId: [String, Number] })
const limit = 3
const expanded = ref(false)
const items = computed(() => undisplayedMentions(props.message, props.userId))
const visible = computed(() => expanded.value ? items.value : items.value.slice(0, limit))
</script>

<style scoped>
.mention-recipients{display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin:0 0 5px;color:#334155;font-size:12px}
.mention-recipients span{padding:1px 7px;border-radius:10px;background:#e8eef6;color:#334155;font-weight:500;overflow-wrap:anywhere}
.mention-recipients span.is-highlight{background:#fef3c7;color:#92400e}
.mention-recipients button{border:0;padding:1px 4px;background:transparent;color:var(--el-color-primary);font:inherit;cursor:pointer}
.mention-recipients button:hover{text-decoration:underline}
</style>
