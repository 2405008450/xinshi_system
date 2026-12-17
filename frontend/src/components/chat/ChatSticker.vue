<template>
  <span class="chat-sticker" :class="{ 'is-small': small, 'is-compact': compact }" :style="{ '--fur': colors[sticker.fur] }">
    <ChatCustomEmojiImage v-if="sticker.customId" :id="sticker.customId" :context="messageContext" :small="small" />
    <ChatReactionCat v-else-if="prop === 'reaction'" :face="face" />
    <svg v-else-if="face === 'bow' || face === 'kneel'" viewBox="0 0 100 80" fill="none" stroke="#393445" stroke-width="2.5"
      stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <ellipse cx="52" cy="73" rx="40" ry="4" fill="#354969" opacity=".1" stroke="none" />
      <g v-if="face === 'bow'">
        <!-- 橘猫深鞠躬，尾巴还翘着，腰先闪了。 -->
        <path d="M77 44Q94 44 91 28" stroke-width="10"/>
        <path d="M77 44Q94 44 91 28" stroke="var(--fur)" stroke-width="5"/>
        <path fill="var(--fur)" d="M34 27Q45 13 68 24Q85 31 81 52L79 69Q78 74 67 72L58 72Q53 70 58 64L61 62L58 50L39 48Z"/>
        <path fill="#fff5dc" stroke="none" d="M44 43Q64 42 66 58L61 56L59 49L46 47Z"/>
        <path d="M70 57L69 63Q63 65 65 71M73 33L67 36M77 39L71 42" stroke-width="2"/>
        <path fill="var(--fur)" d="M42 47L53 47Q58 61 49 68Q43 72 39 65L36 58Z"/>
        <path fill="var(--fur)" d="M9 43L6 26Q5 21 11 23L23 29Q29 26 36 27L44 17Q48 13 50 19L54 34Q64 46 55 56Q49 64 29 65Q10 66 7 53Q6 48 9 43Z"/>
        <path fill="#f89085" stroke="none" d="M12 38L11 28L20 33ZM40 29L46 21L49 32Z"/>
        <path d="M24 33L26 36M29 32L31 36M35 32L36 35" opacity=".35"/>
        <path d="M14 47L21 49L15 53M38 44L31 49L39 50" stroke-width="3"/>
        <path fill="#ff928e" d="M23 58Q26 50 31 57Z" stroke-width="2"/>
        <path d="M13 57L17 56M38 54L42 53" stroke="#ed7867" stroke-width="3.4"/>
        <path d="M10 53L3 53M12 58L5 61M48 48L57 45M49 53L58 54" stroke-width="1.8"/>
        <path fill="#7bdcff" d="M46 32Q39 45 48 43Q54 42 46 32Z" stroke-width="1.6"/>
        <path d="M18 18Q22 10 30 9M26 20L32 16" stroke="#7586af" stroke-width="2.6"/>
        <path fill="#ffe56c" stroke="#de5344" stroke-width="2.3" d="M62 19L54 7L66 11L73 2L74 13L86 10L76 23L75 18L69 20L67 16Z"/>
      </g>
      <g v-else>
        <!-- 双爪合十、泪眼汪汪，膝盖着地还向前滑。 -->
        <path d="M72 18H87M78 26H96M81 34H89M85 56H97" stroke="#789cca" stroke-width="3"/>
        <path d="M64 61Q84 57 79 45" stroke-width="10"/>
        <path d="M64 61Q84 57 79 45" stroke="var(--fur)" stroke-width="5"/>
        <path fill="var(--fur)" d="M34 40L56 34Q67 44 66 58L76 62Q85 60 85 67Q85 72 78 72H29Q20 72 23 64Q25 59 34 60Z"/>
        <path fill="#ffd4ae" d="M42 60Q49 63 62 60" stroke-width="2"/>
        <path fill="var(--fur)" d="M55 54Q64 57 61 64L72 65Q80 62 80 68Q80 73 74 73H43Q34 73 36 66Q38 60 48 61"/>
        <path d="M62 64L56 66M73 68L73 71" stroke-width="1.8"/>
        <path fill="var(--fur)" d="M15 21L14 7Q14 3 18 5L30 11Q40 8 49 11L60 5Q65 2 65 8L64 21Q74 34 62 42Q55 47 37 46Q16 46 12 36Q9 29 15 21Z"/>
        <path fill="#fa9695" stroke="none" d="M18 17L18 9L26 14ZM54 14L61 9L60 18Z"/>
        <path d="M33 14L34 16M39 13V16M45 14L44 16" opacity=".35"/>
        <path d="M14 32L6 31M16 37L8 40M59 31L70 29M59 36L69 39" stroke-width="1.8"/>
        <g v-for="x in [25,48]" :key="x" :transform="'translate(' + x + ' 28)'">
          <ellipse rx="6.7" ry="7.5" fill="#393445"/>
          <circle cx="-2" cy="-2.5" r="3" fill="white" stroke="none"/>
          <circle cx="2.5" cy="1" r="1.5" fill="white" stroke="none"/>
          <path d="M-6 4Q0 1 6 4L5 12Q0 17-5 12Z" fill="#82deff" stroke="#498bbd" stroke-width="1.3"/>
        </g>
        <path d="M20 19L26 17M47 17L53 19" stroke-width="2"/>
        <ellipse cx="36" cy="37" rx="3.5" ry="4" fill="#ff8d90" stroke-width="2"/>
        <path fill="var(--fur)" d="M32 53L27 44Q25 40 21 43Q17 46 24 56Q27 60 35 57"/>
        <path fill="var(--fur)" d="M48 47Q42 55 33 48L29 43Q25 40 24 45Q24 52 31 57Q45 66 54 51"/>
        <path d="M7 68L16 70L11 59L21 65" stroke="#f18b33" stroke-width="3"/>
        <path d="M10 75H33M53 76H70M88 70H97" stroke="#83aed6" stroke-width="2.2"/>
      </g>
    </svg>
    <svg v-else viewBox="0 0 100 80" fill="none" stroke="#393445" stroke-width="2.6"
      stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <ellipse cx="50" cy="72" rx="37" ry="5" fill="#354969" opacity=".09" stroke="none" />
      <g :transform="pose">
        <!-- 耳朵、脸颊和额纹 -->
        <path fill="var(--fur)" d="M17 34 16 13Q16 7 22 10L38 19Q50 16 62 19L78 10Q84 7 84 13L83 34Q92 45 86 57Q80 70 50 70Q20 70 14 57Q8 45 17 34Z" />
        <path fill="#fa9695" stroke="none" d="M21 28 21 16 33 22ZM79 28 79 16 67 22Z" />
        <path d="m43 22 1 4m6-5v6m7-5-1 4" opacity=".32" stroke-width="3.3" />
        <path d="m17 48-9-2m10 7-9 2m74-7 9-2m-10 7 9 2" stroke-width="2" />
        <path d="M23 51h6m42 0h6" stroke="#f17b83" stroke-width="5" opacity=".65" />
        <!-- 表情 -->
        <g v-if="face === 'cool'">
          <path fill="#363441" d="M21 37h23q1 13-11 12-10 0-12-12Zm35 0h23q-2 12-12 12-12 0-11-12Z" />
          <path d="M44 39q6-4 12 0"/><path stroke="white" d="m29 43 3-3m31 3 3-3" />
        </g>
        <g v-else-if="face === 'robot'">
          <rect x="20" y="31" width="60" height="19" rx="8" fill="#34394d" />
          <path d="m30 37 7 7m0-7-7 7m33-7 7 7m0-7-7 7" stroke="#91f5de" stroke-width="3" />
          <path d="M50 17V9" /><circle cx="50" cy="6" r="3.5" fill="#ff6868" />
        </g>
        <g v-else>
          <g v-for="side in [1,-1]" :key="side" :transform="side === 1 ? '' : 'translate(100 0) scale(-1 1)'">
            <path v-if="face === 'dizzy'" d="M40 47C24 53 23 32 35 34S42 48 34 44q-4-3 1-5" />
            <path v-else-if="face === 'love'" fill="#ff4d68" stroke="#bd324f" stroke-width="1.5" d="M34 49Q20 39 27 35q4-3 7 2 4-5 8-1 4 5-8 13Z" />
            <path v-else-if="['happy','smile'].includes(face) || (face === 'wink' && side === -1)" d="M27 43q6-11 13 0" stroke-width="3.6" />
            <path v-else-if="face === 'sleep'" d="M27 41q6 7 13 0" stroke-width="3.2" />
            <g v-else-if="face === 'tired'">
              <path fill="white" d="M27 40h14q-1 13-12 7Z" />
              <path d="M35 41v3m-3 6h5" />
            </g>
            <g v-else-if="face === 'panic'">
              <circle cx="34" cy="41" r="8.5" fill="white"/><circle cx="34" cy="41" r="1.4" fill="#393445"/>
              <path d="m26 31 6-2"/>
            </g>
            <g v-else>
              <ellipse cx="34" cy="41" :rx="face === 'plead' ? 7 : 3.5" :ry="face === 'plead' ? 8 : 5" fill="#393445" />
              <circle cx="33" cy="39" :r="face === 'plead' ? 3 : 1.5" stroke="none" fill="white" />
              <path v-if="face === 'doubt' && side === 1" d="m28 32 10-3"/>
              <path v-if="face === 'focus'" d="m27 32 11 3"/>
            </g>
          </g>
        </g>
        <path v-if="['dizzy','robot','tired'].includes(face)" d="m43 54 4-3 4 4 4-4 3 2" />
        <ellipse v-else-if="face === 'panic' || face === 'plead'" cx="50" cy="54" rx="5" ry="6" fill="#ff8c8d" />
        <ellipse v-else-if="face === 'sleep'" cx="50" cy="53" rx="3" ry="2" fill="#ca6a65" />
        <path v-else-if="face === 'happy' || face === 'love'" d="M42 49q8 2 16 0-1 11-8 11t-8-11Z" fill="#f87c88" />
        <path v-else d="M42 50q3 7 8 0 4 7 8 0" />
        <g v-if="['steam','headset','mic'].includes(prop)">
          <path d="M13 43C12-2 88-2 87 43" stroke-width="5"/>
          <path d="M13 43C12-2 88-2 87 43" stroke="#8096ca" stroke-width="2"/>
          <rect v-for="x in [8,80]" :key="x" :x="x" y="36" width="12" height="21" rx="5" fill="#849ae0"/>
          <path d="M86 56q-2 7-19 5"/><rect x="60" y="58" width="10" height="5" rx="2" fill="#514b68"/>
        </g>
        <g v-if="prop === 'stack' || prop === 'sweat' || prop === 'clock'">
          <path fill="#79ceff" d="M76 20q-11 14 0 14t0-14Z" stroke-width="1.8"/>
          <path d="m22 20 1 10m4-9 1 7" stroke="#747aa4" stroke-width="2.5"/>
        </g>
        <path v-if="prop === 'steam'" d="M9 30C-2 25 11 18 6 12M91 30c10-6-2-12 3-19M88 19l1-6" stroke="#eb594d" stroke-width="3.2"/>
        <path v-if="prop === 'sparkle' || prop === 'headset'" d="m12 20 3 8 7 2-7 3-3 7-2-7-7-3 7-2Zm75-16 2 6 6 2-6 2-2 6-2-6-6-2 6-2Z" fill="#ffcf56" stroke-width="1.7"/>
        <path v-if="prop === 'question' || prop === 'lens'" d="M40 9C41-2 62 1 53 9l-5 4m0 6v.3" stroke="#c65c44" stroke-width="4"/>
        <path v-if="prop === 'sleep'" d="M49 13h6l-6 6h6M60 4h9l-9 9h9" stroke="#6360af" stroke-width="3"/>
      </g>
      <!-- 工作道具 -->
      <g v-if="['edits','pencil','stack','check'].includes(prop)" stroke-width="2.1">
        <path v-if="prop === 'stack'" fill="#a4c7ff" d="m28 44 44 5-3 26-44-5Z"/>
        <path v-if="prop === 'stack'" fill="#ffde9a" d="m24 52 43-9 6 26-43 8Z"/>
        <rect x="30" :y="prop === 'stack' ? 50 : 55" width="40" :height="prop === 'stack' ? 24 : 20" rx="2" fill="white" />
        <path d="M37 61h24m-24 7h16" stroke="#9aa9bd" />
        <path v-if="prop === 'edits'" d="m35 65 5-6 3 6 5-6 3 6 6-6 3 6 5-4m-24 10 18-2" stroke="#f05752"/>
        <path v-if="prop === 'check'" d="m47 64 7 5 12-13" stroke="#27996c" stroke-width="4" />
        <path v-if="prop === 'pencil'" d="m52 67 19-20 5 5-19 20-8 2Z" fill="#ffcc50"/>
        <path v-if="prop === 'stack'" d="M38 56h24m-24 7h19m-19 6h22" stroke="#567ca6"/>
      </g>
      <g v-else-if="prop === 'lens'">
        <path d="m76 54 12 15" stroke-width="8"/>
        <circle cx="66" cy="42" r="15" fill="#a3e5ff" fill-opacity=".45" stroke-width="4"/>
        <path d="M57 38q3-5 7-5" stroke="white" stroke-width="3"/>
      </g>
      <g v-else-if="prop === 'coffee'">
        <path d="M61 60q18-6 11 6-4 4-12 2" fill="#fff"/>
        <path d="M35 55h29q0 20-8 20H43q-8 0-8-20Z" fill="white"/>
        <ellipse cx="49.5" cy="56" rx="14" ry="3" fill="#985936"/>
        <path d="M41 49q-4-3 0-7m6 7q-4-3 0-8" stroke="white"/>
        <path d="M47 64q7 0 5 6-7 0-5-6Z" fill="#c28862" stroke-width="1.4"/>
      </g>
      <g v-else-if="prop === 'clock'">
        <circle cx="73" cy="59" r="16" fill="#ff775b"/><circle cx="73" cy="59" r="12" fill="white" stroke-width="1.6"/>
        <path d="M73 51v8l6 3m-21-16 4-3m21 0 5 4M7 64h14M5 70h9"/>
      </g>
      <g v-else-if="prop === 'mail'">
        <rect x="30" y="54" width="40" height="21" rx="3" fill="#fcf7ed"/>
        <path d="m31 56 19 12 19-12" stroke="#499086"/>
      </g>
      <g v-else-if="prop === 'book'">
        <path d="M25 52q12-2 25 5 12-7 25-5v20q-14-2-25 4-11-6-25-4Zm25 5v19" fill="#a8e4cf" />
        <path d="m32 67 4-10 5 11m-7-4h5m18-4 11-2m-6 0v-2m-3 6 9 6m-3-8q-1 5-9 9" stroke-width="1.8"/>
      </g>
      <path v-else-if="prop === 'heart'" fill="#ff6684" stroke="#ae354c" d="M50 76Q23 60 36 52q8-4 14 4 6-8 14-4 13 8-14 24Z"/>
      <path v-else-if="prop === 'fly'" d="m53 53 42-21-14 35-9-10-7 8 1-11Zm13 1 29-22-23 25" fill="#b9ddff"/>
      <path v-else-if="prop === 'error'" d="m50 51 14 23H36Z" fill="#ffd35b"/>
      <path v-if="prop === 'error'" d="M50 59v5m0 5v.2"/>
      <g fill="var(--fur)" stroke-width="2.1">
        <path d="M20 70q-2-11 9-11 9 0 9 11-6 6-18 0Z"/>
        <path v-if="!['clock','lens'].includes(prop)" d="M62 70q0-11 10-11 10 0 8 11-10 6-18 0Z"/>
      </g>
    </svg>
    <span v-if="!sticker.customId">{{ compact ? sticker.name : sticker.label }}</span>
    <button v-if="canCollect" class="chat-sticker__collect" type="button" :disabled="saving"
      aria-label="添加到自定义表情" title="添加到自定义表情" @click.stop.prevent="collect" @mousedown.stop @keydown.stop>＋</button>
  </span>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { collectChatEmoji } from '@/composables/useChatCustomEmojis'
import ChatReactionCat from './ChatReactionCat.vue'
import ChatCustomEmojiImage from './ChatCustomEmojiImage.vue'
const props = defineProps({ sticker: { type: Object, required: true }, small: Boolean, compact: Boolean, messageContext: Object })
const saving = ref(false)
const canCollect = computed(() => {
  const context = props.messageContext
  if (!context?.messageId || !context.senderId) return false
  const userId = localStorage.getItem('user_id')
  return userId && context.senderId !== userId
})
async function collect() {
  if (!canCollect.value || saving.value) return
  saving.value = true
  try {
    if (await collectChatEmoji(props.messageContext, props.sticker.text)) ElMessage.success('已添加到「自定义」的收藏区')
  } catch (error) {
    ElMessage.warning(error.detail || error.message || '添加表情失败，请重试')
  } finally {
    saving.value = false
  }
}
const colors = { orange: '#ffc06c', slate: '#bdcbe1', cream: '#fff0d1', rose: '#ffbdc3', lilac: '#d5c4ff', mint: '#a8e5d9', coral: '#ff866c' }
const face = computed(() => props.sticker.face)
const prop = computed(() => props.sticker.prop)
const pose = computed(() => {
  if (['sleep', 'tired'].includes(face.value)) return 'translate(0 14) scale(1 .85)'
  if (['doubt', 'wink', 'dizzy'].includes(face.value)) return 'rotate(-7 50 45)'
  return undefined
})
</script>

<style scoped>
.chat-sticker{position:relative;display:inline-flex;flex-direction:column;align-items:center;gap:3px;color:#343146;text-align:center;font-size:14px;font-weight:700;line-height:1.35;max-width:100%;vertical-align:middle}
.chat-sticker__collect{display:grid;place-items:center;position:absolute;top:-4px;right:-4px;width:22px;height:22px;padding:0;border:1px solid #cbd5e1;border-radius:50%;background:#fff;color:#345379;box-shadow:0 1px 4px #22365520;cursor:pointer;line-height:1;font-size:16px}
.chat-sticker__collect:is(:hover,:focus-visible){background:#e0eeff;color:#174b91}
.chat-sticker__collect:disabled{cursor:wait}
@media (hover:hover){.chat-sticker:not(:hover,:focus-within) .chat-sticker__collect{opacity:0;pointer-events:none}}
.chat-sticker svg{display:block;width:108px;max-width:100%;height:auto}
.chat-sticker.is-small{font-size:11px;font-weight:500;line-height:1.3;overflow-wrap:anywhere;text-wrap:balance}
.chat-sticker.is-small svg{width:65px}
.chat-sticker.is-compact{gap:0;color:#43536a}
.chat-sticker.is-compact svg{width:48px}
</style>
