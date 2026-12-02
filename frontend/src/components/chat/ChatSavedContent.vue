<template><div class="chat-saved-content"><button v-if="sources?.length" type="button" class="chat-saved-content__entry" title="查看来源消息及关联引用" @click="references.open(sources[0],$event)"><ScreenshotText :text="text" /></button><ScreenshotText v-else :text="text"/><el-button v-for="(source,index) in sources||[]" :key="`${source.projectType}:${source.projectId}:${source.messageId}`" link size="small" @click="references.open(source,$event)">查看来源及引用{{sources.length>1?` ${index+1}`:''}}</el-button><ChatSourceReferences ref="references"/></div></template>
<script setup>
import {ref} from 'vue'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import ChatSourceReferences from './ChatSourceReferences.vue'
defineProps({text:String,sources:Array})
const references=ref()
</script>
<style scoped>.chat-saved-content__entry{display:block;width:100%;border:0;padding:0;background:transparent;font:inherit;color:inherit;white-space:pre-wrap;overflow-wrap:anywhere;text-align:left;cursor:pointer}.chat-saved-content__entry:hover{background:#f1f5f9}.chat-saved-content>.el-button{display:block;margin:4px 0}</style>
