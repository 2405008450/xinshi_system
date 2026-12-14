<template>
 <section class="chat-folder-settings" aria-label="会话分组设置">
  <el-button text class="chat-folder-settings__toggle" :aria-expanded="expanded" @click="expanded=!expanded">会话分组与日期文件夹</el-button>
  <div v-if="expanded" class="chat-folder-settings__content">
   <strong>显示会话分组</strong>
   <p>{{ syncHiddenGroups ? '隐藏分组时，近期群聊和全部群聊中的对应会话也会隐藏。' : '当前仅隐藏分组，群聊列表仍显示对应会话。' }}可在“左侧导航栏”中调整。</p>
   <div class="chat-folder-settings__groups"><el-checkbox v-for="group in roots" :key="group.id" :model-value="!hiddenRootIds.includes(group.id)" @change="value=>setVisible(group.id,value)">{{group.name}}</el-checkbox></div>
   <el-button link @click="hiddenRootIds=[]">显示全部</el-button>
   <div class="chat-folder-settings__dates"><strong>项目日期文件夹</strong>
    <div v-for="group in projectRoots" :key="group.id" class="chat-folder-settings__date"><span>{{group.name}}</span><el-radio-group :aria-label="`${group.name}日期文件夹范围`" :model-value="normalizeFolderDays(dateFolderDays[group.id])" @change="value=>setDays(group.id,value)"><el-radio v-for="days in folderDayOptions" :key="days" :value="days">{{days}}天</el-radio></el-radio-group></div>
   </div>
   <p>默认显示最新两个月，其他月份收在“更早日期”。每个月独立显示最新3个日期，选择7／30天也分别按月生效；每月其他日期可展开查看。月份、日期均倒序排列，设置按当前账号保存。</p>
  </div>
 </section>
</template>
<script setup>
import {computed,ref} from 'vue'
import {useChatSessionCategories} from '@/composables/useChatSessionCategories'
import {useChatFolderPreferences} from '@/composables/useChatFolderPreferences'
import {sessionFolderNodes,placeCompanyConversations} from '@/utils/chatSessionFolders'
import {projectFolderModules,folderDayOptions,normalizeFolderDays} from '@/utils/chatFolderPreferences'
const expanded=ref(false),{categories}=useChatSessionCategories()
const {hiddenRootIds,dateFolderDays,syncHiddenGroups}=useChatFolderPreferences()
const roots=computed(()=>placeCompanyConversations([...sessionFolderNodes(categories.items,{technicalAccess:categories.technicalAccess}),{id:'personal:root',name:'自定义',parentKey:null}].filter(row=>!row.parentKey)))
const projectRoots=computed(()=>roots.value.filter(row=>projectFolderModules.includes(row.ruleKey)))
function setVisible(id,value){hiddenRootIds.value=value?hiddenRootIds.value.filter(key=>key!==id):[...new Set([...hiddenRootIds.value,id])]}
function setDays(id,value){dateFolderDays.value={...dateFolderDays.value,[id]:normalizeFolderDays(value)}}
</script>
<style scoped>
.chat-folder-settings{padding:0 12px 12px}.chat-folder-settings__toggle{width:100%;justify-content:flex-start;font-weight:600}.chat-folder-settings__content{padding:6px 10px}.chat-folder-settings__groups{display:flex;flex-direction:column;align-items:flex-start;max-height:240px;overflow-y:auto;margin:8px 0}.chat-folder-settings__groups .el-checkbox{margin-right:0;max-width:100%;height:auto;min-height:32px;white-space:normal}.chat-folder-settings__dates{border-top:1px solid #e2e8f0;margin-top:12px;padding-top:12px}.chat-folder-settings__date{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:8px}.chat-folder-settings__date .el-radio{margin-right:12px}.chat-folder-settings__date .el-radio:last-child{margin-right:0}.chat-folder-settings p{font-size:12px;color:#64748b;line-height:1.6}
</style>
