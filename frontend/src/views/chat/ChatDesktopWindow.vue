<template>
  <main class="desktop-chat project-chat-dock">
    <header @dragover="headerFiles" @drop.capture="headerFiles"><div><TranslationChatHeading v-if="kind==='translation'" :project-id="projectId" :order-no="subtitle"/><template v-else><ChatTechnicalTaskHeading :project-id="projectId" :project-type="kind" active><strong>{{ title }}</strong></ChatTechnicalTaskHeading><small>{{ subtitle }}</small><ChatCustomerDeadline v-if="kind==='discussion'" :project-id="projectId" :project-type="kind"/></template><ChatConversationManagers :project-id="projectId" :project-type="kind" :annotation-filters="annotationFilters" @annotation-filters="filterAnnotation" /></div><ChatProjectStatusAction :project-id="projectId" :project-type="kind" /><el-button text @click="panel?.openSearch?.()">聊天记录</el-button><el-button text @click="minimize">最小化</el-button><el-button text @click="close">关闭置顶</el-button></header>
    <component :is="conversation" ref="panel" :project-id="projectId" :project-type="kind" :room-title="title" active conversation-mode compact :always-enabled="kind==='annotation'"/>
    <FilePreviewHost/>
  </main>
</template>
<script setup>
import '../../components/chat/chatBusinessTheme.css'
import {computed,ref} from 'vue'
import {useRoute} from 'vue-router'
import AnnotationGroupChat from '@/components/chat/AnnotationGroupChat.vue'
import ProjectChatPanel from '@/components/ProjectChatPanel.vue'
import DiscussionConversation from '@/components/chat/DiscussionConversation.vue'
import DirectChat from '@/components/chat/DirectChat.vue'
import TranslationChatHeading from '@/components/chat/TranslationChatHeading.vue'
import ChatTechnicalTaskHeading from '@/components/chat/ChatTechnicalTaskHeading.vue'
import ChatCustomerDeadline from '@/components/chat/ChatCustomerDeadline.vue'
import ChatConversationManagers from '@/components/chat/ChatConversationManagers.vue'
import ChatProjectStatusAction from '@/components/chat/ChatProjectStatusAction.vue'
import FilePreviewHost from '@/components/common/FilePreviewHost.vue'
import {handleChatHeaderFiles} from '@/utils/chatFileDrop'
const route=useRoute(),panel=ref(),annotationFilters=ref({mine:false,statuses:[]})
function filterAnnotation(filters){annotationFilters.value={...annotationFilters.value,...filters};window.parent.postMessage({type:'xinshi-desktop-chat-annotation-filter',mine:!!filters.mine},location.origin)}
const headerFiles=event=>handleChatHeaderFiles(event,files=>panel.value?.addFiles?.(files))
const kind=computed(()=>route.params.kind),projectId=computed(()=>route.params.id)
const title=computed(()=>String(route.query.title||'会话')),subtitle=computed(()=>String(route.query.subtitle||''))
const conversation=computed(()=>({annotation:AnnotationGroupChat,translation:ProjectChatPanel,discussion:DiscussionConversation,direct:DirectChat})[kind.value])
function close(){window.top.close()}
function minimize(){window.parent.postMessage({type:'xinshi-desktop-chat-minimize'},location.origin)}
</script>
<style scoped>
.desktop-chat{box-sizing:border-box;height:100dvh;display:flex;flex-direction:column;overflow:hidden;background:#f4f8ff}.desktop-chat>header{display:flex;align-items:center;gap:8px;padding:8px 12px;border-bottom:1px solid #c4dbef;background:#eaf4ff;flex:none}.desktop-chat>header>div{flex:1;min-width:0}.desktop-chat strong,.desktop-chat small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.desktop-chat small{color:#526781;margin-top:4px}.desktop-chat>:deep(section),.desktop-chat>:deep(.project-chat-panel){flex:1;min-height:0}.desktop-chat :deep(.group-composer),.desktop-chat :deep(.discussion-chat__composer){flex-shrink:0}
</style>
