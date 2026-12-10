<template><span ref="anchor" class="window-frame-anchor" /><div v-if="!disabled && showDrag" class="window-frame-drag" title="按住此区域移动窗口" @mousedown="geometry.start($event)" /><i v-for="edge in disabled?[]:['n','s','w','e','nw','ne','sw','se']" :key="edge" class="app-window-resize" :class="`app-window-resize--${edge}`" title="拖动调整窗口大小" @mousedown="geometry.start($event,edge)" /></template>
<script setup>
import { ref,watch } from 'vue'
import { useWindowGeometry } from '@/composables/useWindowGeometry'
defineProps({disabled:Boolean,showDrag:{type:Boolean,default:true}})
const emit=defineEmits(['change']),anchor=ref()
const geometry=useWindowGeometry(()=>anchor.value?.parentElement)
defineExpose({start:geometry.start})
watch(()=>geometry.state.rect,rect=>{if(rect)emit('change',{...rect})},{deep:true,flush:'sync'})
</script>
<style scoped>
.window-frame-anchor{display:none}
.window-frame-drag{position:absolute;left:0;right:140px;top:0;height:24px;cursor:grab;z-index:9;pointer-events:auto}
/* 不依赖弹窗组件的全局样式；边缘始终盖在聊天正文、输入框和滚动条之上。 */
.app-window-resize{position:absolute;display:block;z-index:30;pointer-events:auto;touch-action:none}
.app-window-resize--n,.app-window-resize--s{height:8px;left:14px;right:14px;cursor:ns-resize}
.app-window-resize--n{top:0}.app-window-resize--s{bottom:0}
.app-window-resize--w,.app-window-resize--e{width:8px;top:14px;bottom:14px;cursor:ew-resize}
.app-window-resize--w{left:0}.app-window-resize--e{right:0}
.app-window-resize--nw,.app-window-resize--ne,.app-window-resize--sw,.app-window-resize--se{width:14px;height:14px}
.app-window-resize--nw{left:0;top:0;cursor:nwse-resize}.app-window-resize--se{right:0;bottom:0;cursor:nwse-resize}
.app-window-resize--ne{right:0;top:0;cursor:nesw-resize}.app-window-resize--sw{left:0;bottom:0;cursor:nesw-resize}
.app-window-resize:hover{background:color-mix(in srgb,var(--el-color-primary,#409eff) 22%,transparent)}
</style>
