<template>
  <div ref="panel" class="chat-custom-emoji" :aria-busy="loading || busy" @keydown.esc="cancelOnEscape">
    <input ref="fileInput" type="file" hidden accept="image/png,image/jpeg,image/gif,image/webp"
      aria-label="选择表情文件" :disabled="blocked" @change="selectFile" />
    <div v-if="error" role="alert" class="chat-custom-emoji__error">
      {{ error }}
      <button v-if="!items.length" type="button" :disabled="blocked" @click="load()">重新加载</button>
    </div>
    <p v-if="loading && !items.length" role="status">正在加载表情…</p>
    <section v-for="section in sections" v-else :key="section.source" :data-source="section.source"
      :aria-label="section.title" tabindex="-1">
      <div class="chat-custom-emoji__header">
        <strong>{{ section.title }}</strong>
        <span aria-live="polite">{{ section.items.length }}/3</span>
        <small v-if="section.items.length >= 3">已满，删除后可添加</small>
        <small v-else-if="section.source === 'upload'">表情库仅自己可见</small>
      </div>
      <div class="chat-custom-emoji__grid">
        <div v-for="(item, index) in section.items" :key="item.id" class="chat-custom-emoji__tile">
          <button type="button" class="chat-custom-emoji__insert" data-emoji
            :disabled="blocked || !item.sticker || pending === item.id" :title="item.sticker?.label || '插入表情'"
            :aria-label="`插入${section.title}的第${index + 1}个表情`" @mousedown.prevent @click="emit('choose', item.text)">
            <ChatSticker v-if="item.sticker" :sticker="item.sticker" small />
            <span v-else>暂不可用</span>
          </button>
          <button v-show="pending !== item.id" type="button" class="chat-custom-emoji__remove"
            :disabled="blocked" title="删除表情" :aria-label="`删除${section.title}的第${index + 1}个表情`"
            @click="requestRemoval(item.id, $event)">×</button>
          <div v-if="pending === item.id" class="chat-custom-emoji__confirm" role="group" aria-label="删除此表情？">
            <button type="button" :disabled="blocked" @click="cancelRemoval">取消</button>
            <button type="button" class="confirm-delete" :disabled="blocked" @click="confirmRemoval(item.id)">确认删除</button>
          </div>
        </div>
        <button v-if="section.source === 'upload' && section.items.length < 3" type="button" data-emoji
          class="chat-custom-emoji__upload" :disabled="blocked" aria-label="上传表情" @click="fileInput.click()">
          <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 4v16M4 12h16"/></svg>
          上传表情
        </button>
        <div v-for="slot in Math.max(0, 3 - section.items.length - (section.source === 'upload' ? 1 : 0))"
          :key="'empty-' + slot" class="chat-custom-emoji__empty" aria-hidden="true">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            stroke-width="1.5" stroke-linecap="round">
            <circle cx="12" cy="12" r="9"/><path d="M9 10v.5M15 10v.5M9 14q3 4 6 0"/>
          </svg>
        </div>
      </div>
      <p v-if="section.source === 'upload'">PNG、JPEG、GIF、WebP，单张不超过 10 KB。</p>
      <p v-else>点击别人发来的表情旁的「＋」即可收藏。</p>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { useChatCustomEmojis } from '@/composables/useChatCustomEmojis.js'
import { chatStickerFor } from '@/utils/chatEmoji'
import ChatSticker from './ChatSticker.vue'

const props = defineProps({ disabled: Boolean })
const emit = defineEmits(['choose'])
const { items, loading, busy, error, load, upload, remove } = useChatCustomEmojis()
const panel = ref(null), fileInput = ref(null), pending = ref(null)
const blocked = computed(() => props.disabled || loading.value || busy.value)
const sections = computed(() => [
  { source: 'upload', title: '我的上传' },
  { source: 'saved', title: '我的收藏' },
].map(section => ({
  ...section,
  items: items.value.filter(item => item.source === section.source)
    .map(item => ({ ...item, sticker: chatStickerFor(item.text) })),
})))
onMounted(() => load())

async function selectFile(event) {
  const input = event.target
  const file = input.files?.[0]
  input.value = ''
  if (blocked.value || !file) return
  pending.value = null
  await upload(file)
}

let removeButton
async function requestRemoval(id, event) {
  removeButton = event.currentTarget
  pending.value = id
  await nextTick()
  panel.value?.querySelector('.chat-custom-emoji__confirm button')?.focus()
}
async function cancelRemoval() {
  pending.value = null
  await nextTick()
  removeButton?.focus()
}
function cancelOnEscape(event) {
  if (pending.value === null) return
  event.stopPropagation()
  event.preventDefault()
  if (!blocked.value) cancelRemoval()
}
async function confirmRemoval(id) {
  const section = removeButton.closest('section')
  if (!await remove(id)) return cancelRemoval()
  pending.value = null
  await nextTick()
  const next = section.querySelector('button[data-emoji]:enabled') || section
  next.focus()
}
</script>

<style scoped>
.chat-custom-emoji{min-height:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;padding:3px 2px;color:#334155;font-size:12px;line-height:1.5}
.chat-custom-emoji section+section{margin-top:12px;padding-top:10px;border-top:1px solid #e4ebf3}
.chat-custom-emoji__header{display:flex;align-items:center;gap:6px;margin-bottom:7px;flex-wrap:wrap}
.chat-custom-emoji__header strong{font-size:13px}
.chat-custom-emoji__header span{font-variant-numeric:tabular-nums;background:#edf2f8;color:#475569;padding:0 6px;border-radius:10px}
.chat-custom-emoji__header small{margin-left:auto;color:#63748b;font-size:11px}
.chat-custom-emoji p{margin:6px 0 0;color:#64748b;overflow-wrap:anywhere}
.chat-custom-emoji__grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
.chat-custom-emoji button{appearance:none;border:0;border-radius:8px;background:none;cursor:pointer;color:inherit;font:inherit;padding:0}
.chat-custom-emoji button:disabled{opacity:.55;cursor:default}
.chat-custom-emoji button:focus-visible{outline:2px solid #507baa;outline-offset:-2px}
.chat-custom-emoji button:enabled:hover{background:#edf4fc}
.chat-custom-emoji__grid>*{display:flex;align-items:center;justify-content:center;border-radius:9px;min-width:0;min-height:86px;box-sizing:border-box}
.chat-custom-emoji__empty{color:#c3cedc;background:#f7f9fc;border:1px dashed #dce4ef}
.chat-custom-emoji button.chat-custom-emoji__upload{flex-direction:column;gap:3px;background:#f1f7ff;color:#315f9d;border:1px dashed #8ab0df}
.chat-custom-emoji__tile{position:relative;box-shadow:inset 0 0 0 1px #dce4ef;overflow:hidden}
.chat-custom-emoji__insert{display:grid;place-items:center;align-self:stretch;width:100%}
.chat-custom-emoji button.chat-custom-emoji__remove{position:absolute;top:1px;right:1px;background:#f1f5f9;color:#52647d;width:21px;height:21px;border-radius:50%;font-size:16px;line-height:1}
.chat-custom-emoji__confirm{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:center;gap:4px;padding:4px;background:#fffffff2}
.chat-custom-emoji__confirm button{min-height:29px}
.chat-custom-emoji button.confirm-delete,.chat-custom-emoji button.chat-custom-emoji__remove:enabled:hover{background:#fef2f2;color:#b91c1c}
.chat-custom-emoji button.confirm-delete:enabled:hover{background:#fee2e2}
.chat-custom-emoji__error{margin-bottom:8px;color:#b91c1c;overflow-wrap:anywhere}
.chat-custom-emoji__error button{color:#315f9d;text-decoration:underline}
</style>
