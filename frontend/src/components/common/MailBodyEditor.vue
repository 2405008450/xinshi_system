<template>
  <div
    class="mail-body-editor"
    :class="{ 'is-dragging': dragging, 'is-readonly': readonly }"
    @dragenter.prevent="dragging = true"
    @dragover.prevent
    @dragleave.self="dragging = false"
    @drop.prevent="handleDrop"
  >
    <div v-if="!readonly" class="mail-body-editor__toolbar">
      <el-upload
        :show-file-list="false"
        :http-request="({ file }) => addFile(file)"
        accept="image/jpeg,image/png,image/webp"
        multiple
        :disabled="uploading"
      >
        <el-button size="small" :loading="uploading">插入图片</el-button>
      </el-upload>
      <el-upload :show-file-list="false" :http-request="({file})=>addFile(file)" :accept="editorAttachmentAccept" multiple :disabled="uploading">
        <el-button size="small" :loading="uploading" :title="editorAttachmentHint">上传附件</el-button>
      </el-upload>
      <span>图片合计8MB；附件单个20MB；图片及附件合计40MB</span>
      <strong>{{ images.length }} 个图片／附件 · {{ formattedTotalSize }}</strong>
    </div>
    <EditorContent
      v-if="editor"
      :editor="editor"
      class="mail-body-editor__content"
      :style="{ minHeight }"
      @paste="handlePaste"
    />
    <div v-if="dragging" class="mail-body-editor__drop-mask">释放后插入图片</div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { EditorContent, useEditor } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import Image from '@tiptap/extension-image'
import {Node,mergeAttributes} from '@tiptap/core'
import api from '@/api'
import {isEditorAttachment,checkEditorAttachment,editorAttachmentAccept,editorAttachmentHint} from '@/utils/editorAttachmentFiles'
import { ElMessage } from 'element-plus'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import {
  deleteMailInlineImage,
  getMailInlineImageContent,
  uploadMailInlineImage
} from '@/api/mailInlineImages'

const MAX_IMAGE_BYTES = 2 * 1024 * 1024
const MAX_TOTAL_BYTES = 8 * 1024 * 1024
const MAX_EDGE = 1920

const props = defineProps({
  modelValue: { type: String, default: '' },
  htmlValue: { type: String, default: '' },
  images: { type: Array, default: () => [] },
  imageOnly: Boolean,
  retainDraftImages: Boolean,
  readonly: Boolean,
  minHeight: { type: String, default: '220px' }
})
const emit = defineEmits([
  'update:modelValue', 'update:htmlValue', 'update:images', 'uploading-change'
])

const uploading = ref(false)
const dragging = ref(false)
const syncing = ref(false)
const draftImageIds = new Set()
const objectUrls = new Map()
const fileQueue = []
let hydrationId = 0
let disposed = false

const MailImage = Image.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      mailImageId: {
        default: null,
        parseHTML: element => element.getAttribute('data-mail-image-id'),
        renderHTML: attributes => attributes.mailImageId
          ? { 'data-mail-image-id': attributes.mailImageId }
          : {}
      }
    }
  }
}).configure({ inline: false, allowBase64: false })

const MailFile=Node.create({
  name:'mailFile',group:'block',atom:true,
  addAttributes(){return {
    mailImageId:{default:null,parseHTML:el=>el.getAttribute('data-mail-image-id'),renderHTML:attrs=>({'data-mail-image-id':attrs.mailImageId})},
    filename:{default:'附件',parseHTML:el=>el.textContent,renderHTML:()=>({})},
  }},
  parseHTML(){return [{tag:'a[data-mail-image-id]'}]},
  renderHTML({node,HTMLAttributes}){return ['a',mergeAttributes(HTMLAttributes,{class:'mail-file'}),node.attrs.filename]},
  addNodeView(){return ({node})=>{
    const dom=document.createElement('a');dom.className='mail-file';dom.textContent='下载附件 · '+node.attrs.filename;dom.href='#';dom.contentEditable='false'
    dom.onclick=async event=>{event.preventDefault();try{
      const key=String(node.attrs.mailImageId)
      if(!objectUrls.has(key)){const blob=await getMailInlineImageContent(key);if(disposed)return;objectUrls.set(key,URL.createObjectURL(blob))}
      const link=document.createElement('a');link.href=objectUrls.get(key);link.download=node.attrs.filename;link.click()
    }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'附件下载失败'))}}
    return {dom,stopEvent:()=>true}
  }},
})

const textToHtml = (value) => (value || '').split('\n')
  .map(line => `<p>${escapeHtml(line) || '<br>'}</p>`).join('') || '<p><br></p>'
const escapeHtml = (value) => String(value)
  .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')

const editor = useEditor({
  content: props.htmlValue || (props.imageOnly ? '<p><br></p>' : textToHtml(props.modelValue)),
  editable: !props.readonly,
  extensions: [StarterKit.configure({ heading: false, link: false }), MailImage, MailFile],
  editorProps: {
    attributes: { class: 'mail-body-editor__prose' },
    handleTextInput: () => props.imageOnly,
    handleKeyDown: (_view, event) => {
      if (!props.imageOnly) return false
      return !['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Backspace', 'Delete'].includes(event.key)
    }
  },
  onUpdate: ({ editor: current }) => {
    if (syncing.value) return
    emit('update:htmlValue', current.getHTML())
    if (!props.imageOnly) emit('update:modelValue', current.getText({ blockSeparator: '\n' }).trim())
    const usedIds = new Set(extractImageIds(current.getJSON()))
    const remaining = props.images.filter(item => usedIds.has(String(item.id)))
    if (remaining.length !== props.images.length) {
      const removed = props.images.filter(item => !usedIds.has(String(item.id)))
      emit('update:images', remaining)
      removed.forEach(item => removeDraftOnServer(item.id))
    }
  }
})

const totalSize = computed(() => props.images.reduce((sum, item) => sum + Number(item.file_size || 0), 0))
const formattedTotalSize = computed(() => `${(totalSize.value / 1024 / 1024).toFixed(2)}MB`)

function extractImageIds(node) {
  if (!node) return []
  const own = ['image','mailFile'].includes(node.type) && node.attrs?.mailImageId ? [String(node.attrs.mailImageId)] : []
  return [...own, ...(node.content || []).flatMap(extractImageIds)]
}

function setBusy(value) {
  uploading.value = value
  emit('uploading-change', value)
}

async function compressImage(file) {
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    throw new Error('仅支持 JPEG、PNG、WebP 图片')
  }
  if (file.size > 12 * 1024 * 1024) throw new Error('原始图片不能超过 12MB')
  const bitmap = await createImageBitmap(file)
  const scale = Math.min(1, MAX_EDGE / Math.max(bitmap.width, bitmap.height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(bitmap.width * scale))
  canvas.height = Math.max(1, Math.round(bitmap.height * scale))
  const context = canvas.getContext('2d')
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
  bitmap.close?.()
  const preferredType = file.type === 'image/png' ? 'image/png' : 'image/jpeg'
  let blob = await canvasBlob(canvas, preferredType, 0.85)
  for (const quality of [0.78, 0.7, 0.62]) {
    if (blob.size <= MAX_IMAGE_BYTES) break
    blob = await canvasBlob(canvas, 'image/jpeg', quality)
  }
  if (blob.size > MAX_IMAGE_BYTES) throw new Error('图片压缩后仍超过 2MB，请降低分辨率后重试')
  const extension = blob.type === 'image/png' ? '.png' : '.jpg'
  const baseName = (file.name || '正文图片').replace(/\.[^.]+$/, '')
  return new File([blob], `${baseName}${extension}`, { type: blob.type })
}

function canvasBlob(canvas, type, quality) {
  return new Promise((resolve, reject) => canvas.toBlob(
    blob => blob ? resolve(blob) : reject(new Error('图片压缩失败')),
    type,
    quality
  ))
}

async function addFile(file) {
  if (props.readonly) return
  fileQueue.push(file)
  if (uploading.value) return
  setBusy(true)
  try {
    while (fileQueue.length) {
      const nextFile = fileQueue.shift()
      try {
        if(isEditorAttachment(nextFile)){
          checkEditorAttachment(nextFile)
          if(totalSize.value+nextFile.size>40*1024*1024)throw new Error('邮件图片及附件合计不能超过40MB')
          const data=new FormData();data.append('file',nextFile)
          const saved=await api.post('/mail-inline-images/file',data,{headers:{'Content-Type':'multipart/form-data'},timeout:60000})
          if(disposed)return
          draftImageIds.add(String(saved.id))
          emit('update:images',[...props.images,saved])
          editor.value?.chain().focus().insertContent({type:'mailFile',attrs:{mailImageId:String(saved.id),filename:saved.original_name}}).run()
          await nextTick()
          continue
        }
        const compressed = await compressImage(nextFile)
        if (props.images.filter(item=>item.content_type?.startsWith('image/')).reduce((sum,item)=>sum+item.file_size,0) + compressed.size > MAX_TOTAL_BYTES) throw new Error('正文图片合计不能超过 8MB')
        if(totalSize.value+compressed.size>40*1024*1024)throw new Error('邮件图片及附件合计不能超过40MB')
        const saved = await uploadMailInlineImage(compressed)
        const previewUrl = URL.createObjectURL(compressed)
        objectUrls.set(String(saved.id), previewUrl)
        draftImageIds.add(String(saved.id))
        emit('update:images', [...props.images, saved])
        editor.value?.chain().focus().setImage({
          src: previewUrl,
          alt: saved.original_name,
          mailImageId: String(saved.id)
        }).run()
        await nextTick()
      } catch (error) {
        ElMessage.error(getLocalizedErrorMessage(error, '图片上传失败'))
      }
    }
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '图片上传失败'))
  } finally {
    setBusy(false)
  }
}

function handlePaste(event) {
  if (props.readonly) return
  const files = [...(event.clipboardData?.items || [])]
    .filter(item => item.kind === 'file')
    .map(item => item.getAsFile()).filter(Boolean)
  if (!files.length) return
  event.preventDefault()
  files.forEach(addFile)
}

function handleDrop(event) {
  dragging.value = false
  if (props.readonly) return
  const files = [...(event.dataTransfer?.files || [])]
  files.forEach(addFile)
}

async function removeDraftOnServer(id) {
  const key = String(id)
  if (!draftImageIds.has(key)) return
  draftImageIds.delete(key)
  try { await deleteMailInlineImage(id) } catch { /* 服务端兜底清理孤儿草稿 */ }
  const url = objectUrls.get(key)
  if (url) URL.revokeObjectURL(url)
  objectUrls.delete(key)
}

async function hydrateImages() {
  if (!editor.value) return
  const requestId = ++hydrationId
  const missing = new Set()
  for (const image of [...props.images]) {
    const key = String(image.id)
    if (props.retainDraftImages) draftImageIds.add(key)
    if (objectUrls.has(key)) continue
    try {
      const blob = await getMailInlineImageContent(image.id)
      if (disposed || requestId !== hydrationId) return
      objectUrls.set(key, URL.createObjectURL(blob))
    } catch (error) {
      if (disposed || requestId !== hydrationId) return
      if ([404, 410].includes(error.response?.status || error.status)) missing.add(key)
      // 网络暂时失败不代表图片失效，保留内容供重试。
    }
  }
  if (disposed || requestId !== hydrationId || !editor.value) return
  // ProseMirror 的 JSON 属性可能引用当前节点，须克隆后修改，避免事务无法检测图片变化。
  const json = JSON.parse(JSON.stringify(editor.value.getJSON()))
  const replaceSources = node => {
    if (node.content) node.content = node.content.filter(child =>
      child.type !== 'image' || !missing.has(String(child.attrs?.mailImageId)))
    if (node.type === 'image' && node.attrs?.mailImageId) {
      node.attrs.src = objectUrls.get(String(node.attrs.mailImageId)) || node.attrs.src || ''
    }
    ;(node.content || []).forEach(replaceSources)
  }
  replaceSources(json)
  syncing.value = true
  editor.value.commands.setContent(json, { emitUpdate: false })
  syncing.value = false
  if (missing.size) {
    missing.forEach(id => draftImageIds.delete(id))
    emit('update:images', props.images.filter(image => !missing.has(String(image.id))))
    emit('update:htmlValue', editor.value.getHTML())
    ElMessage.warning('部分草稿图片已失效，请重新插入')
  }
}

watch(() => props.readonly, value => editor.value?.setEditable(!value))
watch(() => props.images, hydrateImages, { deep: true, immediate: true })
watch(editor, value => { if (value) hydrateImages() })
watch(() => [props.htmlValue, props.modelValue], ([htmlValue, modelValue]) => {
  if (!editor.value || syncing.value) return
  const incoming = htmlValue || (props.imageOnly ? '<p><br></p>' : textToHtml(modelValue))
  const currentIds = extractImageIds(editor.value.getJSON()).join(',')
  const incomingIds = [...incoming.matchAll(/data-mail-image-id=["']([^"']+)["']/g)].map(item => item[1]).join(',')
  if (incomingIds !== currentIds || incoming !== editor.value.getHTML()) {
    syncing.value = true
    editor.value.commands.setContent(incoming, { emitUpdate: false })
    syncing.value = false
    hydrateImages()
  }
})

async function cleanupDraftImages() {
  if (props.retainDraftImages) return
  await Promise.all([...draftImageIds].map(removeDraftOnServer))
}

function markImagesSaved() {
  draftImageIds.clear()
}

defineExpose({ cleanupDraftImages, markImagesSaved })

onBeforeUnmount(() => {
  disposed = true
  hydrationId += 1
  cleanupDraftImages()
  objectUrls.forEach(url => URL.revokeObjectURL(url))
  objectUrls.clear()
})
</script>

<style scoped>
.mail-body-editor{position:relative;border:1px solid var(--el-border-color);border-radius:6px;background:#fff;overflow:hidden}.mail-body-editor.is-dragging{border-color:var(--el-color-primary)}.mail-body-editor__toolbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:8px;border-bottom:1px solid var(--el-border-color-lighter);background:var(--el-fill-color-light);font-size:12px;color:var(--el-text-color-secondary)}.mail-body-editor__toolbar strong{margin-left:auto;color:var(--el-text-color-regular)}.mail-body-editor__content{overflow-y:auto}.mail-body-editor__drop-mask{position:absolute;inset:0;z-index:3;display:flex;align-items:center;justify-content:center;background:rgba(64,158,255,.12);color:var(--el-color-primary);font-weight:600;pointer-events:none}:deep(.mail-body-editor__prose){min-height:inherit;padding:12px;outline:none;line-height:1.65;white-space:pre-wrap;word-break:break-word}:deep(.mail-body-editor__prose p){margin:0 0 6px}:deep(.mail-body-editor__prose img){display:block;max-width:100%;max-height:420px;margin:10px 0;border-radius:4px;object-fit:contain}:deep(.ProseMirror-selectednode){outline:2px solid var(--el-color-primary)}.is-readonly{background:#f1f5f9}
</style>
