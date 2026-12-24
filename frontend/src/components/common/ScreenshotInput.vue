<template>
  <div v-if="(type==='textarea' || allowScreenshots) && !ownEditor" ref="root" class="app-screenshot-input" :data-screenshot-uploading="uploading" @beforeinput.capture="rememberSelection" @paste.capture="paste" @drop.capture="drop" @dragover.prevent>
    <component :is="autocomplete ? ElAutocomplete : BaseInput" ref="control" v-bind="$attrs" :type="type" :readonly="readonly || uploading || uploadOnly" :maxlength="effectiveMax" :model-value="enabled?editorText:modelValue" @update:model-value="update" @input="inputChanged" @change="value=>$emit('change',outputValue(value))"><template v-for="(_,name) in $slots" #[name]="data"><slot :name="name" v-bind="data" /></template></component>
    <div v-if="enabled && !readonly && showScreenshotTools && !hideScreenshotTools" class="app-screenshot-tools">
      <span v-if="screenshotToolsPrefix">{{screenshotToolsPrefix}}</span>
      <label>
        <span>{{ uploading ? '正在上传…' : allowInvoiceFiles ? '上传截图或发票文件' : '导入截图文件' }}</span>
        <input type="file" :accept="allowInvoiceFiles ? 'image/*,.pdf,application/pdf,.ofd,application/ofd' : 'image/*'" :multiple="!singleUpload" :disabled="uploading" @change="choose" />
      </label>
      <label v-if="!imagesOnly" :title="chatAttachments ? '单个文件最多20MB，禁止程序、脚本等高风险附件' : editorAttachmentHint"><span>上传附件</span><input type="file" :accept="chatAttachments ? undefined : editorAttachmentAccept" multiple :disabled="uploading" aria-label="上传附件" @change="choose" /></label>
      <component :is="collapseScreenshotHint ? CollapsibleHint : 'div'" :style="collapseScreenshotHint ? undefined : {display:'contents'}" title="截图／附件提示">
      <small>{{ allowInvoiceFiles ? '支持拖入截图、PDF 或 OFD，发票文件最大 10 MB' : chat ? '在输入框按 Ctrl+V 粘贴截图；聊天截图保留90天' : '在输入框按 Ctrl+V 粘贴截图，长期保存' }}</small>
      <small v-if="uploadHelp" class="app-screenshot-upload-help">{{ uploadHelp }}</small>
      </component>
    </div>
    <small v-if="enabled && ids.length && !allowInvoiceFiles" class="app-screenshot-position">▧ 截图／附件占位</small>
    <ScreenshotText v-if="enabled && ids.length" :text="String(modelValue||'')" :show-text="!allowInvoiceFiles" :removable="!readonly&&!uploading&&!uploadOnly"
      :invoice-drag="allowInvoiceFiles" :invoice-order-no="invoiceOrderNo" @remove="remove" />
    <small v-if="allowInvoiceFiles && ids.length" class="invoice-drag-help">拖动附件到其他订单的发票上传区。{{desktopInvoiceDrag?'点击「准备拖出」后，可拖到桌面、微信或企微。':'可下载附件，再从下载文件夹拖到桌面、微信或企微。'}}</small>
    <span v-if="error" role="alert" class="app-screenshot-error">{{ error }}<button type="button" @click="error=''">×</button></span>
  </div>
  <component :is="autocomplete ? ElAutocomplete : BaseInput" v-else ref="control" v-bind="$attrs" :type="type" :model-value="modelValue" @update:model-value="value=>$emit('update:modelValue',value)" @input="value=>$emit('input',value)" @change="value=>$emit('change',value)"><template v-for="(_,name) in $slots" #[name]="data"><slot :name="name" v-bind="data" /></template></component>
</template>
<script setup>
import CollapsibleHint from './CollapsibleHint.vue'
import { computed,defineAsyncComponent,inject,nextTick,onBeforeUnmount,onMounted,ref,useAttrs } from 'vue'
import { ElAutocomplete, ElInput as BaseInput,formContextKey } from 'element-plus'
import 'element-plus/es/components/autocomplete/style/css'
import 'element-plus/es/components/input/style/css'
import { insertScreenshot, invoiceDragType, screenshotEditorText, screenshotIds, editorSelection, screenshotParts, updateScreenshotText } from '@/utils/screenshotReferences'
import { registerScreenshotUpload } from '@/utils/screenshotUploads'
import { clipboardScreenshotFiles } from '@/utils/screenshotFiles'
import {isEditorAttachment,editorAttachmentAccept,editorAttachmentHint} from '@/utils/editorAttachmentFiles'
defineOptions({inheritAttrs:false})
const ScreenshotText=defineAsyncComponent(()=>import('./ScreenshotText.vue'))
const props=defineProps({chatEmojis:Boolean,screenshotToolsPrefix:{type:String,default:''},modelValue:[String,Number],type:{type:String,default:'text'},showScreenshotTools:{type:Boolean,default:true},autocomplete:Boolean,allowScreenshots:Boolean,imagesOnly:Boolean,singleUpload:Boolean,queueUploads:Boolean,uploadOnly:Boolean,hideScreenshotTools:Boolean,collapseScreenshotHint:Boolean,allowInvoiceFiles:Boolean,invoiceRequestId:String,invoiceOrderNo:String,uploadHelp:String,screenshotLimit:{type:Number,default:9}})
const desktopInvoiceDrag=Boolean(window.xinshiDesktop?.prepareInvoiceFile && window.xinshiDesktop?.dragStatementFile)
const emit=defineEmits(['update:modelValue','input','change','uploading-change','attachment-added','queue-files'])
const attrs=useAttrs(),control=ref(),root=ref(),enabled=ref(true),chat=ref(false),uploading=ref(false),error=ref('')
const ownEditor=computed(()=>attrs['data-screenshot-editor']==='own' && !props.allowScreenshots)
const parentForm=inject(formContextKey,undefined)
const chatAttachments = computed(() => chat.value || props.chatEmojis)
const ids=computed(()=>screenshotIds(props.modelValue)),editorText=computed(()=>screenshotEditorText(props.modelValue, props.chatEmojis)),readonly=computed(()=>parentForm?.disabled||attrs.disabled!==undefined&&attrs.disabled!==false||attrs.readonly!==undefined&&attrs.readonly!==false)
const effectiveMax=computed(()=>enabled.value&&(ids.value.length||props.chatEmojis)&&attrs.maxlength?Math.max(1,Number(attrs.maxlength)-(String(props.modelValue).length-editorText.value.length)):attrs.maxlength)
let disposed=false
let pendingFiles = []
let selection
onBeforeUnmount(()=>{disposed=true})
defineExpose(new Proxy({}, {get:(_,key)=>{if(key==='addScreenshots')return add;const value=control.value?.[key];return typeof value==='function'?value.bind(control.value):value},has:(_,key)=>key==='addScreenshots'||key in(control.value||{})}))
onMounted(()=>{if(root.value){enabled.value=props.allowScreenshots||!root.value.closest('[data-screenshot-editor="own"]');chat.value=!!root.value.closest('.group-composer,.discussion-chat__composer,.chat-composer,.project-chat-panel')}})
function rememberSelection(event) {
  const captured = selection = editorSelection(event)
  // 浏览器可能在 beforeinput 和 input 之间执行微任务，保留选区到本轮输入完成。
  setTimeout(() => { if (selection === captured) selection = undefined }, 0)
}
function outputValue(value){return enabled.value ? updateScreenshotText(props.modelValue, value, selection, props.chatEmojis) : value}
function update(value){emit('update:modelValue',outputValue(value))}
function inputChanged(value){emit('input',outputValue(value))}
function remove(id){
  const value = screenshotParts(props.modelValue).filter(part => part.id !== id).map(part => part.token || part.text).join('')
  emit('update:modelValue',value);emit('input',value);emit('change',value)
}
function invoiceFileExtension(file) {
  if (!props.allowInvoiceFiles) return null
  return file.name.match(/\.(pdf|ofd)$/i)?.[1].toLowerCase()
    || ({'application/pdf':'pdf', 'application/ofd':'ofd'})[file.type]
}
const reservedReference = 'screenshot://00000000-0000-0000-0000-000000000000#' + '0'.repeat(64)
async function add(files) {
  if (!files.length || !enabled.value || readonly.value) return
  if (props.queueUploads) {
    emit('queue-files', files)
    return
  }
  if (props.imagesOnly && files.some(file=>isEditorAttachment(file) || !file.type.startsWith('image/'))) { error.value='请导入截图图片'; return }
  if (props.singleUpload && (files.length !== 1 || uploading.value)) {
    error.value = uploading.value ? '请等待当前截图上传完成' : '每次只能上传一张截图，请分次上传'
    return
  }
  pendingFiles.push(...files)
  if (uploading.value) return
  error.value = ''
  uploading.value = true
  const field = root.value?.querySelector('textarea, input:not([type=file])')
  let start = field?.selectionStart ?? editorText.value.length
  let end = field?.selectionEnd ?? start
  emit('uploading-change', true)
  let complete, savedValue
  registerScreenshotUpload(root.value, new Promise(resolve => { complete = resolve }))
  const limitMessage = '每个编辑框最多9个截图或附件'
  try {
    const {uploadEditorScreenshot, uploadInvoiceFile, uploadEditorFile} = await import('@/utils/uploadEditorScreenshot')
    for (const file of pendingFiles) {
      if (disposed) return
      if (ids.value.length >= props.screenshotLimit) throw new Error(limitMessage)
      if (attrs.maxlength && insertScreenshot(props.modelValue, reservedReference, start, end, props.chatEmojis).length > Number(attrs.maxlength)) {
        throw new Error('当前字段剩余空间不足，请减少文字或附件')
      }
      const extension = invoiceFileExtension(file)
      const currentValue = props.modelValue
      const attachment = extension ? await uploadInvoiceFile(file, extension, props.invoiceRequestId)
        : isEditorAttachment(file) ? await uploadEditorFile(file,chat.value?'chat':'business',{chatAttachment:chatAttachments.value})
        : await uploadEditorScreenshot(file, chat.value ? 'chat' : 'business')
      if (disposed || props.modelValue !== currentValue) return
      if (ids.value.length >= props.screenshotLimit) throw new Error(limitMessage)
      savedValue = insertScreenshot(props.modelValue, attachment.reference, start, end, props.chatEmojis)
      start++
      end = start
      emit('update:modelValue', savedValue)
      emit('attachment-added', attachment.reference)
      await nextTick()
    }
  } catch (e) {
    error.value = e.detail || e.message || '附件上传失败'
  } finally {
    pendingFiles = []
    if (savedValue && !disposed) {
      emit('input', savedValue)
      emit('change', savedValue)
    }
    uploading.value = false
    if (savedValue && !disposed) nextTick(() => { field?.focus(); field?.setSelectionRange(start, start) })
    emit('uploading-change', false)
    complete(!error.value)
  }
}
function paste(event){if(!enabled.value||readonly.value)return;const files=clipboardScreenshotFiles(event.clipboardData);files.push(...Array.from(event.clipboardData?.files||[]).filter(isEditorAttachment));if(files.length){event.preventDefault();event.stopPropagation();void add([...new Set(files)])}}
async function drop(event) {
  if (!enabled.value) return
  const dropped = Array.from(event.dataTransfer?.files || [])
  const internalInvoice = event.dataTransfer?.getData(invoiceDragType)
  if (!dropped.length && !internalInvoice) return
  const files = dropped
  if (!files.length && !props.allowInvoiceFiles) return
  event.preventDefault()
  event.stopPropagation()
  if (readonly.value || uploading.value) return
  if (files.length) void add(files)
  else if (internalInvoice) {
    try {
      const {url,name} = JSON.parse(internalInvoice)
      const source = new URL(url)
      if (source.protocol !== 'blob:' || source.origin !== window.location.origin) throw new Error()
      const response = await fetch(source)
      if (!response.ok) throw new Error()
      const blob = await response.blob()
      const file = new File([blob], name, {type:blob.type})
      if (!file.type.startsWith('image/') && !invoiceFileExtension(file)) throw new Error()
      if (!disposed) await add([file])
    } catch {
      error.value = '无法读取拖出的发票，请下载附件后再拖入。'
    }
  }
  else error.value = '请拖入 PDF、OFD 或图片文件'
}
function choose(event){void add(Array.from(event.target.files||[]));event.target.value=''}
</script>
<style scoped>.app-screenshot-input{width:100%;min-width:0}.app-screenshot-tools{display:flex;align-items:center;flex-wrap:wrap;gap:2px 10px;font-size:11px;margin-top:4px;color:#94a3b8;line-height:1.5}.app-screenshot-tools small{font-size:inherit}.app-screenshot-upload-help{color:var(--el-text-color-secondary)}.app-screenshot-tools label{cursor:pointer;color:var(--el-color-primary)}.app-screenshot-tools input{display:none}.app-screenshot-error{display:block;color:#dc2626;font-size:12px}.app-screenshot-error button{border:0;background:none;cursor:pointer}</style>

<style scoped>.app-screenshot-input :deep(.screenshot-previews){max-height:160px;overflow-y:auto}.app-screenshot-input :deep(.screenshot-preview .el-image){height:90px;max-width:180px}</style>
<style scoped>.invoice-drag-help{display:block;margin-top:6px;color:var(--el-text-color-secondary);line-height:1.5}</style>
<style scoped>
.app-screenshot-position { display:block; color:var(--el-text-color-secondary); margin-top:6px }
.app-screenshot-input > :deep(.screenshot-text) { display:flex; align-items:flex-start; max-height:220px; overflow:auto; padding:6px; border:1px solid var(--el-border-color-lighter); border-radius:4px }
</style>
