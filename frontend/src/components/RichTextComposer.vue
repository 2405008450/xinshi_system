<template>
  <div ref="root" class="rich-editor">
    <fieldset v-if="editor" class="rich-editor__toolbar" :disabled="imageUploading || disabled">
      <el-button-group>
        <el-button size="small" :type="editor.isActive('bold') ? 'primary' : ''" @click="editor.chain().focus().toggleBold().run()">加粗</el-button>
        <el-button size="small" :type="editor.isActive('italic') ? 'primary' : ''" @click="editor.chain().focus().toggleItalic().run()">斜体</el-button>
        <el-button size="small" :type="editor.isActive('strike') ? 'primary' : ''" @click="editor.chain().focus().toggleStrike().run()">删除线</el-button>
      </el-button-group>
      <el-button-group>
        <el-button size="small" :type="editor.isActive('heading', { level: 2 }) ? 'primary' : ''" @click="editor.chain().focus().toggleHeading({ level: 2 }).run()">标题</el-button>
        <el-button size="small" :type="editor.isActive('bulletList') ? 'primary' : ''" @click="editor.chain().focus().toggleBulletList().run()">项目符号</el-button>
        <el-button size="small" :type="editor.isActive('orderedList') ? 'primary' : ''" @click="editor.chain().focus().toggleOrderedList().run()">编号</el-button>
        <el-button size="small" :type="editor.isActive('blockquote') ? 'primary' : ''" @click="editor.chain().focus().toggleBlockquote().run()">引用</el-button>
      </el-button-group>
      <template v-if="formatColors">
        <el-button size="small" @click="editor.chain().focus().setMark('textColor',{color:'#dc2626'}).run()">红字</el-button>
        <el-button size="small" @click="editor.chain().focus().setMark('textColor',{color:'#2563eb'}).run()">蓝字</el-button>
        <el-button size="small" @click="editor.chain().focus().toggleMark('highlight',{color:'#dbeafe'}).run()">浅蓝高亮</el-button>
        <el-button v-for="line in [{label:'黑色下划线',color:'#111827'},{label:'红色下划线',color:'#dc2626'},{label:'蓝色下划线',color:'#2563eb'}]" :key="line.color" size="small" @click="editor.chain().focus().toggleMark('underline',{color:line.color}).run()">{{line.label}}</el-button>
        <span class="rich-editor__color-label">字体颜色</span>
        <el-color-picker
          v-model="selectedColor"
          color-format="hex"
          size="small"
          :predefine="predefinedColors"
          @change="applyTextColor"
        />
        <el-button
          size="small"
          :type="editor.isActive('highlight') ? 'warning' : ''"
          @click="editor.chain().focus().toggleMark('highlight', { color: '#fff59d' }).run()"
        >黄色高亮</el-button>
        <el-tooltip content="字体颜色或高亮异常时，请全选内容并清除格式后重新设置" placement="top">
          <el-button size="small" @click="clearFormatting">清除格式</el-button>
        </el-tooltip>
      </template>
      <el-button size="small" @click="editor.chain().focus().undo().run()">撤销</el-button>
      <el-button size="small" @click="editor.chain().focus().redo().run()">重做</el-button>
      <label v-if="imageApi" class="rich-editor__upload">插入截图<input type="file" accept="image/png,image/jpeg,image/webp" multiple :disabled="imageUploading||disabled" @change="chooseImages" /></label>
      <label v-if="imageApi" class="rich-editor__upload" :title="chatScreenshots ? '单个文件最多20MB，禁止程序、脚本等高风险附件' : editorAttachmentHint">上传附件<input type="file" :accept="chatScreenshots ? undefined : editorAttachmentAccept" multiple :disabled="imageUploading||disabled" aria-label="上传附件" @change="chooseDesignFiles" /></label>
      <span v-if="imageApi" class="rich-editor__color-label" role="status">{{ imageUploading ? '附件上传中，请稍候…' : chatScreenshots ? '聊天截图保留90天；文件附件最多20MB' : '支持粘贴截图、上传附件；文件最多20MB' }}</span>
    </fieldset>
    <EditorContent :editor="editor" class="rich-editor__content" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { EditorContent, useEditor } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import { TextColor, YellowHighlight, ColoredUnderline } from '@/utils/richTextMarks'
import { pasteWithoutFormatting } from '@/utils/plainTextPaste'
import { handleWebLinkClick, linkifyDocument, noticeLinkOptions } from '@/utils/richTextLinks'
import { clipboardImageTokens, createAuthenticatedImage, imageFileKey, imagePasteSlice, pasteImageFile } from '@/utils/richTextImages'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import '@/styles/rich-text-images.css'
import { chatScreenshotImageApi, screenshotImageApi } from '@/utils/screenshotImageApi'
import { registerScreenshotUpload } from '@/utils/screenshotUploads'
import {isEditorAttachment,checkEditorAttachment,editorAttachmentAccept,editorAttachmentHint} from '@/utils/editorAttachmentFiles'
import {chatClipboardFiles} from '@/utils/chatFileTypes'
import { richMentionTrigger } from '@/utils/chatMentionInput'
import { createEmojiNode, fromEmojiNodes, toEmojiNodes } from '@/utils/chatRichEmoji'
import ChatCustomEmojiImage from './chat/ChatCustomEmojiImage.vue'

const props = defineProps({
  modelValue: { type: Object, default: null },
  placeholder: { type: String, default: '请输入留言内容…' },
  formatColors: Boolean,
  plainTextPaste: Boolean,
  enableLinks: Boolean,
  imageApi: { type: Object, default: null },
  externalImages: Boolean,
  chatScreenshots: Boolean,
  imageSectionId: { type: String, default: '' },
  disabled: Boolean,
  minHeight: { type: String, default: '132px' }
})

const emit = defineEmits(['update:modelValue', 'update:plainText', 'uploading-change', 'mention-trigger'])

const emptyDocument = () => ({ type: 'doc', content: [{ type: 'paragraph' }] })
const minHeight = computed(() => props.minHeight)
const selectedColor = ref('#1f2937')
const predefinedColors = ['#1f2937', '#475569', '#2563eb', '#0f766e', '#b45309', '#b91c1c', '#7e22ce']
const imageUploading = ref(false)
const root=ref(),imageApi=computed(()=>props.externalImages?null:props.imageApi||(props.chatScreenshots ? chatScreenshotImageApi : screenshotImageApi))
let finishUpload
const uploadedImages = new Map()
let pasteController
let disposed = false
let pasteSequence = 0

function setUploading(value) {
  imageUploading.value = value
  if(value)registerScreenshotUpload(root.value,new Promise(resolve=>{finishUpload=resolve}))
  else finishUpload?.(true)
  editor.value?.setEditable(!value && !props.disabled)
  emit('uploading-change', value)
}

async function removeDraft(id) {
  const entry = uploadedImages.get(id)
  if (!entry) return
  uploadedImages.delete(id)
  try { await imageApi.value.removeDraft(entry.sectionId, id) } catch { /* 中断或失联的草稿由服务端24小时清理兜底。 */ }
}

function cleanupDraftImages() {
  pasteSequence++
  pasteController?.abort()
  return Promise.all([...uploadedImages.keys()].map(removeDraft))
}

function markImagesSaved(document) {
  const usedSources = new Set()
  const visit = node => {
    if (node?.type === 'image') usedSources.add(node.attrs?.src)
    ;(node?.content || []).forEach(visit)
  }
  visit(document)
  for (const [id, entry] of uploadedImages) {
    if (usedSources.has(entry.src)) uploadedImages.delete(id)
  }
  return cleanupDraftImages()
}

function handleImagePaste(view, event) {
  if (!imageApi.value) return false
  if (imageUploading.value || props.disabled) { event.preventDefault(); return true }
    const designFiles=chatClipboardFiles(event.clipboardData)
    if(designFiles.some(isEditorAttachment)){event.preventDefault();void addDesignFiles(designFiles);return true}
  const tokens = clipboardImageTokens(event.clipboardData)
  if (!tokens) return false
  event.preventDefault()
  const selection = view.state.selection
  const sectionId = props.imageSectionId
  const current = ++pasteSequence
  pasteController = new AbortController()
  const controller = pasteController
  setUploading(true)
  ;(async () => {
    const savedByHash = new Map()
    try {
      for (const token of tokens) {
        if (!token.image) continue
        if (disposed || current !== pasteSequence) return
        let timer
        try {
          timer = setTimeout(() => controller.abort(), 120000)
          const file = await pasteImageFile(token.image, controller.signal, imageApi.value.read)
          const hash = await imageFileKey(file)
          if (disposed || current !== pasteSequence) return
          let saved = savedByHash.get(hash)
          if (saved && token.image.supplemental) continue
          if (!saved) {
            saved = await imageApi.value.upload(sectionId, file, controller.signal)
            uploadedImages.set(saved.id, { sectionId, src: saved.src })
            if (disposed || current !== pasteSequence) { await removeDraft(saved.id); return }
            savedByHash.set(hash, saved)
          }
          token.saved = saved
        } catch (error) {
          if (disposed || current !== pasteSequence) return
          if (controller.signal.aborted) { ElMessage.error('图片上传超时，请重新粘贴'); break }
          ElMessage.error(getLocalizedErrorMessage(error, '无法读取或上传图片，请重新截图粘贴'))
        } finally { clearTimeout(timer) }
      }
      if (disposed || current !== pasteSequence) return
      const slice = imagePasteSlice(view.state.schema, tokens)
      if (slice.content.size) view.dispatch(view.state.tr.setSelection(selection).replaceSelection(slice).scrollIntoView())
    } catch (error) {
      if (!disposed && current === pasteSequence) ElMessage.error(getLocalizedErrorMessage(error, '图文粘贴失败，请重新粘贴'))
    } finally {
      if (!disposed && current === pasteSequence) { setUploading(false); view.focus() }
    }
  })()
  return true
}
function addScreenshots(files) {
  if (files.length && editor.value) handleImagePaste(editor.value.view, { clipboardData: { files, getData: () => '' }, preventDefault() {} })
}
function chooseImages(event){const files=Array.from(event.target.files||[]);event.target.value='';addScreenshots(files)}
async function addDesignFiles(files){
  if(imageUploading.value||props.disabled||!imageApi.value||!editor.value)return
  setUploading(true)
  try{for(const file of files){
    if(isEditorAttachment(file))checkEditorAttachment(file, props.chatScreenshots)
    const saved=await imageApi.value.upload(props.imageSectionId,file)
    if(disposed)return
    uploadedImages.set(saved.id,{sectionId:props.imageSectionId,src:saved.src})
    editor.value.chain().focus().setImage({src:saved.src,alt:file.name.slice(0,255),title:file.name.slice(0,255)}).run()
  }}catch(e){ElMessage.error(getLocalizedErrorMessage(e,'附件上传失败'))}finally{if(!disposed)setUploading(false)}
}
function chooseDesignFiles(event){const files=Array.from(event.target.files||[]);event.target.value='';void addDesignFiles(files)}

// 仅在聊天输入时触发。粘贴、草稿恢复、格式变化不会意外打开人员选择。
function handleChatMention(view, event) {
  if (!props.chatScreenshots || props.disabled || event.isComposing || !/^[@＠]$/.test(event.data)) return false
  queueMicrotask(() => {
    if (view.isDestroyed || !view.hasFocus()) return
    const trigger = richMentionTrigger(view.state.selection)
    if (trigger >= 0) emit('mention-trigger', trigger)
  })
  return false
}

function removeMentionTrigger(position) {
  const current = editor.value
  if (!current?.isEditable || position < 0 || richMentionTrigger(current.state.selection) !== position) return
  current.commands.deleteRange({ from: position, to: position + 1 })
}

function editableDocument(value) {
  const doc = (props.enableLinks ? linkifyDocument(value) : value) || emptyDocument()
  return props.chatScreenshots ? toEmojiNodes(doc) : doc
}
const savedDocument = current => props.chatScreenshots ? fromEmojiNodes(current.getJSON()) : current.getJSON()
const editor = useEditor({
  content: editableDocument(props.modelValue),
  extensions: [
    ...(props.chatScreenshots ? [createEmojiNode(ChatCustomEmojiImage)] : []),
    StarterKit.configure({ underline:false,
      heading: { levels: [1, 2, 3] },
      link: props.enableLinks ? noticeLinkOptions : false
    }),
    TextColor,
    YellowHighlight,
    ColoredUnderline,
    ...(imageApi.value ? [createAuthenticatedImage((src,...args)=>src.startsWith('screenshot://')?screenshotImageApi.read(src,...args):imageApi.value.read(src,...args))] : [])
  ],
  editorProps: {
    handleDOMEvents: { paste: handleImagePaste, input: handleChatMention, compositionend: handleChatMention },
    handleDrop: (view,event) => {const files=Array.from(event.dataTransfer?.files||[]);if(files.some(isEditorAttachment)&&imageApi.value){event.preventDefault();void addDesignFiles(files);return true}return files.length&&imageApi.value?handleImagePaste(view,{clipboardData:{files,getData:()=>''},preventDefault:()=>event.preventDefault()}):false},
    handleClick: (view, pos, event) => props.enableLinks ? handleWebLinkClick(view, pos, event) : false,
    handlePaste: (view, event, slice) => props.plainTextPaste
      ? pasteWithoutFormatting(view, event, slice)
      : false,
    attributes: {
      class: 'rich-editor__prose',
      'data-placeholder': props.placeholder
    }
  },
  onUpdate: ({ editor: currentEditor }) => {
    emit('update:modelValue', savedDocument(currentEditor))
    emit('update:plainText', currentEditor.getText({
      blockSeparator: '\n',
      ...(props.chatScreenshots ? { textSerializers: { image: ({ node }) => `![截图](${node.attrs.src})` } } : {}),
    }).trim())
  },
  onSelectionUpdate: ({ editor: currentEditor }) => {
    selectedColor.value = currentEditor.getAttributes('textColor').color || '#1f2937'
  }
})

const applyTextColor = (color) => {
  if (imageUploading.value || props.disabled) return
  if (color) editor.value?.chain().focus().setMark('textColor', { color }).run()
}

const clearFormatting = () => {
  editor.value?.chain().focus().unsetAllMarks().run()
  selectedColor.value = '#1f2937'
}

watch(
  () => props.modelValue,
  (value) => {
    if (!editor.value || !value) return
    if (JSON.stringify(savedDocument(editor.value)) !== JSON.stringify(value)) {
      editor.value.commands.setContent(editableDocument(value), { emitUpdate: false })
    }
  }
)

function insertText(text) {
  const current = editor.value
  if (!current || current.isDestroyed || !current.isEditable || props.disabled || imageUploading.value || !text) return false
  const node = { type: 'text', text }
  return current.chain().focus().insertContent(props.chatScreenshots ? toEmojiNodes(node) : node).run()
}

defineExpose({
  insertText,
  removeMentionTrigger,
  addScreenshots,
  cleanupDraftImages,
  markImagesSaved,
  clear: () => editor.value?.commands.setContent(emptyDocument(), false),
  focus: () => editor.value?.commands.focus()
})

watch(() => props.disabled, value => editor.value?.setEditable(!value && !imageUploading.value))
onBeforeUnmount(() => { disposed = true; cleanupDraftImages() })
</script>

<style scoped>
.rich-editor {
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
  background: var(--el-bg-color);
  overflow: hidden;
}

.rich-editor__toolbar {
  margin: 0;
  min-width: 0;
  border: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 8px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-light);
}

.rich-editor__content {
  min-height: v-bind(minHeight);
}

:deep(.rich-editor__prose) {
  min-height: calc(v-bind(minHeight) - 24px);
  padding: 12px;
  outline: none;
  line-height: 1.7;
  color: var(--el-text-color-primary);
}

.rich-editor__color-label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

:deep(.rich-editor__prose p:first-child:last-child:empty::before) {
  content: attr(data-placeholder);
  color: var(--el-text-color-placeholder);
  pointer-events: none;
}

:deep(.rich-editor__prose p) {
  margin: 0 0 8px;
}

:deep(.rich-editor__prose a) {
  color: var(--el-color-primary);
  text-decoration: underline;
  cursor: pointer;
}

:deep(.rich-editor__prose ul),
:deep(.rich-editor__prose ol) {
  margin: 0 0 8px;
  padding-left: 28px;
}

:deep(.rich-editor__prose li > p) {
  margin-bottom: 0;
}

:deep(.rich-editor__prose h1),
:deep(.rich-editor__prose h2),
:deep(.rich-editor__prose h3) {
  margin: 4px 0 10px;
}
</style>

<style scoped>.rich-editor__upload{font-size:12px;color:var(--el-color-primary);cursor:pointer}.rich-editor__upload input{display:none}</style>
