<template>
  <el-popover v-model:visible="visible" :title="content.title+' · 使用说明'" trigger="click" placement="bottom-start" :width="560" :z-index="zIndex" popper-class="dialog-usage-instructions" :teleported="true" @show="$emit('show')">
    <template #reference><el-button link size="small" type="primary" :aria-label="title+'使用说明'" @mousedown.stop @click.stop="zIndex=Math.max(100100,chatOverlayZIndex($event.currentTarget)+4)"><el-icon><QuestionFilled /></el-icon><span>使用说明</span></el-button></template>
    <div class="dialog-usage-heading"><el-button link @click="visible=false">关闭</el-button></div>
    <div class="dialog-usage-content"><p>{{content.purpose}}</p><ol><li v-for="step in content.steps" :key="step">{{step}}</li></ol></div>
  </el-popover>
</template>
<script setup>
import {ref} from 'vue'
import {QuestionFilled} from '@element-plus/icons-vue'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
defineProps({title:String,content:{type:Object,required:true}})
defineEmits(['show'])
const visible=ref(false),zIndex=ref(100100)
</script>
<style>
.dialog-usage-instructions.el-popover{max-width:calc(100vw - 32px);box-sizing:border-box;overflow-wrap:anywhere}.dialog-usage-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.dialog-usage-content{max-height:min(480px,calc(100vh - 160px));overflow-y:auto;line-height:1.8;font-size:14px}.dialog-usage-content p{margin:10px 0}.dialog-usage-content ol{margin:8px 0;padding-left:22px}.dialog-usage-content li{margin:8px 0}
</style>
