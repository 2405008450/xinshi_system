<template>
  <el-dialog
    ref="dialogRef"
    v-bind="$attrs"
    :fullscreen="false"
    :append-to-body="$attrs.appendToBody ?? $attrs['append-to-body'] ?? true"
    :model-value="modelValue && !minimized && invoiceNoticeReady"
    :class="['draggable-form-dialog', { 'has-window-geometry': !!geometry.state.rect, 'is-draggable': draggable && !geometry.state.maximized, 'is-dragging': geometry.state.dragging, 'is-maximized': geometry.state.maximized }]"
    :draggable="false"
    :overflow="false"
    :show-close="false"
    :destroy-on-close="minimized ? false : ($attrs.destroyOnClose ?? $attrs['destroy-on-close'])"
    :style="geometryStyle"
    @update:model-value="handleModelValueUpdate"
    @open="handleOpen"
    @opened="handleOpened"
    @close="!minimized && emit('close')"
    @closed="handleClosed"
    @mousedown.capture="headerDrag"
    @focusout.capture="handleFocusOut"
    @keydown.capture="handleKeydown"
  >
    <template #header="slotProps">
      <div class="app-window-drag-strip" aria-label="拖动窗口" @mousedown="geometry.start($event)" />
      <div class="app-window-header-main draggable-form-dialog__heading-content"><slot name="header" v-bind="slotProps"><span :id="slotProps.titleId" class="el-dialog__title">{{ $attrs.title }}</span></slot></div>
      <div class="app-window-header-meta">
        <ModuleHelpEntry v-if="modelValue && resolvedHelpScope==='module'" compact :context-title="String($attrs.title||'当前窗口')" :context-root="contentElement" />
        <WindowUnsavedIndicator :root="contentElement" :active="modelValue && !minimized" />
        <span v-if="$slots['header-meta']" class="app-window-header-meta__actions" @mousedown.stop><slot name="header-meta" /></span>
      </div>
      <WindowControls :maximized="geometry.state.maximized" @minimize="minimize" @maximize="geometry.maximize" @restore="geometry.restore" @close="handleClose" />
    </template>
    <template v-for="slotName in Object.keys($slots).filter(name=>!['header','header-meta','default','usage'].includes(name))" #[slotName]="slotProps">
      <slot :name="slotName" v-bind="slotProps" />
    </template>
    <template #default>
      <DialogUsageInstructions v-if="resolvedHelpScope==='local'" :key="$attrs.title" :title="$attrs.title">
        <template v-if="$slots.usage" #default><slot name="usage" /></template>
      </DialogUsageInstructions>
      <InvoiceTaxGuidance v-if="showInvoiceGuidance && invoiceGuidancePlacement === 'body' && modelValue && invoiceNoticeReady" />
      <slot />
      <Teleport v-if="contentElement && !geometry.state.maximized" :to="contentElement"><i v-for="edge in ['n','s','w','e','nw','ne','sw','se']" :key="edge" class="app-window-resize" :class="`app-window-resize--${edge}`" :title="'拖动调整窗口大小'" @mousedown="geometry.start($event,edge)" /></Teleport>
    </template>
  </el-dialog>
  <WindowMinibar v-if="modelValue && minimized" :title="minibarTitle || minimizedTitle" @restore="restoreMinimized" @close="closeMinimized" />
</template>

<script setup>
const ModuleHelpEntry=defineAsyncComponent(()=>import('./ModuleHelpEntry.vue'))
const InvoiceTaxGuidance=defineAsyncComponent(()=>import('./InvoiceTaxGuidance.vue'))
import {ElMessage} from 'element-plus'
import {noticeDue, PRICE_NOTICE} from '@/utils/financeOpeningNotice'
import {INVOICE_PRIORITY_NOTICE,isInvoiceWindowTitle} from '@/utils/invoiceOpeningNotice'
import {resolveDialogHelpScope} from '@/utils/dialogUsageHelp'
import DialogUsageInstructions from './DialogUsageInstructions.vue'
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, provide, ref, useAttrs, watch } from 'vue'
import WindowControls from './WindowControls.vue'
import WindowMinibar from './WindowMinibar.vue'
import WindowUnsavedIndicator from './WindowUnsavedIndicator.vue'
import {resetUnmanagedWindow} from '@/utils/windowUnsavedState'
import { useWindowGeometry, windowGeometryStyle } from '@/composables/useWindowGeometry'
import { flushAutoDrafts } from '@/utils/autoDrafts'
import '@/styles/windowResponsive.css'

defineOptions({
  name: 'DraggableFormDialog',
  inheritAttrs: false,
})

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  minibarTitle: { type: String, default: '' },
  draggable: { type: Boolean, default: true },
  nonModal: { type: Boolean, default: false },
  resetOnOpen: { type: Boolean, default: true },
  maximizable: { type: Boolean, default: false },
  defaultMaximized: { type: Boolean, default: false },
  maximizeTarget: { type: String, default: '' },
  invoiceGuidance: { type: Boolean, default: false },
  priceOpeningNotice: { type: Boolean, default: false },
  invoiceOpeningNotice: { type: Boolean, default: false },
  invoiceGuidancePlacement: { type: String, default: 'body' },
  helpScope: {type:String,default:'auto',validator:value=>['auto','local','module','none'].includes(value)},
})

const emit = defineEmits(['update:modelValue', 'open','opened','close','closed'])
const dialogRef = ref(null)
provide(Symbol.for('xinshi-hint-dialog-visible'),computed(()=>props.modelValue))
const contentElement=ref(null)
const attrs=useAttrs(),minimized=ref(false),restoring=ref(false),minimizedTitle=ref('窗口')
const resolvedHelpScope=computed(()=>resolveDialogHelpScope({scope:props.helpScope,title:attrs.title,classes:attrs.class}))
const showInvoiceGuidance=computed(()=>props.invoiceGuidance||isInvoiceWindowTitle(attrs.title))
const invoiceNoticeReady=ref(false)
let openingTimer,openingNotice
watch(()=>props.modelValue,visible=>{
  clearTimeout(openingTimer);openingNotice?.close();openingNotice=null
  const showInvoice = visible && props.invoiceOpeningNotice && noticeDue('invoice')
  invoiceNoticeReady.value = !showInvoice
  if(showInvoice){
    openingNotice=ElMessage({message:INVOICE_PRIORITY_NOTICE,type:'info',duration:3000,showClose:false})
    openingTimer=setTimeout(()=>{openingNotice?.close();openingNotice=null;invoiceNoticeReady.value=true},3000)
  }
},{immediate:true})
onBeforeUnmount(()=>{clearTimeout(openingTimer);openingNotice?.close()})
function maximizeBounds(){
  const target=props.maximizeTarget&&document.querySelector(props.maximizeTarget)
  if(!target)return null
  const bounds=target.getBoundingClientRect()
  let left=Math.max(0,bounds.left),top=Math.max(0,bounds.top),right=Math.min(window.innerWidth,bounds.right),bottom=window.innerHeight
  // 内容可能比一屏更长；仅覆盖当前可见区域，保留导航与侧栏。
  for(let parent=target.parentElement;parent&&parent!==document.body;parent=parent.parentElement){
    const style=getComputedStyle(parent),rect=parent.getBoundingClientRect()
    if(/auto|scroll|hidden|clip/.test(style.overflowY)){top=Math.max(top,rect.top);bottom=Math.min(bottom,rect.bottom)}
    if(/auto|scroll|hidden|clip/.test(style.overflowX)){left=Math.max(left,rect.left);right=Math.min(right,rect.right)}
  }
  return {x:left,y:top,width:Math.max(1,right-left),height:Math.max(1,bottom-top)}
}
function minimumWindowHeight(){
  const root=dialogRef.value?.dialogContentRef?.$el
  const height=selector=>root?.querySelector(selector)?.getBoundingClientRect().height||0
  return Math.max(240,height(':scope > .el-dialog__header')+height(':scope > .el-dialog__footer')+100)
}
const geometry=useWindowGeometry(()=>dialogRef.value?.dialogContentRef?.$el||dialogRef.value?.$el?.querySelector?.('.el-dialog'),{maximizeBounds,minimumHeight:minimumWindowHeight})
let targetObserver
const refreshTargetBounds=()=>{if(geometry.state.maximized&&props.maximizeTarget)geometry.refreshBounds()}
function stopTargetObservation(){
  targetObserver?.disconnect()
  targetObserver=null
  window.removeEventListener('scroll',refreshTargetBounds,true)
}
function observeTarget(){
  stopTargetObservation()
  if(!props.modelValue||!props.maximizeTarget||!geometry.state.maximized||minimized.value)return
  const target=document.querySelector(props.maximizeTarget)
  if(!target)return
  window.addEventListener('scroll',refreshTargetBounds,true)
  targetObserver=new ResizeObserver(refreshTargetBounds)
  targetObserver.observe(target)
  if(target.parentElement)targetObserver.observe(target.parentElement)
}
const geometryStyle=computed(()=>{
  const style=windowGeometryStyle(geometry.state.rect,dialogRef.value?.dialogContentRef?.$el)
  if(!geometry.state.rect)return style
  return {...style,'--app-window-left':style.left,'--app-window-top':style.top,'--app-window-width':style.width,'--app-window-height':style.height}
})
function headerDrag(event){
  if(!props.draggable||geometry.state.maximized||!event.target.closest('.el-dialog__header')||event.target.closest('button,a,input,textarea,select,[contenteditable],.is-copyable-title,.dialog-field-search-header__search'))return
  if(event.target.closest('.app-window-drag-strip'))return
  if(getComputedStyle(event.target).userSelect==='text')return
  geometry.start(event)
}
function minimize(){const el=dialogRef.value?.dialogContentRef?.$el;minimizedTitle.value=attrs.title||el?.querySelector('.el-dialog__header')?.innerText?.split('\n')[0]||'窗口';minimized.value=true}
function restoreMinimized(){restoring.value=true;minimized.value=false}
function closeMinimized(){const done=()=>{minimized.value=false;emit('update:modelValue',false);emit('close');emit('closed')};const before=attrs.beforeClose??attrs['before-close'];if(before)before(done);else done()}
function handleOpened(){contentElement.value=dialogRef.value?.dialogContentRef?.$el;geometry.fit();if(restoring.value){restoring.value=false;return}resetUnmanagedWindow(contentElement.value,true);emit('opened')}
function handleClosed(){if(!minimized.value){resetUnmanagedWindow(contentElement.value);emit('closed')}}
watch(()=>props.modelValue,value=>{if(!value){resetUnmanagedWindow(contentElement.value);minimized.value=false;restoring.value=false;geometry.reset();contentElement.value=null}})
watch([()=>props.modelValue,()=>props.maximizeTarget,()=>geometry.state.maximized,minimized],observeTarget,{flush:'post'})
onBeforeUnmount(()=>{flushAutoDrafts();minimized.value=false;stopTargetObservation()})
watch(()=>props.modelValue,visible=>{if(!visible)flushAutoDrafts()},{flush:'sync'})

const resetPosition = () => {geometry.reset();return nextTick(() => dialogRef.value?.resetPosition?.())}
const handleClose = () => {flushAutoDrafts();dialogRef.value?.handleClose?.()}

// 无模态小窗允许焦点离开；普通业务弹窗继续使用 Element Plus 的焦点锁定。
const handleFocusOut = (event) => {
  // 固定聊天小窗是表单旁的协作入口，允许焦点在它和当前表单之间切换。
  if (props.nonModal || event.relatedTarget?.closest?.('.project-chat-window--pinned, .project-chat-dock--immersive')) event.stopImmediatePropagation()
}
const handleKeydown = (event) => {
  if (props.nonModal && ['Tab', 'Escape'].includes(event.key)) event.stopImmediatePropagation()
}

const handleModelValueUpdate = (value) => {
  if(minimized.value)return
  emit('update:modelValue', value)
}

const handleOpen = async () => {
  if(restoring.value)return
  if(props.priceOpeningNotice && noticeDue('price')){
    openingNotice=ElMessage({message:PRICE_NOTICE,type:'info',duration:3000,showClose:false})
    openingTimer=setTimeout(()=>{openingNotice?.close();openingNotice=null},3000)
  }
  if (props.resetOnOpen) await resetPosition()
  else await nextTick()
  if (props.defaultMaximized || attrs.fullscreen === true || attrs.fullscreen === '') geometry.maximize()
  observeTarget()
  if (props.nonModal) {
    const content = dialogRef.value?.dialogContentRef?.$el
    content?.closest('[role="dialog"]')?.setAttribute('aria-modal', 'false')
  }
  emit('open')
  // 通知已固定的全局小窗调整层级；不干预下拉面板和确认框。
  document.dispatchEvent(new CustomEvent('app-dialog-opened', {
    detail: { element: dialogRef.value?.dialogContentRef?.$el },
  }))
}

// 按需挂载的全局小窗初始即打开，Element Plus 此时不会触发 open 事件。
onMounted(() => {
  if (props.modelValue) handleOpen()
})

watch(()=>attrs.fullscreen,async value=>{
  if(!props.modelValue)return
  await nextTick()
  if(value===true||value==='')geometry.maximize()
  else if(value===false)geometry.restore()
})

defineExpose({ resetPosition, handleClose, minimize, restore:restoreMinimized, maximize:geometry.maximize })
</script>

<style>
.app-window-controls{position:absolute;top:4px;right:4px;display:flex;z-index:5;gap:2px}.app-window-controls button{width:30px;height:28px;border:0;border-radius:4px;background:transparent;color:#475569;font-size:19px;cursor:pointer}.app-window-controls button:hover{background:#e2e8f0}.app-window-controls button:last-child:hover{background:#fee2e2;color:#dc2626}.app-window-controls button:disabled{opacity:.4;cursor:default}.app-window-drag-strip{position:absolute;left:0;right:140px;top:0;height:24px;cursor:grab;z-index:3}.app-window-resize{position:absolute;z-index:8;display:block}.app-window-resize--n,.app-window-resize--s{height:6px;left:8px;right:8px;cursor:ns-resize}.app-window-resize--n{top:0}.app-window-resize--s{bottom:0}.app-window-resize--w,.app-window-resize--e{width:6px;top:8px;bottom:8px;cursor:ew-resize}.app-window-resize--w{left:0}.app-window-resize--e{right:0}.app-window-resize--nw,.app-window-resize--ne,.app-window-resize--sw,.app-window-resize--se{width:12px;height:12px}.app-window-resize--nw{left:0;top:0;cursor:nwse-resize}.app-window-resize--ne{right:0;top:0;cursor:nesw-resize}.app-window-resize--sw{left:0;bottom:0;cursor:nesw-resize}.app-window-resize--se{right:0;bottom:0;cursor:nwse-resize;background:linear-gradient(135deg,transparent 50%,#94a3b8 50%,#94a3b8 58%,transparent 58%,transparent 70%,#94a3b8 70%,#94a3b8 78%,transparent 78%)}.app-window-minibar{position:fixed;bottom:12px;z-index:200000;display:flex;max-width:210px;padding:5px;background:#fff;box-shadow:0 3px 16px #0f172a30;border:1px solid #cbd5e1;border-radius:8px}.app-window-minibar button{border:0;background:none;cursor:pointer;color:#334155;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:7px}.app-window-minibar button:first-child{max-width:175px}
.el-dialog.draggable-form-dialog {
  display: flex;
  flex-direction: column;
  max-width: calc(100vw - 32px);
  max-height: 90vh;
  overflow: hidden;
  transition: box-shadow 160ms ease;
}

.el-dialog.draggable-form-dialog.is-maximized {
  border-radius: 0;
  max-width: none !important;
  max-height: none !important;
}
.el-dialog.draggable-form-dialog.is-fullscreen{width:100vw!important;height:100vh!important;max-width:none!important;max-height:none!important;margin:0!important;border-radius:0}
.el-dialog.draggable-form-dialog.is-maximized > .el-dialog__header {
  cursor: default;
}

.el-dialog.draggable-form-dialog > .el-dialog__header {
  position:relative;
  padding-top:8px;
  min-height:36px;
  padding-right:144px;
  flex-shrink: 0;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.el-dialog.draggable-form-dialog > .el-dialog__body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

/* Some table dialogs use a flex body. Keep the instructions above their workspace. */
.draggable-form-dialog > .el-dialog__body:has(> .dialog-usage-instructions) {
  flex-direction: column;
}

.el-dialog.draggable-form-dialog > .el-dialog__footer {
  flex-shrink: 0;
  padding-top: 12px;
  border-top: 1px solid var(--el-border-color-lighter);
  background: var(--el-bg-color);
}

.el-dialog.draggable-form-dialog.is-maximized {
  border-radius: 0;
}

.draggable-form-dialog__heading { display: flex; align-items: center; gap: 12px; min-width: 0; }
.draggable-form-dialog__heading-content { position: relative; z-index: 4; flex: 1; min-width: 0; }
.draggable-form-dialog__maximize { flex-shrink: 0; margin-right: 28px; gap: 6px; }
.dialog-maximize-icon { position: relative; display: inline-block; width: 13px; height: 11px; border: 1px solid currentColor; box-sizing: border-box; margin-right: 6px; }
.dialog-maximize-icon--restore { width: 10px; height: 9px; margin-top: 3px; margin-right: 9px; }
.dialog-maximize-icon--restore::before { content: ''; position: absolute; width: 10px; height: 9px; box-sizing: border-box; border-top: 1px solid currentColor; border-right: 1px solid currentColor; top: -4px; left: 2px; }

.el-dialog.draggable-form-dialog.is-draggable .el-dialog__header {
  cursor: grab;
  user-select: none;
}

.el-dialog.draggable-form-dialog.is-dragging {
  box-shadow: 0 18px 48px rgb(15 23 42 / 24%);
}

.el-dialog.draggable-form-dialog.is-dragging .el-dialog__header {
  cursor: grabbing;
}

.el-dialog.draggable-form-dialog .el-dialog__headerbtn,
.el-dialog.draggable-form-dialog .el-dialog__header button,
.el-dialog.draggable-form-dialog .el-dialog__header a {
  cursor: pointer;
}

.el-dialog.draggable-form-dialog .el-dialog__header input,
.el-dialog.draggable-form-dialog .el-dialog__header textarea {
  cursor: text;
  user-select: text;
}

@media (pointer: coarse) {
  .el-dialog.draggable-form-dialog.is-draggable .el-dialog__header {
    cursor: default;
  }
}

@media (max-width: 768px) {
  .el-dialog.draggable-form-dialog {
    width: calc(100vw - 16px) !important;
    max-width: calc(100vw - 16px);
    max-height: calc(100dvh - 16px);
  }

  .el-dialog.draggable-form-dialog > .el-dialog__header,
  .el-dialog.draggable-form-dialog > .el-dialog__body,
  .el-dialog.draggable-form-dialog > .el-dialog__footer {
    padding-left: 12px;
    padding-right: 12px;
  }

  .el-dialog.draggable-form-dialog > .el-dialog__header {
    padding-right: 96px;
  }

  .el-dialog.draggable-form-dialog > .el-dialog__footer {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
  }

  .el-dialog.draggable-form-dialog > .el-dialog__footer .el-button {
    margin-left: 0;
  }

  .el-dialog.draggable-form-dialog .app-window-resize {
    display: none;
  }

  /* 表单标签改为置顶，避免窄屏下标签与控件左右挤压。 */
  .el-dialog.draggable-form-dialog .el-form:not(.el-form--inline) .el-form-item {
    display: block;
  }

  .el-dialog.draggable-form-dialog .el-form:not(.el-form--inline) .el-form-item__label {
    display: block;
    width: auto !important;
    height: auto;
    padding: 0 0 4px;
    line-height: 1.5;
    text-align: left;
  }

  .el-dialog.draggable-form-dialog .el-form:not(.el-form--inline) .el-form-item__content {
    margin-left: 0 !important;
  }

  .el-dialog.draggable-form-dialog .el-row {
    flex-wrap: wrap;
  }

  .el-dialog.draggable-form-dialog .el-row > [class*='el-col-'] {
    flex: 0 0 100%;
    max-width: 100%;
  }
}
/* 几何尺寸优先于业务窗口的默认宽高、移动端宽度和 fullscreen 样式。 */
.el-dialog.draggable-form-dialog.has-window-geometry{
  position:fixed!important;left:var(--app-window-left)!important;top:var(--app-window-top)!important;
  width:var(--app-window-width)!important;height:var(--app-window-height)!important;
  min-width:0!important;min-height:0!important;max-width:none!important;max-height:none!important;
  margin:0!important;transform:none!important;box-sizing:border-box!important;
}
</style>

<style>.app-window-header-main{min-width:0}.app-window-header-meta{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:8px;min-width:0}.app-window-header-meta:empty{display:none}.app-window-header-meta>.window-unsaved-indicator{margin:0}.app-window-header-meta__actions{margin-left:auto;display:flex;align-items:center;gap:12px}.app-window-header-meta .el-button{height:28px;padding-top:0;padding-bottom:0}@media(max-width:640px){.app-window-header-meta{flex-wrap:wrap}}</style>
