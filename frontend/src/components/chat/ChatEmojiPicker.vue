<template>
  <el-popover v-model:visible="visible" title="表情" trigger="click" placement="top-start" :width="334"
    :persistent="false" :popper-options="{ strategy: 'fixed' }" :z-index="popoverZ" popper-class="chat-emoji-popover" @after-enter="focusPanel">
    <template #reference>
      <el-button text size="small" class="chat-emoji-trigger" :disabled="disabled" title="表情"
        aria-label="表情" :aria-expanded="visible" @mousedown.prevent @click="prepare">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9.5"/><path d="M8 14q4 5 8 0M9 9v1m6-1v1"/>
        </svg>
      </el-button>
    </template>
    <div ref="panel" class="chat-emoji-panel" :style="{ '--available-height': availableHeight }" @keydown.esc.stop.prevent="dismiss">
      <div class="chat-emoji-tabs" role="group" aria-label="表情分类">
        <button v-for="(group, index) in chatEmojiGroups" :key="group.label" type="button"
          :aria-pressed="active === index" @click="active = index">{{ group.label }}</button>
        <button type="button" :aria-pressed="active === customTab" @click="active = customTab">自定义</button>
      </div>
      <div v-if="active !== customTab" :key="active" class="chat-emoji-grid" :class="{ 'is-stickers': active !== 0 }"
        role="group" :aria-label="chatEmojiGroups[active].label" @mousedown.prevent @keydown="move">
        <button v-for="item in chatEmojiGroups[active].items" :key="item.text" type="button" data-emoji :class="{ 'is-wide': active === 0 && !item.name }"
          :disabled="disabled" :title="item.label" :aria-label="item.name || item.label" @click="choose(item.text)">
          <ChatSticker :sticker="item" small :compact="!!item.name" />
        </button>
      </div>
      <ChatCustomEmojiPanel v-else-if="visible" :disabled="disabled" @choose="choose" @keydown="move" />
    </div>
  </el-popover>
  <span v-if="previews.length" class="chat-emoji-draft" title="输入框中的 ☻ 按顺序对应这些表情，删除 ☻ 即可移除">
    <span>☻</span>
    <ChatCustomEmojiImage v-for="(id, index) in previews" :key="index" :id="id" small />
  </span>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { chatOverlayZIndex } from '@/utils/chatOverlay'
import { chatEmojiGroups, insertChatEmoji } from '@/utils/chatEmoji'
import ChatSticker from './ChatSticker.vue'
import ChatCustomEmojiPanel from './ChatCustomEmojiPanel.vue'
import ChatCustomEmojiImage from './ChatCustomEmojiImage.vue'
import { customEmojiPattern, emojiMarker } from '@/utils/chatEmojiTokens'

const props = defineProps({ input: Object, disabled: Boolean, draft: String })
const previews = computed(() => Array.from((props.draft || '').matchAll(customEmojiPattern), match => match[1]))
const customTab = chatEmojiGroups.length
const visible = ref(false), active = ref(0), panel = ref(null), popoverZ = ref(2101)
const availableHeight = ref('65dvh')
let trigger
function fitPanel() {
  if (!trigger) return
  const { top, bottom } = trigger.getBoundingClientRect()
  availableHeight.value = Math.max(100, Math.floor(Math.max(top, window.innerHeight - bottom) - 78)) + 'px'
}
watch(visible, (open, _, onCleanup) => {
  if (!open) return
  fitPanel()
  window.addEventListener('resize', fitPanel)
  onCleanup(() => window.removeEventListener('resize', fitPanel))
})
function prepare(event) {
  trigger = event.currentTarget
  popoverZ.value = chatOverlayZIndex(trigger)
  fitPanel()
}
function focusPanel() {
  if (visible.value) panel.value?.querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true })
}
function dismiss() {
  visible.value = false
  trigger?.focus({ preventScroll: true })
}
watch(() => props.disabled, value => { if (value) visible.value = false })

function move(event) {
  const { key, target } = event
  if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(key)) return
  const buttons = [...event.currentTarget.querySelectorAll('button[data-emoji]:enabled')]
  const index = buttons.indexOf(target)
  if (index < 0) return
  event.preventDefault()
  if (key === 'ArrowLeft' || key === 'ArrowRight') {
    buttons[index + (key === 'ArrowLeft' ? -1 : 1)]?.focus()
    return
  }
  // 常用区末行的两张贴图各占三格，按相邻行实际位置寻找最近的按钮。
  const direction = key === 'ArrowUp' ? -1 : 1
  const center = button => button.getBoundingClientRect().left + button.offsetWidth / 2
  const top = button => button.getBoundingClientRect().top
  const distance = button => Math.abs(center(button) - center(target))
  let next
  for (let i = index + direction; buttons[i]; i += direction) {
    const button = buttons[i]
    if (top(button) === top(target)) continue
    if (next && top(next) !== top(button)) break
    if (!next || distance(button) < distance(next)) next = button
  }
  next?.focus()
}

async function choose(text) {
  if (props.disabled) return
  const input = props.input
  const field = input?.textarea
  visible.value = false
  if (!field) {
    if (!input?.insertText?.(text)) ElMessage.warning('当前无法插入表情')
    return
  }
  const start = field.selectionStart
  const cursor = insertChatEmoji(field, text)
  if (cursor === 'tooLong') ElMessage.warning('插入表情会超过消息长度限制')
  if (cursor === 'unavailable') ElMessage.warning('当前无法插入表情')
  await nextTick()
  if (field.isConnected && !props.disabled) {
    field.focus({ preventScroll: true })
    if (typeof cursor === 'number') {
      const position = text.startsWith('[表情#') && field.value[start] === emojiMarker ? start + 1 : cursor
      field.setSelectionRange(position, position)
    }
  }
}
</script>

<style scoped>
:global(.el-popper.chat-emoji-popover){box-sizing:border-box;max-width:calc(100vw - 24px);padding:10px;border-radius:12px}
.chat-emoji-trigger.el-button{width:28px;height:28px;padding:0;flex:none;margin:0;color:#475569;border-radius:6px}
.chat-emoji-panel{display:flex;flex-direction:column;max-height:min(420px,65dvh,var(--available-height));gap:6px}
.chat-emoji-draft{display:inline-flex;align-items:center;gap:3px;max-width:min(32vw,180px);overflow-x:auto;color:#64748b;scrollbar-width:thin}
.chat-emoji-draft :deep(.custom-emoji-image){flex:none;width:28px;height:28px;font-size:9px;line-height:1;overflow:hidden}
.chat-emoji-panel button{appearance:none;font:inherit;cursor:pointer;border:0;background:none;color:#52647d;border-radius:7px;padding:0}
.chat-emoji-panel button:focus-visible{outline:2px solid #507baa;outline-offset:-2px}
.chat-emoji-panel button:hover{background:#edf4fc}
.chat-emoji-tabs{display:flex;gap:3px;flex:none;padding:3px;border-radius:9px;background:#f1f5f9}
.chat-emoji-tabs button{flex:1;min-height:30px;font-size:13px}
.chat-emoji-tabs button[aria-pressed=true]{background:white;color:#1e3a5f;box-shadow:0 1px 4px #142f5921;font-weight:600}
.chat-emoji-grid{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:3px;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin}
.chat-emoji-grid.is-stickers{grid-template-columns:repeat(3,minmax(0,1fr))}
.chat-emoji-grid button{display:flex;align-items:center;justify-content:center;padding:6px 1px;min-height:43px}
.chat-emoji-grid button.is-wide{grid-column:span 3}
.chat-emoji-grid:not(.is-stickers) button:not(.is-wide){padding:2px 0}
</style>
