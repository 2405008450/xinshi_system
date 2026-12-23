<template>
  <span ref="root" @copy="copySelectedImage" @click.capture="preparePreview" class="screenshot-text" :class="{ 'screenshot-text--with-images': ids.length }">
    <template v-for="(part, position) in parts" :key="position">
      <span v-if="!part.id && showText && (!ids.length || part.text.trim())" class="screenshot-plain">
        <ChatTalentText :chat-stickers="chatStickers" :message-context="messageContext" :text="ids.length ? part.text.replace(/^\n|\n$/g, '') : part.text" />
      </span>
      <span v-else-if="part.id" class="screenshot-preview">
        <template v-for="id in [part.id]" :key="id">
        <a v-if="files[id]?.extension" class="screenshot-document" :class="{'invoice-drag-handle':invoiceDrag}" :href="files[id].url"
          :download="invoiceFilename(id,ids.indexOf(id))" :draggable="invoiceDrag && !files[id].name && files[id].extension!=='ai'" @click.stop @dragstart="dragInvoice($event,id,ids.indexOf(id))">下载 {{ files[id].name || (files[id].extension==='ai'?'AI设计文件':files[id].extension.toUpperCase()+' 发票') }}</a>
        <el-image v-else-if="files[id]" :src="files[id].url" :preview-src-list="imageUrls" :z-index="previewZIndex" :initial-index="imageUrls.indexOf(previewUrls[id] || files[id].url)" preview-teleported fit="contain" @click.stop />
        <span v-else-if="errors[id]" class="screenshot-error" role="status">{{ errors[id] }} <el-button link size="small" @click.stop="retryImage(id)">重新加载</el-button></span>
        <span v-else :class="useThumbnail ? 'screenshot-placeholder' : ''">正在加载附件…</span>
        <el-button v-if="files[id]&&!files[id].extension" class="screenshot-copy-image" link size="small" @click.stop="copyImage(id)">复制图片</el-button>
        <button v-if="removable" type="button" class="screenshot-remove-btn" :aria-label="files[id]?.extension ? '移除附件' : '移除截图'" @click.stop="$emit('remove',id)">×</button>
        <el-button v-if="['pdf','ofd'].includes(files[id]?.extension)" link @click.stop="previewDocument(id)">查看</el-button>
        <template v-if="invoiceDrag && files[id]?.fileExtension && !files[id].name && files[id].extension!=='ai'">
          <a v-if="!files[id].extension" class="invoice-drag-handle" :href="files[id].url" :download="invoiceFilename(id,ids.indexOf(id))" draggable="true"
            @click.stop @dragstart="dragInvoice($event,id,ids.indexOf(id))">下载或拖动截图</a>
          <template v-if="desktopDrag">
            <el-button v-if="!files[id].nativeToken" link :loading="files[id].preparing" @click.stop="prepareInvoice(id,ids.indexOf(id))">准备拖出</el-button>
            <span v-else class="invoice-drag-handle" draggable="true" @dragstart="dragNativeInvoice($event,id)">拖到桌面、微信或企微</span>
          </template>
        </template>
        </template>
      </span>
    </template>
  </span>
</template>
<script setup>
import { cachedChatImage } from '@/utils/chatLocal'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useZIndex, ElMessage } from 'element-plus'
import {openFilePreview} from '@/utils/filePreview'
import {copyImageBlob} from '@/utils/imageClipboard'
import ChatTalentText from '@/components/chat/ChatTalentText.vue'
import api from '@/api'
import { invoiceDragType, screenshotIds, screenshotParts } from '@/utils/screenshotReferences'
import { buildScreenshotCacheKey, screenshotCache } from '@/utils/screenshotCache'
import { screenshotLoadError } from '@/utils/screenshotLoadError'
const props = defineProps({ text: { type: String, default: '' }, showText: { type: Boolean, default: true }, removable: Boolean, chatStickers: Boolean, messageContext: Object, chatMessageId: [String, Number], chatKind: String, invoiceDrag: Boolean, invoiceOrderNo: String })
defineEmits(['remove'])
const parts = computed(() => screenshotParts(props.text, true))
const ids = computed(() => screenshotIds(props.text)), files = ref({}), previewUrls = ref({}), errors = ref({})
const useThumbnail = computed(() => Boolean(props.chatMessageId) && !props.invoiceDrag)
const imageUrls = computed(() => ids.value.filter(id => files.value[id] && !files.value[id].extension).map(id => previewUrls.value[id] || files.value[id].url))
const documentExtensions = { 'application/pdf': 'pdf', 'application/ofd': 'ofd', 'application/postscript':'ai' }
const root = ref(null), previewZIndex = ref(), { nextZIndex } = useZIndex()
const shouldLazyLoad = computed(() => Boolean(props.chatMessageId) && !props.invoiceDrag && typeof IntersectionObserver !== 'undefined')
const inViewport = ref(!shouldLazyLoad.value)
let observer = null

function currentUserId() {
  try { return localStorage.getItem('user_id') || '' } catch { return '' }
}

function buildRequestParams(variant) {
  const params = {}
  if (props.chatMessageId) {
    params.chat_message_id = props.chatMessageId
    params.chat_kind = props.chatKind || 'project'
  }
  if (variant === 'thumb') params.variant = 'thumb'
  return params
}

async function fetchImageEntry(id, variant, { retainBlob = false } = {}) {
  const key = buildScreenshotCacheKey({ userId: currentUserId(), id, variant, retainBlob })
  const fetchBlob = () => api.get(`/editor-screenshots/${id}`, {
      responseType: 'blob',
      timeout: 60000,
      screenshotIds: [id],
      params: buildRequestParams(variant),
    })
  return screenshotCache.fetch(
    key,
    props.chatMessageId ? () => cachedChatImage([props.chatKind, props.chatMessageId, id, variant].join(":"), fetchBlob) : fetchBlob,
    { retainBlob },
  )
}

function upgradePreviewOriginals() {
  if (!useThumbnail.value) return
  for (const id of ids.value) {
    const currentFile = files.value[id]
    if (!currentFile || currentFile.extension || previewUrls.value[id]) continue
    void fetchImageEntry(id, 'original').then(entry => {
      if (ids.value.includes(id)) {
        previewUrls.value = { ...previewUrls.value, [id]: entry.url }
      }
    }).catch(() => { /* 原图升级失败时保留缩略图预览，不打断查看。 */ })
  }
}

function preparePreview(event) {
  if (!event.target.closest('.el-image')) return
  // 预览挂到 body，必须高于进度窗口及其嵌套弹窗的自定义层级。
  let level = nextZIndex()
  for (let element = root.value; element; element = element.parentElement) {
    const parentLevel = Number.parseInt(getComputedStyle(element).zIndex, 10)
    if (Number.isFinite(parentLevel)) level = Math.max(level, parentLevel + 1)
  }
  previewZIndex.value = level
  upgradePreviewOriginals()
}
const imageExtensions = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/gif': 'gif' }
const desktopDrag = Boolean(window.xinshiDesktop?.prepareInvoiceFile && window.xinshiDesktop?.dragStatementFile)
async function copyImage(id){try{await copyImageBlob(files.value[id].blob);ElMessage.success('图片已复制，可直接粘贴到Word')}catch(e){ElMessage.error(e.message||'图片复制失败，请先下载图片')}}
function copySelectedImage(event){const selection=window.getSelection();if(!selection?.rangeCount)return;const selected=selection.getRangeAt(0).cloneContents();const images=[...selected.querySelectorAll('img')];if(images.length!==1)return;const entry=Object.entries(files.value).find(([,file])=>file.url===images[0].src&&!file.extension);if(!entry)return;event.preventDefault();event.stopPropagation();void copyImage(entry[0])}

function invoiceStem(index) {
  const orderNo = props.invoiceOrderNo?.replace(/[^a-z0-9.-]/gi, '_')
  return orderNo ? `${orderNo}-发票-${index+1}` : `发票-${index+1}`
}

async function previewDocument(id) {
  const file = files.value[id]
  if (!file?.extension) return
  try {
    const blob = file.blob || (await fetchImageEntry(id, 'original', { retainBlob: true })).blob
    if (files.value[id] === file) await openFilePreview(blob, invoiceFilename(id, ids.value.indexOf(id)))
  } catch (error) {
    ElMessage.error(error.detail || error.message)
  }
}

function invoiceFilename(id, index) {
  if(files.value[id]?.name)return files.value[id].name
  if(files.value[id]?.extension==='ai')return `设计文件-${index+1}.ai`
  return `${invoiceStem(index)}.${files.value[id].fileExtension}`
}

function dragInvoice(event, id, index) {
  if (!props.invoiceDrag) return
  event.stopPropagation()
  if (!event.dataTransfer) return
  const { blob, url } = files.value[id]
  const name = invoiceFilename(id, index)
  event.dataTransfer.effectAllowed = 'copy'
  event.dataTransfer.clearData()
  event.dataTransfer.setData('DownloadURL', `${blob.type}:${name}:${url}`)
  event.dataTransfer.setData(invoiceDragType, JSON.stringify({url,name}))
  event.dataTransfer.items?.add(new File([blob], name, {type:blob.type}))
}

async function prepareInvoice(id, index) {
  const file = files.value[id]
  if (file.preparing) return
  file.preparing = true
  try {
    const base64 = await new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result).split(',')[1])
      reader.onerror = () => reject(reader.error)
      reader.readAsDataURL(file.blob)
    })
    if (files.value[id] !== file) return
    const result = await window.xinshiDesktop.prepareInvoiceFile({
      name: invoiceStem(index), extension: file.fileExtension, base64,
    })
    file.nativeToken = result.token
  } catch {
    ElMessage.error('桌面拖出准备失败，请重试或先下载附件')
  } finally {
    file.preparing = false
  }
}

function dragNativeInvoice(event, id) {
  event.preventDefault()
  event.stopPropagation()
  window.xinshiDesktop.dragStatementFile(files.value[id].nativeToken)
}
let version = 0
async function loadImage(id,current){
  if(files.value[id])return
  delete errors.value[id]
  try{
    const entry=await fetchImageEntry(id,useThumbnail.value?'thumb':'original',{retainBlob:props.invoiceDrag})
    if(current!==version)return
    const extension=entry.name?entry.name.split('.').pop().toLowerCase():documentExtensions[entry.type]||(!entry.type.startsWith('image/')?'file':undefined)
    files.value[id]={url:entry.url,name:entry.name,blob:props.invoiceDrag?entry.blob:undefined,extension,fileExtension:extension||imageExtensions[entry.type]}
    delete errors.value[id]
  }catch(error){if(current===version)errors.value[id]=screenshotLoadError(error)}
}
function retryImage(id){if(ids.value.includes(id))void loadImage(id,version)}

function observeViewport() {
  if (!shouldLazyLoad.value || inViewport.value || !root.value) return
  if (observer) return
  observer = new IntersectionObserver(
    entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        inViewport.value = true
        observer?.disconnect()
        observer = null
      }
    },
    { rootMargin: '240px 0px' },
  )
  observer.observe(root.value)
}

onMounted(() => {
  observeViewport()
})

watch([() => ids.value.join(','), () => props.chatMessageId, () => props.chatKind, () => inViewport.value, () => useThumbnail.value], async () => {
  const current = ++version
  for (const id of Object.keys(files.value)) {
    if (ids.value.includes(id)) continue
    delete files.value[id]
  }
  for (const id of Object.keys(previewUrls.value)) {
    if (ids.value.includes(id)) continue
    delete previewUrls.value[id]
  }
  if (!ids.value.length) return
  if (shouldLazyLoad.value && !inViewport.value) {
    observeViewport()
    return
  }
  await Promise.all(ids.value.map(id=>loadImage(id,current)))
}, { immediate: true })
onBeforeUnmount(() => {
  ++version
  observer?.disconnect()
  observer = null
})
</script>
<style scoped>
.screenshot-document { padding: 6px 30px 6px 8px; color: var(--el-color-primary); font-size: 13px; }
.invoice-drag-handle { cursor: grab; padding: 5px 8px; color: var(--el-color-primary); border: 1px solid var(--el-border-color); border-radius: 4px; }
.invoice-drag-handle:active { cursor: grabbing; }
</style>
<style scoped>.screenshot-preview .screenshot-copy-image{position:static;width:auto;height:auto;border:0;background:transparent;align-self:flex-start;padding:3px 0;font-size:11px}</style>
<style scoped>.screenshot-text--with-images{display:inline-flex;flex-direction:column;align-items:flex-start;gap:6px;max-width:100%;white-space:normal;vertical-align:top}.screenshot-plain{white-space:pre-wrap;overflow-wrap:anywhere}.screenshot-preview{position:relative;display:inline-flex;flex-direction:column;align-self:flex-start;width:fit-content;max-width:280px;min-width:80px;font-size:11px;color:#94a3b8}.screenshot-preview .el-image{max-width:280px;height:130px;border:1px solid #e2e8f0;border-radius:6px}.screenshot-placeholder{display:inline-flex;align-items:center;justify-content:center;width:180px;max-width:100%;height:130px;box-sizing:border-box;border:1px solid #e2e8f0;border-radius:6px;background:#f8fafc;color:#94a3b8;font-size:11px}.screenshot-error{font-size:11px;color:#94a3b8}.screenshot-preview .screenshot-remove-btn{position:absolute;right:4px;top:4px;z-index:1;display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;padding:0;border:1px solid #cbd5e1;border-radius:50%;background:rgba(255,255,255,.94);color:#475569;font-size:14px;line-height:1;box-shadow:0 1px 3px rgba(15,23,42,.12);cursor:pointer;transition:color .15s ease,border-color .15s ease,background-color .15s ease}.screenshot-preview .screenshot-remove-btn:hover{color:#ef4444;border-color:#fca5a5;background:#fef2f2}</style>
