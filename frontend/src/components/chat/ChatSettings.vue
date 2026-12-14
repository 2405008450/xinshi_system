<template>
  <section class="chat-settings" aria-label="会话设置">
    <el-button text @click="helpVisible=true">会话使用帮助</el-button><ChatNavigationHelp v-model="helpVisible" />
    <ChatTimeDisplaySettings />
    <ChatMineStatusSettings />
    <ChatFolderDisplaySettings />
    <div class="chat-settings__annotation"><el-button text class="chat-settings__section" @click="translationVisible=true">笔译项目</el-button></div>
    <TranslationChatSettings v-model="translationVisible" />
    <div class="chat-settings__annotation">
      <el-button text class="chat-settings__section" :aria-expanded="annotationExpanded" @click="annotationExpanded=!annotationExpanded">标注项目</el-button>
      <div v-if="annotationExpanded" class="chat-settings__children">
        <el-button text @click="participantsVisible=true">默认参与人设置</el-button>
      </div>
    </div>
    <div class="chat-settings__annotation"><el-button text class="chat-settings__section" :aria-expanded="businessExpanded" @click="businessExpanded=!businessExpanded">资源需求通知</el-button><div v-if="businessExpanded" class="chat-settings__children"><el-button text @click="defaultKind='circle'">发圈设置</el-button><el-button text @click="defaultKind='post'">发帖设置</el-button><el-button text @click="defaultKind='wechat_public'">发圈（+公众号）设置</el-button><el-button text @click="defaultKind='xiaohongshu'">小红书设置</el-button><el-button text @click="defaultKind='development'">需求设置</el-button></div></div>
    <el-config-provider :z-index="10000"><ChatDispatchDefaultsDialog :kind="defaultKind" @close="defaultKind=''" /><ChatDefaultParticipantsDialog v-model="participantsVisible" /></el-config-provider>
  </section>
</template>
<script setup>
import TranslationChatSettings from './TranslationChatSettings.vue'

import { ref } from 'vue'
import ChatNavigationHelp from './ChatNavigationHelp.vue'
const helpVisible=ref(false)
import ChatTimeDisplaySettings from './ChatTimeDisplaySettings.vue'
import ChatMineStatusSettings from './ChatMineStatusSettings.vue'
import ChatFolderDisplaySettings from './ChatFolderDisplaySettings.vue'
import ChatDispatchDefaultsDialog from './ChatDispatchDefaultsDialog.vue'
import ChatDefaultParticipantsDialog from './ChatDefaultParticipantsDialog.vue'
const translationVisible=ref(false)
const annotationExpanded=ref(false),participantsVisible=ref(false),businessExpanded=ref(false),defaultKind=ref('')
</script>
<style scoped>
.chat-settings{min-height:0;overflow-y:auto}.chat-settings__annotation{padding:0 12px 12px}.chat-settings__section{width:100%;justify-content:flex-start;font-weight:600}.chat-settings__children{padding:6px 10px}.chat-settings__children .el-button{max-width:100%;white-space:normal}
</style>
