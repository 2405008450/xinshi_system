<template><ChatMessageReferences v-if="source" ref="references" :key="`${source.projectType}:${source.projectId}`" :project-type="source.projectType" :project-id="source.projectId" @locate="locate" /></template>
<script setup>
import {nextTick,ref} from 'vue'
import ChatMessageReferences from './ChatMessageReferences.vue'
import {useProjectChatDock} from '@/composables/useProjectChatDock'
const source=ref(null),references=ref(),{openChat}=useProjectChatDock()
let generation=0
async function open(value,event){const version=++generation;if(!value?.projectType||!value?.projectId||!value?.messageId)return;const anchor=event?.currentTarget||document.activeElement;source.value={...value};await nextTick();if(version===generation)references.value?.open(value.messageId,{currentTarget:anchor})}
function locate(messageId){openChat({...source.value,messageId})}
defineExpose({open})
</script>
