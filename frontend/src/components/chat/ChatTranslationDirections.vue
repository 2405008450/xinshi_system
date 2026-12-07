<template>
  <el-popover v-if="directions.length > 1" title="全部翻译方向" trigger="click" placement="bottom-start" :width="320" :z-index="popoverZ" popper-class="chat-translation-directions-popover">
    <template #reference>
      <button type="button" class="chat-translation-directions chat-translation-directions--multiple" :title="directions.join('；')" :aria-label="`查看全部${directions.length}个翻译方向`" @mousedown.stop @dblclick.stop @click.stop="popoverZ = chatOverlayZIndex($event.currentTarget)">
        <span>翻译方向：{{ directions[0] }}</span><small>（{{ directions.length }}项）▾</small>
      </button>
    </template>
    <ul><li v-for="direction in directions" :key="direction">{{ direction }}</li></ul>
  </el-popover>
  <span v-else class="chat-translation-directions" :title="directions[0] || '未填写'" @mousedown.stop>翻译方向：{{ directions[0] || '未填写' }}</span>
</template>
<script setup>
import { computed, ref } from 'vue'
import { chatOverlayZIndex } from '@/utils/chatOverlay'
const props = defineProps({ value: { type: String, default: '' } })
const popoverZ = ref(100020)
const directions = computed(() => [...new Set(props.value.split(/[；;\n]+/).map(value => value.trim()).filter(Boolean))])
</script>
<style scoped>
.chat-translation-directions{display:inline-flex;align-items:center;gap:4px;min-width:0;max-width:100%;font:inherit;font-size:12px;line-height:20px;color:#475569;vertical-align:middle;user-select:text;cursor:text}
.chat-translation-directions--multiple{padding:0;border:0;background:transparent;text-align:left;cursor:pointer}
.chat-translation-directions--multiple>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chat-translation-directions small{flex:none;font:inherit}
.chat-translation-directions--multiple:hover{color:#334155;text-decoration:underline}
.chat-translation-directions--multiple:focus-visible{outline:2px solid #64748b;outline-offset:2px;border-radius:3px}
</style>
<style>
.chat-translation-directions-popover{max-width:calc(100vw - 32px);box-sizing:border-box}
.chat-translation-directions-popover ul{max-height:min(320px,60vh);overflow:auto;margin:0;padding-left:20px;line-height:1.8;overflow-wrap:anywhere}
</style>
