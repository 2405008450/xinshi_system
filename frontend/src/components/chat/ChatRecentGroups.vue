<template>
 <section class="chat-recent-groups" aria-label="私聊旁的近期群聊">
  <nav class="chat-recent-groups__tabs" aria-label="群聊列表范围">
   <el-button v-for="scope in scopes" :key="scope.key" text size="small" :type="scope.key==='recent'?'primary':''" :aria-pressed="scope.key==='recent'" @click="scope.key!=='recent'&&emit('scope',scope.key)">{{scope.label}}</el-button>
  </nav>
  <p class="chat-recent-session-count" role="status">近期群聊 · {{rows.length}} 个会话</p>
  <p v-if="error" class="chat-recent-groups__error" role="alert">{{error}} <el-button link @click="emit('retry')">重试</el-button></p>
  <div ref="list" class="chat-recent-groups__list">
   <el-empty v-if="!rows.length&&!error" description="暂无近期群聊" :image-size="48"/>
   <div v-for="session in paged" :key="session.key" :data-session-key="session.key" class="chat-recent-groups__row" draggable="true" @dragstart="dragChatSession($event,session)" :class="{'is-active':isActiveChatSession(session,activeKey),'has-unread-mention':Number(session.mentionUnread)>0}" role="button" tabindex="0" :title="[session.title,session.subtitle].filter(Boolean).join(' · ')" @click="open(session)" @keydown.enter.self.prevent="open(session)" @keydown.space.self.prevent="open(session)" @contextmenu.prevent="emit('menu',{event:$event,session})" @keydown.shift.f10.prevent="emit('menu',{event:$event,session})">
    <span class="chat-recent-groups__avatar" :class="{'is-urgent-notice':isUrgentProjectNotice(session)}" :title="isUrgentProjectNotice(session)?'紧急项目预告知':undefined" aria-hidden="true">{{isUrgentProjectNotice(session)?'急':chatAvatarText(session.title)}}</span>
    <div class="chat-recent-groups__main">
     <div class="chat-recent-groups__title"><strong>{{session.title}}</strong><el-icon v-if="session.pinned" title="已置顶"><Top/></el-icon><el-icon v-if="session.starred" title="已收藏"><StarFilled/></el-icon><time v-if="session.lastMessage?.createdAt">{{chatDateLabel(session.lastMessage.createdAt)}}</time></div>
     <div class="chat-recent-groups__meta"><ChatOrderIdentity v-if="['translation','annotation'].includes(session.projectType)&&session.subtitle" :order-no="session.subtitle" :project-type="session.projectType"/><small v-else>{{session.subtitle||typeLabel(session.projectType)}}</small><small v-if="Number.isFinite(session.memberCount)">{{session.memberCount}}人</small></div>
     <div class="chat-recent-groups__preview"><mark v-if="!session.mentionUnread && session.lastMessage?.mentionsMe" class="chat-recent-groups__mention is-read">{{ session.lastMessage.mentionAll ? '[@所有人]' : '[@我]' }}</mark><mark v-if="Number(session.mentionUnread)>Number(session.mentionAllUnread||0)" class="chat-recent-groups__mention">[@我]</mark><mark v-if="Number(session.mentionAllUnread)>0" class="chat-recent-groups__mention">[@所有人]</mark><span>{{session.lastMessage?`${session.lastMessage.senderName||''}：${screenshotPreview(session.lastMessage.preview||'')}`:'暂无消息'}}</span><b v-if="session.mentionUnread" role="button" tabindex="0" @click.stop="emit('unread-mention',session)" @keydown.enter.stop.prevent="emit('unread-mention',session)" @keydown.space.stop.prevent="emit('unread-mention',session)" :aria-label="`${session.mentionUnread}条未读提及`">{{session.mentionUnread>99?'99+':session.mentionUnread}}</b><i v-else-if="sessionUnreadSignal(session).ordinary" role="status" aria-label="有普通未读消息"/></div>
    </div>
    <el-button link class="chat-recent-groups__more" aria-label="会话操作" @click.stop="emit('menu',{event:$event,session})" @keydown.stop @mousedown.stop>⋯</el-button>
   </div>
  </div>
  <ChatListPagination v-model:page="page" v-model:page-size="pageSize" :total="rows.length" @change="list?.scrollTo(0, 0)"/>
 </section>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {Top,StarFilled} from '@element-plus/icons-vue'
import {recentGroupSessions,isActiveChatSession,sessionUnreadSignal} from '@/utils/chatSessionList'
import {chatAvatarText,chatDateLabel,isUrgentProjectNotice} from '@/utils/chatLayout'
import {dragChatSession} from '@/utils/chatPersonalFolders'
import {screenshotPreview} from '@/utils/screenshotReferences'
import ChatOrderIdentity from './ChatOrderIdentity.vue'
import ChatListPagination from './ChatListPagination.vue'
const props=defineProps({sessions:{type:Array,default:()=>[]},activeKey:String,error:String})
const emit=defineEmits(['open','select','unread-mention','scope','menu','retry'])
const rows=computed(()=>recentGroupSessions(props.sessions,props.activeKey))
const list=ref(null)
const page=ref(1),pageSize=ref(20),paged=computed(()=>rows.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
watch([()=>rows.value.length,pageSize],()=>{page.value=Math.min(page.value,Math.max(1,Math.ceil(rows.value.length/pageSize.value)))})
const scopes=[{key:'all',label:'全部群聊'},{key:'recent',label:'近期群聊'},{key:'favorites',label:'收藏夹'},{key:'mine',label:'我的项目'},{key:'closed',label:'最近关闭'}]
const typeLabel=type=>({annotation:'标注',translation:'笔译',discussion:'讨论'}[type]||'群聊')
function open(session){emit(session.opened?'select':'open',session)}
</script>
<style scoped>.chat-recent-session-count{flex:none;margin:0;padding:5px 12px;font-size:12px;color:#64748b}.chat-recent-groups__row.has-unread-mention .chat-recent-groups__title strong{color:#b91c1c}.chat-recent-groups__mention{flex:none;background:transparent;color:#dc2626;font-size:11px;font-weight:700;white-space:nowrap}.chat-recent-groups__mention.is-read{background:#fef3c7;color:#92400e;padding:0 3px;border-radius:3px;font-weight:400}</style>
<style scoped>
.chat-recent-groups{height:100%;display:flex;flex-direction:column;min-height:0;background:#f8fafc;color:#475569;font-size:12px}.chat-recent-groups__tabs{display:flex;flex:none;flex-wrap:wrap;gap:2px;padding:7px 8px;background:#edf6ff;border-bottom:1px solid #dbeafe}.chat-recent-groups__tabs .el-button{margin:0;padding:6px;font-size:11px}.chat-recent-groups__error{color:#b91c1c;padding:4px 10px}.chat-recent-groups__list{flex:1;min-height:0;overflow-y:auto;padding:8px}.chat-recent-groups__row{position:relative;display:flex;align-items:center;gap:10px;padding:10px 8px;margin-bottom:4px;border:1px solid transparent;border-radius:12px;background:#fff;cursor:pointer;min-width:0}.chat-recent-groups__row.is-active{background:#edf7f5;border-color:#88bdb6;box-shadow:inset 3px 0 0 #88bdb6}.chat-recent-groups__row:focus-visible{outline:2px solid #64748b}.chat-recent-groups__avatar{display:flex;align-items:center;justify-content:center;flex:none;width:40px;height:40px;border-radius:11px;background:#d9ecff;font-size:20px;font-weight:600;color:#475569}.chat-recent-groups__main{flex:1;min-width:0}.chat-recent-groups__title{display:flex;align-items:center;gap:4px}.chat-recent-groups__title strong{flex:1;min-width:0;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#1e293b}.chat-recent-groups__title time{flex:none;font-size:10px;color:#94a3b8}.chat-recent-groups__meta{display:flex;align-items:center;gap:6px;color:#94a3b8;margin-top:4px}.chat-recent-groups__preview{display:flex;align-items:center;gap:6px;margin-top:4px;color:#64748b}.chat-recent-groups__preview>span{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.chat-recent-groups__preview b{border-radius:8px;background:#dc2626;color:white;font-size:10px;padding:1px 4px}.chat-recent-groups__preview i{width:6px;height:6px;border-radius:50%;background:#94a3b8;flex:none}.chat-recent-groups__more{flex:none;margin:0}.chat-recent-groups :deep(.chat-list-pagination){flex:none}
</style>

<style scoped>.chat-recent-groups__avatar.is-urgent-notice{color:#dc2626;background:#fef2f2;font-weight:700}</style>
