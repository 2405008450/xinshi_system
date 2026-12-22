<template>
  <section v-if="compact" class="chat-folder-chips" aria-label="会话分组">
    <div class="chat-folder-chips__row">
      <button type="button" class="chat-folder-chips__chip" :class="{ 'is-active': !selected }" :aria-pressed="!selected" @click="$emit('select', '')">全部</button>
      <span v-for="root in roots" :key="root.id" class="chat-folder-chips__chip" :class="{ 'is-active': activeRootId === root.id }">
        <button type="button" class="chat-folder-chips__name" :aria-pressed="activeRootId === root.id" @click="openChild(root)">
        <span>{{ root.name }}</span><small>{{ count(root.id) }}</small></button>
        <button v-if="mentionCount(root.id)" type="button" class="chat-folder-tree__mention" :aria-label="`${root.name}，${mentionCount(root.id)} 条未读提及，打开群聊`" title="打开有未读提及的群聊" @click.stop="openUnread(root.id)">{{ mentionCount(root.id) > 99 ? '99+' : mentionCount(root.id) }}</button>
      </span>
    </div>
    <div v-if="subFolders.length" class="chat-folder-chips__row chat-folder-chips__row--sub">
      <span v-for="(child, childIndex) in subFolders" :key="child.id" class="chat-folder-chips__chip" :class="{ 'is-active': selected === child.id, 'is-stripe': childIndex % 2 === 1 }" :data-folder-id="child.id" :title="child.name">
        <button type="button" class="chat-folder-chips__name" :aria-pressed="selected === child.id" @click="openChild(child)">
        <span>{{ child.name }}</span><small>{{ count(child.id) }}</small></button>
        <button v-if="mentionCount(child.id)" type="button" class="chat-folder-tree__mention" :aria-label="`${child.name}，${mentionCount(child.id)} 条未读提及，打开群聊`" title="打开有未读提及的群聊" @click.stop="openUnread(child.id)">{{ mentionCount(child.id) > 99 ? '99+' : mentionCount(child.id) }}</button>
      </span>
    </div>
    <div v-if="expanded.has('personal:root')" class="chat-folder-chips__personal" v-show="selected === 'personal:root'">
      <button type="button" class="chat-folder-tree__act-btn" @click="startPersonal">新建个人文件夹</button>
      <ChatPersonalFolders ref="personalFolders" :selected="selected === 'personal:root'" @open="emit('open-conversation',$event)" @count="personalCount=$event" @select="emit('personal-select',$event)" />
    </div>
  </section>
  <section v-else ref="panel" class="chat-folder-tree" aria-label="会话分组" :style="{ height: `${groupsCollapsed ? 100 : panelHeight}px` }">
    <div class="chat-folder-tree__heading">
      <button type="button" class="chat-folder-tree__all-recent" title="显示所有分组的近期群聊" @click="emit('all-recent')">会话分组</button>
      <span class="chat-folder-tree__heading-actions">
        <button type="button" class="chat-folder-tree__head-btn" :disabled="!canLocate" :title="locateTitle" aria-label="定位当前会话所在分组" @click="emit('locate-active')"><el-icon><Aim /></el-icon></button>
        <template v-if="categories.canManage">
          <button type="button" class="chat-folder-tree__head-btn" :disabled="!!editing" title="新建一级会话" aria-label="新建一级会话" @click="start(null, null, true)"><el-icon><ChatDotRound /></el-icon></button>
          <button type="button" class="chat-folder-tree__head-btn" :disabled="!!editing" title="新建分组" aria-label="新建分组" @click="start()"><el-icon><FolderAdd /></el-icon></button>
        </template>
      </span>
    </div>
    <p v-if="categories.canManage && !categories.hierarchyReady" class="chat-folder-tree__hint">分类管理暂未就绪，请联系系统管理员</p>
    <div class="chat-folder-tree__scroll">
      <div class="chat-folder-tree__all-tools"><button type="button" class="chat-folder-tree__all chat-folder-tree__all-toggle" :disabled="!!editing||saving" :aria-expanded="!groupsCollapsed" :aria-label="groupsCollapsed ? '展开全部分组' : '折叠全部分组'" :title="groupsCollapsed ? '展开全部分组' : '折叠全部分组'" @click.stop="toggleAll">全部分组<el-icon class="chat-folder-tree__all-chevron" :class="{ 'is-collapsed': groupsCollapsed }" aria-hidden="true"><DArrowRight /></el-icon></button><el-button class="chat-folder-tree__collapse-all" link :disabled="!!editing||saving" title="折叠所有会话" aria-label="折叠所有会话" @click.stop="collapseAll"><svg width="20" height="20" viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 7 26 26M15 26H26V15M57 57 38 38M38 49V38H49" /></svg></el-button></div>
      <div v-for="root in roots" v-show="!groupsCollapsed" :key="root.id" class="chat-folder-tree__branch" :style="{'--folder-tint': folderTint(root)}">
        <div class="chat-folder-tree__row" :data-folder-row="root.id" @click.stop="clickRow($event,root)" :class="{ 'is-active': selected === root.id, 'is-locate-flash': flashedFolderId === root.id, 'drop-before': dropTarget === root.id && dropSide === 'before', 'drop-after': dropTarget === root.id && dropSide === 'after' }" @dragstart.stop="beginDrag($event, root.id)" @dragover.prevent="dragOver($event, root.id)" @drop.stop.prevent="drop(root.id)" @dragend="endDrag" @contextmenu="openProjects($event, root)" @keydown.shift.f10="openProjects($event, root)">
          <button v-if="!root.isConversation" type="button" class="chat-folder-tree__toggle" :aria-label="`${expanded.has(root.id) ? '收起' : '展开'}${root.name}`" :aria-expanded="expanded.has(root.id)" @click.stop="toggle(root.id)"><el-icon><ArrowDown v-if="expanded.has(root.id)" /><ArrowRight v-else /></el-icon></button>
          <span v-else class="chat-folder-tree__toggle" aria-hidden="true"><el-icon v-if="root.isConversation"><ChatDotRound /></el-icon><template v-else>#</template></span>
          <span class="chat-folder-tree__grip" :draggable="!editing" @pointerdown="beginPointerDrag($event,root.id)" role="button" tabindex="0" :aria-label="`拖动调整${root.name}顺序`" title="拖动调整顺序，Alt+↑/↓ 微调" @keydown.alt.up.prevent="moveBy(root.id,-1)" @keydown.alt.down.prevent="moveBy(root.id,1)">⠿</span>
          <button type="button" class="chat-folder-tree__name" :aria-pressed="selected === root.id" :data-folder-id="root.id" :aria-haspopup="root.id === annotationFolderId ? 'dialog' : undefined" :title="root.id === annotationFolderId ? '右键搜索标注项目，加入会话' : undefined" @click.stop="openChild(root)"><span class="chat-folder-tree__label">{{ root.name }}</span></button>
          <span class="chat-folder-tree__badges"><button v-if="mentionCount(root.id)" type="button" class="chat-folder-tree__mention" :aria-label="`${root.name}，${mentionCount(root.id)} 条未读提及，打开群聊`" title="打开有未读提及的群聊" @click.stop="openUnread(root.id)">{{ mentionCount(root.id) > 99 ? '99+' : mentionCount(root.id) }}</button><small v-if="!root.isConversation" class="chat-folder-tree__count" :aria-label="`${count(root.id)} 个对话`">{{ count(root.id) }}</small></span>
          <span v-if="categories.canManage && !root.isPersonal && (!root.isConversation || !root.builtin)" class="chat-folder-tree__row-actions" @click.stop>
            <button v-if="!root.isConversation" type="button" class="chat-folder-tree__act-btn" :disabled="!!editing || !categories.hierarchyReady" :aria-label="`在${root.name}下新建${root.id === resourceFolderId ? '讨论' : '会话'}`" :title="root.id === resourceFolderId ? '新建讨论' : '创建会话'" @click="start(root.id, null, true)"><el-icon><Plus /></el-icon></button>
            <button v-if="!root.isConversation" type="button" class="chat-folder-tree__act-btn" :disabled="!!editing || !categories.hierarchyReady" :aria-label="`在${root.name}下创建二级菜单`" title="创建二级菜单" @click="start(root.id, null, false, true)"><el-icon><FolderAdd /></el-icon></button>
            <button v-if="!root.builtin" type="button" class="chat-folder-tree__act-btn" :disabled="!!editing" :aria-label="`重命名${root.name}`" title="重命名" @click="start(root.parentKey, root)"><el-icon><Edit /></el-icon></button>
            <button v-if="!root.builtin && !root.deletionProtected" type="button" class="chat-folder-tree__act-btn is-danger" :disabled="!!editing || saving" :aria-label="`${root.isConversation ? '删除会话' : '移除'}${root.name}`" title="删除" @click="remove(root)"><el-icon><Close /></el-icon></button>
          </span>
          <button v-if="root.isPersonal" type="button" class="chat-folder-tree__act-btn" @click.stop="startPersonal" title="新建个人文件夹" aria-label="新建个人文件夹"><el-icon><FolderAdd /></el-icon></button>
        </div>
        <div v-if="expanded.has(root.id) || editing?.parentKey === root.id" class="chat-folder-tree__children">
          <ChatPersonalFolders v-if="root.isPersonal" ref="personalFolders" :selected="selected === 'personal:root'" :expand-all="personalExpandAll" :expand-revision="personalExpandRevision" @open="emit('open-conversation',$event)" @count="personalCount=$event" @select="emit('personal-select',$event)"/>
          <template v-for="(child, childIndex) in displayedChildren(root.id)" :key="child.id">
          <el-button v-if="child.isTechnicalEntry" link class="chat-technical-entry" @click="technicalPicker.open()">技术需求</el-button>
          <button v-else-if="child.isMonthFolder" type="button" class="chat-folder-tree__month" :data-folder-row="child.id" :aria-label="`${expanded.has(child.id)?'收起':'展开'}月份${child.name}`" :aria-expanded="expanded.has(child.id)" @click.stop="toggle(child.id)"><el-icon><FolderOpened v-if="expanded.has(child.id)"/><Folder v-else/></el-icon><span>{{child.name}}</span><small class="chat-folder-tree__count">{{count(child.id)}}</small></button>
          <button v-else-if="child.isOlderDates" type="button" class="chat-folder-tree__older" :style="{paddingLeft:`${(child.viewDepth||0)*18}px`}" :aria-expanded="expanded.has(child.id)" @click.stop="toggle(child.id)"><span>{{expanded.has(child.id)?'▾':'▸'}}</span>{{child.name}}</button>
          <button v-else-if="child.isArchiveToggle" type="button" class="chat-folder-tree__archive-toggle" :aria-expanded="archivedExpanded.has(root.id)" title="超过 30 天且无活跃会话的日期已自动折叠；历史群聊可在「全部」或搜索中查看" @click="toggleArchived(root.id)">
            <el-icon><ArrowDown v-if="archivedExpanded.has(root.id)" /><ArrowRight v-else /></el-icon>
            <span>历史日期（{{ child.count }} 个已归档）</span>
          </button>
          <div v-else class="chat-folder-tree__row" :data-folder-row="child.id" :style="child.viewDepth ? {marginLeft:`${child.viewDepth*18}px`} : undefined" @click.stop="clickRow($event,child)" :class="{ 'is-active': selected === child.id, 'is-locate-flash': flashedFolderId === child.id, 'is-subgroup': child.id === annotationStatusGroupId, 'is-nested': child.parentKey !== root.id, 'is-archived': child.isArchivedDate, 'is-stripe': childIndex % 2 === 1, 'drop-before': dropTarget === child.id && dropSide === 'before', 'drop-after': dropTarget === child.id && dropSide === 'after' }" @contextmenu="openCategoryMenu($event, child)" @keydown.shift.f10="openCategoryMenu($event, child)" @dragstart.stop="beginDrag($event, child.id)" @dragover.prevent="dragOver($event, child.id)" @drop.stop.prevent="drop(child.id)" @dragend="endDrag">
            <button v-if="children(child.id).length" type="button" class="chat-folder-tree__toggle" :aria-expanded="expanded.has(child.id)" :aria-label="`${expanded.has(child.id) ? '收起' : '展开'}${child.name}`" @click.stop="toggle(child.id)"><el-icon><ArrowDown v-if="expanded.has(child.id)" /><ArrowRight v-else /></el-icon></button><span v-if="!child.builtin && !child.fixedTop" class="chat-folder-tree__grip" :draggable="!editing && !child.builtin" @pointerdown="beginPointerDrag($event,child.id)" role="button" tabindex="0" :aria-label="`拖动调整${child.name}顺序`" title="拖动调整顺序，Alt+↑/↓ 微调" @keydown.alt.up.prevent="moveBy(child.id,-1)" @keydown.alt.down.prevent="moveBy(child.id,1)">⠿</span>
            <button type="button" class="chat-folder-tree__name" :data-folder-id="child.id" :title="child.name" :aria-pressed="selected === child.id" @click.stop="openChild(child)"><el-icon v-if="child.statusIcon" aria-hidden="true"><component :is="statusIcons[child.statusIcon]" /></el-icon><el-icon v-else-if="child.ruleKey === 'project-status'" aria-hidden="true"><Folder /></el-icon><el-icon v-else-if="child.conversationIcon" aria-hidden="true"><component :is="statusIcons[child.conversationIcon]" /></el-icon><el-icon v-else-if="child.isConversation"><ChatDotRound /></el-icon><span class="chat-folder-tree__label">{{ child.name }}</span></button>
          <span class="chat-folder-tree__badges"><button v-if="mentionCount(child.id)" type="button" class="chat-folder-tree__mention" :aria-label="`${child.name}，${mentionCount(child.id)} 条未读提及，打开群聊`" title="打开有未读提及的群聊" @click.stop="openUnread(child.id)">{{ mentionCount(child.id) > 99 ? '99+' : mentionCount(child.id) }}</button><small v-if="!child.isConversation" class="chat-folder-tree__count" :aria-label="`${count(child.id)} 个对话`">{{ count(child.id) }}</small></span>
            <span v-if="categories.canManage && !child.builtin" class="chat-folder-tree__row-actions" @click.stop>
              <button v-if="!child.isConversation && child.parentKey === root.id" type="button" class="chat-folder-tree__act-btn" :disabled="!!editing || !categories.hierarchyReady" :aria-label="`在${child.name}下新建会话`" title="新建会话" @click="start(child.id, null, true)"><el-icon><Plus /></el-icon></button>
              <button type="button" class="chat-folder-tree__act-btn" :disabled="!!editing" :aria-label="`重命名${child.name}`" title="重命名" @click="start(child.parentKey, child)"><el-icon><Edit /></el-icon></button>
              <button v-if="!child.deletionProtected && child.parentKey !== resourceFolderId" type="button" class="chat-folder-tree__act-btn is-danger" :disabled="!!editing || saving" :aria-label="`${child.isConversation ? '删除会话' : '删除分类'}${child.name}`" title="删除" @click="remove(child)"><el-icon><Close /></el-icon></button>
            </span>
          </div>
          <ChatInlineNameEditor v-if="editing?.parentKey === child.id" :key="editKey" :initial-name="editing.name" label="会话名称" :saving="saving" :error="error" @save="save" @cancel="cancel" />
          </template>
          <ChatInlineNameEditor v-if="editing?.parentKey === root.id" :key="editKey" :initial-name="editing.name" :label="editing?.directory || editing?.id && !editing?.isConversation ? '二级菜单名称' : '会话名称'" :saving="saving" :error="error" @save="save" @cancel="cancel" />
          <small v-if="!root.isPersonal && !children(root.id).length && editing?.parentKey !== root.id" class="chat-folder-tree__hint">暂无会话或分类</small>
        </div>
        <ChatInlineNameEditor v-if="editing?.id === root.id && !editing.parentKey" :key="editKey" :initial-name="editing.name" :label="editing.isConversation || editing.conversation ? '一级会话名称' : '一级目录名称'" :saving="saving" :error="error" @save="save" @cancel="cancel" />
      </div>
      <ChatInlineNameEditor v-if="editing && !editing.id && !editing.parentKey" :key="editKey" :label="editing.isConversation || editing.conversation ? '一级会话名称' : '一级目录名称'" :saving="saving" :error="error" @save="save" @cancel="cancel" />
    </div>
    <div class="chat-folder-tree__resize" role="separator" aria-label="调整分组区域高度" aria-orientation="horizontal" tabindex="0" :aria-valuenow="panelHeight" :aria-valuemin="100" :aria-valuemax="maxHeight()" @pointerdown="beginResize" @keydown.up.prevent="resizeBy(-20)" @keydown.down.prevent="resizeBy(20)" />
    <el-popover v-model:visible="annotationMenuVisible" :virtual-ref="annotationMenuAnchor" :z-index="annotationMenuZ" virtual-triggering :trigger="[]" placement="right-start" :width="160">
      <div v-if="categoryMenuTarget" class="chat-folder-tree__context-menu"><el-button v-if="!categoryMenuTarget.isConversation" text @click.stop="categoryCommand('create')">新建会话</el-button><el-button text @click.stop="categoryCommand('rename')">重命名</el-button><el-button v-if="!categoryMenuTarget.deletionProtected" text type="danger" @click.stop="categoryCommand('delete')">删除</el-button></div>
      <div v-else class="chat-folder-tree__context-menu"><el-button text @click.stop="annotationMenuVisible = false; emit('browse-annotation')">项目搜索</el-button><el-button v-if="hasPermission('projects:write')" text @click.stop="annotationMenuVisible = false; createRequest++">新增项目</el-button><el-button text @click.stop="annotationMenuVisible=false;technicalPicker.open()">技术需求</el-button></div>
    </el-popover>
    <TechnicalRequirementsPicker ref="technicalPicker" />
    <el-config-provider v-if="createRequest" :z-index="annotationMenuZ+10"><AnnotationProjectCreator embedded create-only :create-request="createRequest" /></el-config-provider>
  </section>
</template>
<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessageBox, ElMessage } from 'element-plus'
import { Aim, ArrowDown, ArrowRight, DArrowRight, FolderOpened, ChatDotRound, Close, Edit, FolderAdd, Plus, Loading, Clock, CircleClose, CircleCheck, Document, Folder, Grid, UserFilled, Promotion, School, MoreFilled } from '@element-plus/icons-vue'
import { useChatSessionCategories } from '@/composables/useChatSessionCategories'
import { annotationFolderEntries, annotationFolderId, annotationStatusGroupId, createSessionFolderIndex, resourceFolderId, sessionFolderNodes, placeCompanyConversations } from '@/utils/chatSessionFolders'
import { partitionArchivedDateFolders } from '@/utils/chatDateFolderArchive'
import { hasPermission } from '@/utils/permission'
import { canStartChatNameEditing } from '@/composables/useChatNameEditing'
import ChatInlineNameEditor from './ChatInlineNameEditor.vue'
import {chatGroupPalette} from '@/utils/chatGroupColors'
import {projectFolderModules,projectMonthFolders,projectMonthFolderId} from '@/utils/chatFolderPreferences'
import {useChatFolderPreferences} from '@/composables/useChatFolderPreferences'
import TechnicalRequirementsPicker from './TechnicalRequirementsPicker.vue'
import ChatPersonalFolders from './ChatPersonalFolders.vue'
const personalFolders=ref(),personalCount=ref(0),personalExpandAll=ref(false),personalExpandRevision=ref(0)
const technicalPicker=ref()
async function startPersonal(){expanded.value=new Set([...expanded.value,'personal:root']);persist();await nextTick();const list=Array.isArray(personalFolders.value)?personalFolders.value[0]:personalFolders.value;list?.edit()}
function folderAccent(row){
  return chatGroupPalette(row).accent
}
const statusIcons = { Loading, Clock, CircleClose, CircleCheck, Document, Grid, UserFilled, Promotion, School, MoreFilled, ChatDotRound }
const props = defineProps({ active: { type: Boolean, default: true }, selected: { type: String, default: '' }, sessions: { type: Array, default: () => [] }, compact: { type: Boolean, default: false }, canLocate: { type: Boolean, default: false }, locateTitle: { type: String, default: '定位当前会话所在分组' } })
const emit = defineEmits(['select', 'changed', 'browse-annotation', 'open-conversation', 'unread', 'locate-active', 'personal-select', 'all-recent'])
function openProjects(event, row) {
  if (row.isConversation) return openCategoryMenu(event, row)
  if (row.id !== annotationFolderId || !hasPermission('projects:read')) return
  showContextMenu(event)
}
function openCategoryMenu(event, row) {
  if (!categories.canManage || row.builtin || editing.value || saving.value) return
  showContextMenu(event, row)
}
function showContextMenu(event, row=null) {
  event.preventDefault(); event.stopPropagation()
  categoryMenuTarget.value = row
  let topZ = 2100
  for (let element = event.currentTarget; element; element = element.parentElement) {
    topZ = Math.max(topZ, Number.parseInt(window.getComputedStyle(element).zIndex, 10) || 0)
  }
  annotationMenuZ.value = topZ + 1
  annotationMenuAnchor.value = event.currentTarget; annotationMenuVisible.value = true
}
const annotationMenuVisible = ref(false), annotationMenuAnchor = ref(null)
const categoryMenuTarget = ref(null)
function categoryCommand(command) {
  const row = categoryMenuTarget.value
  annotationMenuVisible.value = false
  if (!row || !categories.canManage) return
  if (command === 'create') start(row.id, null, true)
  else if (command === 'rename') start(row.parentKey, row)
  else if (command === 'delete') void remove(row)
}
const annotationMenuZ = ref(2101)
const createRequest = ref(0)
const AnnotationProjectCreator = defineAsyncComponent(() => import('@/views/project/AnnotationProjects.vue'))
const { categories, create, update, refresh } = useChatSessionCategories()
const nodes = computed(() => [...sessionFolderNodes(categories.items, { technicalAccess: categories.technicalAccess }),{id:'personal:root',name:'自定义',parentKey:null,builtin:true,isPersonal:true}])
const preferenceKey = `xinshi.chatFolderLayout.${localStorage.getItem('user_id') || 'anonymous'}`
let saved = {}
try { saved = JSON.parse(localStorage.getItem(preferenceKey) || '{}') || {} } catch { /* 使用默认布局。 */ }
const order = ref(Array.isArray(saved.order) ? saved.order.filter(id => typeof id === 'string') : [])
const panel = ref(), panelHeight = ref(Math.max(100, Math.min(Number(saved.height) || 270, window.innerHeight * .55))), dragged = ref('')
const manualOrder = ref(saved.orderVersion === 2 && saved.manualOrder === true)
const dropTarget = ref(''), dropSide = ref('before')
const rankMap = computed(() => new Map(order.value.map((id, index) => [id, index])))
const rank = id => rankMap.value.has(id) ? rankMap.value.get(id) : order.value.length
const allRoots = computed(() => { const rows = nodes.value.filter(row => !row.parentKey).sort((a,b)=>rank(a.id)-rank(b.id)); return manualOrder.value ? rows : placeCompanyConversations(rows) })
const {hiddenRootIds,dateFolderDays,mineStatuses,syncHiddenGroups}=useChatFolderPreferences()
const roots=computed(()=>allRoots.value.filter(row=>!hiddenRootIds.value.includes(row.id)))
watch(dateFolderDays,()=>{expanded.value=new Set([...expanded.value].filter(key=>!key.startsWith('older-dates:')));persist()})
function persist() { try { localStorage.setItem(preferenceKey, JSON.stringify({ order: order.value, height: panelHeight.value, manualOrder: manualOrder.value, orderVersion: 2, groupsCollapsed:groupsCollapsed.value, expanded: [...expanded.value],syncHiddenGroups:syncHiddenGroups.value,mineStatuses:mineStatuses.value,hiddenRootIds:hiddenRootIds.value,dateFolderDays:dateFolderDays.value })) } catch { /* 本次调整仍然生效。 */ } }
function folderTint(row) { const colors = ['#64748b','#0d9488','#334155','#7c3aed','#d97706','#0284c7']; const index = ['resource','annotation','translation','interpretation','recruitment','technical'].indexOf(row.ruleKey); return colors[index < 0 ? [...row.id].reduce((n,c)=>n+c.charCodeAt(0),0)%colors.length : index] }
function beginDrag(event, id) {
  const row=nodes.value.find(item=>item.id===id)
  if (editing.value || row?.builtin && row.parentKey) { event.preventDefault(); return }
  dragged.value=id;event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('application/x-xinshi-folder',id)
}
function endDrag(){dragged.value='';dropTarget.value=''}
function dragOver(event,id){
  if(!dragged.value)return
  const source=nodes.value.find(row=>row.id===dragged.value),target=nodes.value.find(row=>row.id===id)
  if(!target||target.id===source?.id||(source?.parentKey||'')!==(target.parentKey||''))return
  dropTarget.value=id;dropSide.value=event.clientY<event.currentTarget.getBoundingClientRect().top+event.currentTarget.offsetHeight/2?'before':'after'
  event.dataTransfer.dropEffect='move'
  const scroll=panel.value?.querySelector('.chat-folder-tree__scroll'),rect=scroll?.getBoundingClientRect()
  if(rect){if(event.clientY<rect.top+36)scroll.scrollTop-=18;else if(event.clientY>rect.bottom-36)scroll.scrollTop+=18}
}
function saveOrder(ids,parent){order.value=[...order.value.filter(key=>!ids.includes(key)),...ids];if(!parent)manualOrder.value=true;persist()}
function drop(id) {
  if(!dragged.value||dragged.value===id)return endDrag()
  const parent=nodes.value.find(row=>row.id===id)?.parentKey||''
  if((nodes.value.find(row=>row.id===dragged.value)?.parentKey||'')!==parent)return endDrag()
  const ids=(parent?children(parent):roots.value).map(row=>row.id).filter(key=>key!==dragged.value)
  const to=ids.indexOf(id);if(to<0)return endDrag()
  ids.splice(to+(dropSide.value==='after'?1:0),0,dragged.value);saveOrder(ids,parent);endDrag()
}
function moveBy(id,delta){
  const row=nodes.value.find(item=>item.id===id);if(!row||editing.value||row.builtin&&row.parentKey)return
  const ids=(row.parentKey?children(row.parentKey):roots.value).map(item=>item.id),from=ids.indexOf(id),to=from+delta
  if(from<0||to<0||to>=ids.length)return
  ids.splice(from,1);ids.splice(to,0,id);saveOrder(ids,row.parentKey)
}
let stopPointerDrag=()=>{}
function beginPointerDrag(event,id){
  const row=nodes.value.find(item=>item.id===id)
  if(event.button!==0||editing.value||!row||row.builtin&&row.parentKey)return
  event.preventDefault();event.stopPropagation();stopPointerDrag()
  const handle=event.currentTarget,startX=event.clientX,startY=event.clientY,pointer=event.pointerId
  let moved=false,x=startX,y=startY
  handle.setPointerCapture(pointer)
  const update=()=>{
    if(!moved)return
    const scroll=panel.value?.querySelector('.chat-folder-tree__scroll'),rect=scroll?.getBoundingClientRect()
    if(rect){if(y<rect.top+36)scroll.scrollTop-=14;else if(y>rect.bottom-36)scroll.scrollTop+=14}
    const element=document.elementFromPoint(x,y)?.closest('.chat-folder-tree__row[data-folder-row]')
    const target=nodes.value.find(item=>item.id===element?.dataset.folderRow)
    if(!target||target.id===id||(row.parentKey||'')!==(target.parentKey||'')){dropTarget.value='';return}
    dropTarget.value=target.id;const bounds=element.getBoundingClientRect();dropSide.value=y<bounds.top+bounds.height/2?'before':'after'
  }
  const move=e=>{x=e.clientX;y=e.clientY;if(!moved&&Math.hypot(x-startX,y-startY)>=4){moved=true;dragged.value=id}update()}
  const up=()=>{if(moved&&dropTarget.value)drop(dropTarget.value);stopPointerDrag()}
  const cancel=()=>stopPointerDrag()
  const timer=window.setInterval(update,40)
  stopPointerDrag=()=>{window.clearInterval(timer);handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',up);handle.removeEventListener('pointercancel',cancel);if(handle.hasPointerCapture(pointer))handle.releasePointerCapture(pointer);endDrag()}
  handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',up);handle.addEventListener('pointercancel',cancel)
}
onBeforeUnmount(()=>stopPointerDrag())
function maxHeight() { return Math.max(100, Math.floor((panel.value?.parentElement?.clientHeight || window.innerHeight) - 220)) }
function resizeBy(delta) { panelHeight.value = Math.max(100, Math.min(maxHeight(), panelHeight.value + delta)); persist() }
let stopResize = () => {}
function beginResize(event) {
  if (event.button !== 0) return
  event.preventDefault(); stopResize()
  const y = event.clientY, height = panelHeight.value, handle = event.currentTarget
  handle.setPointerCapture(event.pointerId)
  const move = e => { panelHeight.value = Math.max(100, Math.min(maxHeight(), height + e.clientY - y)) }
  stopResize = () => { handle.removeEventListener('pointermove', move); handle.removeEventListener('pointerup', stopResize); handle.removeEventListener('pointercancel', stopResize); if (handle.hasPointerCapture(event.pointerId)) handle.releasePointerCapture(event.pointerId); persist() }
  handle.addEventListener('pointermove', move); handle.addEventListener('pointerup', stopResize); handle.addEventListener('pointercancel', stopResize)
}
onBeforeUnmount(() => stopResize())
const childrenMap = computed(() => {
  const grouped = new Map()
  for (const row of nodes.value) {
    if (!row.parentKey) continue
    let list = grouped.get(row.parentKey)
    if (!list) {
      list = []
      grouped.set(row.parentKey, list)
    }
    list.push(row)
  }
  for (const list of grouped.values()) {
    list.sort((a, b) => Number(!!b.fixedTop) - Number(!!a.fixedTop) || rank(a.id) - rank(b.id))
  }
  return grouped
})
const children = id => childrenMap.value.get(id) || []
const monthGroups=computed(()=>new Map(nodes.value.filter(row=>projectFolderModules.includes(row.ruleKey)).map(root=>[root.id,projectMonthFolders(annotationFolderEntries(children(root.id),root.id),dateFolderDays.value[root.id])])))
const countNodes=computed(()=>{
 const parents=new Map(),months=[]
 for(const [rootId,group] of monthGroups.value)for(const month of group.months){
  const id=projectMonthFolderId(rootId,month.month)
  months.push({id,parentKey:rootId})
  for(const row of month.dates)parents.set(row.id,id)
 }
 return [...nodes.value.map(row=>parents.has(row.id)?{...row,parentKey:parents.get(row.id)}:row),...months]
})
const visibleChildren = id => {
 const group=monthGroups.value.get(id)
 const expandRow=(row,depth=0)=>[{...row,viewDepth:depth},...(expanded.value.has(row.id)?children(row.id).map(child=>({...child,viewDepth:depth+1})):[])]
 if(!group)return annotationFolderEntries(children(id),id).flatMap(row=>expandRow(row,row.parentKey===id?0:1))
 const monthRows=month=>{
  const key=projectMonthFolderId(id,month.month),rows=[{id:key,parentKey:id,name:month.name,isMonthFolder:true}]
  if(!expanded.value.has(key))return rows
  rows.push(...month.recent.flatMap(row=>expandRow(row,1)))
  if(month.older.length){
   const olderKey=`older-dates:${key}`
   rows.push({id:olderKey,parentKey:key,isOlderDates:true,viewDepth:1,name:`更早日期（${month.older.length}）`})
   if(expanded.value.has(olderKey))rows.push(...month.older.flatMap(row=>expandRow(row,1)))
  }
  return rows
 }
 const rows=[...group.other.flatMap(row=>expandRow(row)),...group.recent.flatMap(monthRows)]
 if(group.older.length){
  const key=`older-months:${id}`
  rows.push({id:key,parentKey:id,isOlderDates:true,name:`更早日期（${group.older.length}个月）`})
  if(expanded.value.has(key))rows.push(...group.older.flatMap(monthRows))
 }
 return rows
}
const archivedExpanded = ref(new Set())
function toggleArchived(rootId) {
  const next = new Set(archivedExpanded.value)
  next.has(rootId) ? next.delete(rootId) : next.add(rootId)
  archivedExpanded.value = next
}
const groupsCollapsed=ref(saved.groupsCollapsed===true)
function collapseAll() {
  if (editing.value || saving.value) return
  personalExpandAll.value = false
  personalExpandRevision.value++
  expanded.value = new Set()
  archivedExpanded.value = new Set()
  persist()
}
function toggleAll() {
  if (editing.value || saving.value) return
  groupsCollapsed.value = !groupsCollapsed.value
  persist()
}
function partitionChildren(rootId) {
  const rows = visibleChildren(rootId)
  if (projectFolderModules.includes(nodes.value.find(row => row.id === rootId)?.ruleKey)) {
    return { activeRows: rows, archivedRows: [] }
  }
  return partitionArchivedDateFolders(rows, {
    getCount: id => folderStats.value.counts.get(id) || 0,
    getMentionCount: id => folderStats.value.mentionUnreads.get(id) || 0,
    hasChildren: id => children(id).length > 0,
    selectedId: props.selected,
    editingId: editing.value?.id || '',
    editingParentKey: editing.value?.parentKey || '',
  })
}
function displayedChildren(rootId) {
  const { activeRows, archivedRows } = partitionChildren(rootId)
  if (!archivedRows.length) return activeRows
  const toggleRow = { id: `archived-dates:${rootId}`, isArchiveToggle: true, count: archivedRows.length }
  if (!archivedExpanded.value.has(rootId)) return [...activeRows, toggleRow]
  return [...activeRows, toggleRow, ...archivedRows.map(row => ({ ...row, isArchivedDate: true }))]
}
const activeRootId = computed(() => {
  let row = nodes.value.find(item => item.id === props.selected)
  while (row?.parentKey) {
    const parent = nodes.value.find(item => item.id === row.parentKey)
    if (!parent) break
    row = parent
  }
  return row?.id || ''
})
const subFolders = computed(() => (activeRootId.value ? partitionChildren(activeRootId.value).activeRows : []))
const folderStats = computed(() => createSessionFolderIndex(props.sessions, countNodes.value))
const count = id => id === 'personal:root' ? personalCount.value : folderStats.value.counts.get(id) || 0
const expanded = ref(new Set(Array.isArray(saved.expanded) ? saved.expanded : []))
const editing = ref(null), saving = ref(false), error = ref(''), editKey = ref(0)
function toggle(id) { const value = new Set(expanded.value); value.has(id) ? value.delete(id) : value.add(id); expanded.value = value; persist() }
const flashedFolderId = ref('')
let flashTimer = 0
onBeforeUnmount(() => { window.clearTimeout(flashTimer) })
async function reveal(id = props.selected, { expand = false, flash = false } = {}) {
  if (editing.value) return
  const row = countNodes.value.find(item => item.id === id)
  if (!row) return
  // 普通自动定位只滚动到分组，不展开二级目录；用户主动点击「定位」时才精准展开所有祖先及归档日期段。
  if (expand) {
    const ancestors = []
    let cur = row
    const seen = new Set()
    while (cur?.parentKey && !seen.has(cur.id)) {
      seen.add(cur.id)
      ancestors.push(cur.parentKey)
      cur = countNodes.value.find(item => item.id === cur.parentKey)
    }
    if (ancestors.length) {
      const nextExpanded = new Set(expanded.value)
      for (const ancestorId of ancestors) nextExpanded.add(ancestorId)
      for(const [rootId,group] of monthGroups.value){
        for(const month of group.months){
          if(!month.dates.some(date=>date.id===row.id||ancestors.includes(date.id)))continue
          const monthId=projectMonthFolderId(rootId,month.month)
          if(group.older.includes(month))nextExpanded.add(`older-months:${rootId}`)
          if(month.older.some(date=>date.id===row.id||ancestors.includes(date.id)))nextExpanded.add(`older-dates:${monthId}`)
        }
      }
      expanded.value = nextExpanded
      persist()
    }
    const rootId = cur?.id || row.id
    if (rootId && rootId !== row.id) {
      const { archivedRows } = partitionChildren(rootId)
      if (archivedRows.some(item => item.id === row.id || ancestors.includes(item.id))) {
        const nextArchived = new Set(archivedExpanded.value)
        nextArchived.add(rootId)
        archivedExpanded.value = nextArchived
      }
    }
  }
  await nextTick()
  const scroll = panel.value?.querySelector('.chat-folder-tree__scroll')
  const target = Array.from(panel.value?.querySelectorAll('.chat-folder-tree__row') || []).find(
    element => element.getAttribute('data-folder-row') === row.id || element.querySelector('.chat-folder-tree__name')?.getAttribute('data-folder-id') === row.id,
  )
  if (scroll && target) {
    const a = target.getBoundingClientRect()
    const b = scroll.getBoundingClientRect()
    if (expand) {
      const centeredTop = scroll.scrollTop + (a.top - b.top) - Math.max(0, (b.height - a.height) / 2)
      scroll.scrollTo({ top: Math.max(0, centeredTop), behavior: 'smooth' })
    } else if (a.top < b.top || a.bottom > b.bottom) {
      scroll.scrollTo({ top: scroll.scrollTop + a.top - b.top, behavior: 'auto' })
    }
  }
  if (flash) {
    window.clearTimeout(flashTimer)
    flashedFolderId.value = ''
    await nextTick()
    flashedFolderId.value = row.id
    flashTimer = window.setTimeout(() => { flashedFolderId.value = '' }, 1600)
  }
}
// 分别观察标量，避免轮询替换分组数据时因数组引用变化反复拉回滚动位置。
// 普通点击和轮询不自动定位，避免打断手动滚动。
defineExpose({reveal})
const mentionCount = id => folderStats.value.mentionUnreads.get(id) || 0
function openUnread(id) {
  const sessions = folderStats.value.mentionByFolder.get(id)
  if (sessions?.size) emit('unread', id, [...sessions.values()])
}
function start(parentKey = null, row = null, conversation = false, directory = false) {
  groupsCollapsed.value=false
  if (editing.value || !categories.canManage || !canStartChatNameEditing()) return
  if (parentKey && !categories.hierarchyReady) return
  editing.value = row ? { ...row } : { id: null, name: '', parentKey, conversation, directory }
  if (parentKey) expanded.value = new Set([...expanded.value, parentKey, nodes.value.find(item => item.id === parentKey)?.parentKey].filter(Boolean))
  error.value = ''; editKey.value++
  // 新建入口可能在长列表末尾，仅在打开时将整个编辑区（含操作按钮）带入视口。
  nextTick(() => {
    const scroll = panel.value?.querySelector('.chat-folder-tree__scroll')
    const editor = scroll?.querySelector('.chat-inline-name-editor')
    if (!scroll || !editor) return
    const bounds = scroll.getBoundingClientRect(), target = editor.getBoundingClientRect()
    if (target.bottom > bounds.bottom) scroll.scrollTop += target.bottom - bounds.bottom
    if (target.top < bounds.top) scroll.scrollTop += target.top - bounds.top
  })
}
function cancel() { if (!saving.value) { editing.value = null; error.value = '' } }
function clickRow(event,row) {
  // 操作按钮、未读提醒和拖动手柄有独立交互，不能再触发行展开。
  if(event.target.closest?.('button,input,textarea,a,[role="button"],.chat-folder-tree__grip'))return
  openChild(row)
}
function openChild(row) {
  if (row.isOlderDates || row.isMonthFolder) { toggle(row.id); return }
  if (row.isPersonal) {
    if (props.compact) {
      expanded.value = new Set([...expanded.value, row.id])
      persist()
    } else {
      toggle(row.id)
    }
    if (expanded.value.has(row.id)) {
      nextTick(() => {
        const list = Array.isArray(personalFolders.value) ? personalFolders.value[0] : personalFolders.value
        list?.selectFolder()
      })
    }
    return
  }
  if (!row.isConversation) {
    if (props.compact) {
      expanded.value = new Set([...expanded.value, row.id])
      persist()
    } else {
      toggle(row.id)
    }
    emit('select', row.id)
  }
  if (row.isConversation) emit('open-conversation', { key: `discussion:${row.id}`, projectId: row.id, projectType: 'discussion', title: row.name, subtitle: '群聊', deletionProtected:!!row.deletionProtected })
}
async function remove(row) {
  if (!categories.canManage || row.builtin || row.deletionProtected || editing.value || saving.value) return
  const label = row.isConversation ? '会话' : row.parentKey ? '分类' : '分组'
  try { await ElMessageBox.confirm(row.isConversation ? `删除“${row.name}”会话？删除后停止访问，历史消息保留。` : `删除“${row.name}”${label}？其中的会话和历史消息会保留。`, `删除${label}`, { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) } catch { return }
  saving.value = true
  try { await update(row, { active: false }); if (props.selected === row.id || children(row.id).some(child => child.id === props.selected)) emit('select', ''); emit('changed'); ElMessage.success(`${label}已删除，历史消息保留`); if (row.isConversation) window.dispatchEvent(new CustomEvent('chat-conversation-access-denied', { detail: { projectType: 'discussion', projectId: row.id } })) }
  catch (e) { ElMessage.error(e.message || '移除失败'); await refresh().catch(() => {}) }
  finally { saving.value = false }
}
async function save(name) {
  if (saving.value || !editing.value) return
  saving.value = true; error.value = ''
  try {
    const target = editing.value
    const row = target.id ? await update(target, { name }) : await create(name, target.parentKey, !!target.conversation, !!target.directory)
    editing.value = null; emit('changed'); emit('select', row.id)
    if (!target.id && row.isConversation) openChild(row)
  } catch (e) {
    error.value = e.message; await refresh().catch(() => {})
    const current = categories.items.find(row => row.id === editing.value?.id)
    if (current && editing.value) editing.value.revision = current.revision
  } finally { saving.value = false }
}
</script>
<style scoped>
.chat-folder-chips{flex:none;padding:6px 0 4px;border-bottom:1px solid #e6eaf0;background:#fff}
.chat-folder-chips__row{display:flex;gap:8px;padding:2px 10px;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.chat-folder-chips__row::-webkit-scrollbar{display:none}
.chat-folder-chips__row--sub{padding-top:6px}
.chat-folder-chips__chip{display:inline-flex;flex:none;align-items:center;gap:4px;height:30px;padding:0 12px;border:1px solid #dce3ed;border-radius:15px;background:#f7f8fa;color:#475569;font:inherit;font-size:13px;white-space:nowrap;cursor:pointer}
.chat-folder-chips__row--sub .chat-folder-chips__chip{height:26px;padding:0 10px;font-size:12px;background:#fff}
.chat-folder-chips__chip.is-active{border-color:var(--color-primary);background:var(--color-primary-soft);color:var(--color-primary-hover);font-weight:600}
.chat-folder-chips__chip small{min-width:16px;padding:0 5px;border-radius:8px;background:#e9eef5;color:#64748b;font-size:10px;line-height:16px;text-align:center}
.chat-folder-chips__name{display:inline-flex;align-items:center;gap:4px;color:inherit;font:inherit;background:none;border:0;cursor:pointer;height:100%;margin:0 -10px;padding:0 10px}
.chat-folder-chips__chip:has(.chat-folder-tree__mention){padding-right:5px}
.chat-folder-chips__chip .chat-folder-tree__mention{border:0;cursor:pointer;min-width:16px;padding:0 5px;border-radius:8px;background:#dc2626;color:#fff;font-size:10px;line-height:16px;text-align:center}
.chat-folder-chips__chip:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:1px}
</style>
<style scoped>
.chat-folder-tree__context-menu{display:flex;flex-direction:column;align-items:stretch;gap:6px}
.chat-folder-tree__context-menu .el-button{margin:0;justify-content:flex-start}
.chat-folder-tree{display:flex;flex-direction:column;position:relative;box-sizing:border-box;flex:0 1 auto;min-height:100px;max-height:60%;padding:8px 10px 10px;border-bottom:1px solid #e6eaf0;color:#475569;font-size:12px}
.chat-folder-tree__heading{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:6px}.chat-folder-tree__heading strong{font-weight:500}.chat-folder-tree__heading .el-button{font-size:11px}.chat-folder-tree__heading-actions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px}.chat-folder-tree__heading-actions .el-button{margin:0}
.chat-folder-tree__scroll{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain}.chat-folder-tree__row{display:flex;align-items:center;gap:3px;min-height:30px;border-radius:5px}.chat-folder-tree__row.is-active{background:var(--color-primary-soft);color:var(--color-primary-hover)}
.chat-folder-tree__resize{position:absolute;bottom:0;left:0;right:0;height:9px;cursor:row-resize;touch-action:none}.chat-folder-tree__resize:after{content:'';display:block;width:36px;height:3px;border-radius:3px;background:#cbd5e1;margin:3px auto}.chat-folder-tree__resize:hover:after,.chat-folder-tree__resize:focus:after{background:var(--el-color-primary)}.chat-folder-tree__grip{cursor:grab;opacity:0;color:#94a3b8}.chat-folder-tree__row:hover .chat-folder-tree__grip{opacity:1}
.chat-folder-tree button{font:inherit;color:inherit;cursor:pointer}.chat-folder-tree__all,.chat-folder-tree__toggle,.chat-folder-tree__name{border:0;background:transparent}.chat-folder-tree__all{padding:6px 8px}.chat-folder-tree__all[aria-pressed="true"]{color:var(--color-primary-hover);font-weight:600}.chat-folder-tree__toggle{display:flex;align-items:center;justify-content:center;flex:none;width:20px;padding:5px 0}.chat-folder-tree__name{display:flex;align-items:center;gap:6px;flex:1;min-width:0;padding:6px 2px;text-align:left}.chat-folder-tree__name span{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.chat-folder-tree__row>.el-button{flex:none;margin:0;padding:4px}.chat-folder-tree__children{padding-left:28px}.chat-folder-tree__hint{display:block;margin:4px 0;color:#94a3b8;font-size:11px}.chat-folder-tree__mention{color:#dc2626}.chat-folder-tree button:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:-2px}
.chat-folder-tree__name>span{flex:1}.chat-folder-tree__count{flex:none;min-width:20px;box-sizing:border-box;padding:1px 6px;border-radius:7px;background:#e9eef5;color:#64748b;text-align:center;font-size:10px;font-variant-numeric:tabular-nums}.chat-folder-tree__row.is-active .chat-folder-tree__count{background:#dbe6f7;color:#4267a5}.chat-folder-tree__children{margin-left:10px;padding-left:19px;border-left:1px solid #dde4ed}
.chat-folder-tree__mention{flex:none;min-width:18px;padding:1px 5px;border-radius:10px;background:#dc2626;color:white;text-align:center;font-size:11px;line-height:16px}
.chat-folder-tree__all-tools{display:flex;align-items:center;justify-content:space-between;gap:8px}.chat-folder-tree__all-tools>.el-button{font-size:11px}.chat-folder-tree__collapse-all.el-button{flex:none;width:32px;min-height:32px;padding:6px;color:#334155}.chat-folder-tree__collapse-all svg{display:block;flex:none}
</style>

<style scoped>
.chat-folder-tree{flex-shrink:0;max-height:60%;overflow:hidden}.chat-folder-tree__scroll{scrollbar-gutter:stable;overflow-anchor:none}.chat-folder-tree__branch{margin-bottom:5px}.chat-folder-tree__branch>.chat-folder-tree__row{background:var(--folder-tint);font-weight:600}.chat-folder-tree__row{min-height:34px;border-left:3px solid transparent}.chat-folder-tree__row.is-active{border-left-color:var(--el-color-primary);font-weight:600}.chat-folder-tree__children{padding-left:16px;margin-left:10px}.chat-folder-tree__toggle{width:24px}.chat-folder-tree__grip{flex:none}
</style>

<style scoped>
/* 深蓝灰商务中性分组树：左侧 3px 语义色条区分模块，所有一级/子级计数泡泡统一右对齐，行尾操作悬停浮层显示不占宽度。 */
.chat-folder-tree{padding:8px 10px 10px;min-height:92px;border-color:var(--chat-sidebar-border,#e2e8f0)}
.chat-folder-tree__heading{min-height:24px;margin-bottom:6px;color:#64748b}
.chat-folder-tree__heading strong{font-size:11.5px;font-weight:600;letter-spacing:.04em}
.chat-folder-tree__heading-actions{display:flex;align-items:center;gap:2px}
.chat-folder-tree__head-btn{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;padding:0;border:1px solid transparent;border-radius:6px;background:transparent;color:#64748b;cursor:pointer;transition:background-color .14s ease,border-color .14s ease,color .14s ease}
.chat-folder-tree__head-btn:hover:not(:disabled){background:#e7eef6;border-color:#d5e0ee;color:#1e293b}
.chat-folder-tree__head-btn:disabled{opacity:.45;cursor:not-allowed}
.chat-folder-tree__head-btn .el-icon{font-size:14px}
.chat-folder-tree__all{display:block;width:100%;margin-bottom:4px;padding:5px 8px;border-radius:6px;text-align:left;color:#64748b;transition:background-color .14s ease,color .14s ease}
.chat-folder-tree__all:hover{background:#eef2f7;color:#1e293b}
.chat-folder-tree__all[aria-pressed="true"]{background:#e7eef6;color:#1e293b;font-weight:600}
.chat-folder-tree__branch{margin-bottom:3px}
.chat-folder-tree__row{position:relative;overflow:hidden;min-height:31px;border-radius:6px;border-left:3px solid transparent;background:transparent;box-shadow:none;transition:background-color .14s ease,border-color .14s ease;color:#475569}
.chat-folder-tree__branch>.chat-folder-tree__row{background:#fff;border:1px solid #e9eef5;border-left:3px solid var(--folder-tint,#64748b);font-weight:500}
.chat-folder-tree__children{margin:3px 0 2px 12px;padding-left:10px;border-left:1px solid #dce4ee}
.chat-folder-tree__children .chat-folder-tree__row{min-height:28px;margin-bottom:2px;background:transparent;border:1px solid transparent;border-left:2px solid transparent;font-weight:400}
.chat-folder-tree__children .chat-folder-tree__row.is-subgroup{font-weight:500;color:#334155}
.chat-folder-tree__row.drop-before{box-shadow:inset 0 2px var(--color-primary)}
.chat-folder-tree__row.drop-after{box-shadow:inset 0 -2px var(--color-primary)}
.chat-folder-tree__children .chat-folder-tree__row.is-nested{margin-left:14px;padding-left:4px}
.chat-folder-tree__children .chat-folder-tree__row.is-archived{opacity:.78}
.chat-folder-tree__archive-toggle{display:flex;align-items:center;gap:5px;width:100%;margin:4px 0 2px;padding:4px 6px;border:0;border-radius:6px;background:transparent;color:#64748b;font-size:11.5px;cursor:pointer;text-align:left;transition:background-color .12s ease,color .12s ease}
.chat-folder-tree__archive-toggle:hover{background:#eef3f8;color:#334155}
.chat-folder-tree__archive-toggle .el-icon{font-size:12px}
.chat-folder-tree__children .chat-folder-tree__row.is-stripe{background:transparent}
.chat-folder-tree__row:not(.is-active):hover,.chat-folder-tree__row:not(.is-active):has(:focus-visible){background:#eef3f8;border-color:#d8e2ee}
.chat-folder-tree__branch>.chat-folder-tree__row:not(.is-active):hover,.chat-folder-tree__branch>.chat-folder-tree__row:not(.is-active):has(:focus-visible){border-left-color:var(--folder-tint,#64748b)}
.chat-folder-tree__branch .chat-folder-tree__row.is-active{background:#e7eef6;border-color:#c6d4e5;border-left-color:var(--folder-tint,#334155);color:#1e293b;font-weight:600}
.chat-folder-tree__row.is-locate-flash{animation:chat-folder-locate-flash 1.6s ease}
@keyframes chat-folder-locate-flash{0%{box-shadow:0 0 0 2px rgba(51,65,85,.38);background:#dbeafe}35%{box-shadow:0 0 0 2px rgba(51,65,85,.28);background:#e0ecff}100%{box-shadow:0 0 0 0 rgba(51,65,85,0)}}
.chat-folder-tree__grip{width:10px;font-size:11px;margin-left:-2px;text-align:center}
.chat-folder-tree__name{padding:5px 8px 5px 2px;gap:6px}
.chat-folder-tree__name>.chat-folder-tree__label{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chat-folder-tree__badges{padding-right:8px;display:inline-flex;align-items:center;justify-content:flex-end;gap:4px;flex:none;margin-left:auto;overflow:visible}
.chat-folder-tree__count,.chat-folder-tree__row.is-active .chat-folder-tree__count{display:inline-flex;align-items:center;justify-content:center;min-width:26px;height:18px;padding:0 6px;border-radius:9px;background:#f1f5f9;color:#475569;border:1px solid #e2e8f0;font-size:10.5px;line-height:1;font-variant-numeric:tabular-nums}
.chat-folder-tree__row.is-active .chat-folder-tree__count{background:#fff;color:#1e293b;border-color:#cbd5e1}
.chat-folder-tree button.chat-folder-tree__mention{border:0;font-weight:600;display:inline-flex;align-items:center;justify-content:center;min-width:18px;height:18px;padding:0 5px;border-radius:9px;background:#dc2626;color:#fff;font-size:10.5px;line-height:1}
.chat-folder-tree__row-actions{position:absolute;top:0;bottom:0;right:0;display:inline-flex;align-items:center;gap:2px;padding:0 5px 0 18px;background:linear-gradient(90deg,transparent 0%,#eef3f8 16px,#eef3f8 100%);opacity:0;pointer-events:none;transition:opacity .12s ease}
.chat-folder-tree__row-actions:empty{display:none}
.chat-folder-tree__row.is-active .chat-folder-tree__row-actions{background:linear-gradient(90deg,transparent 0%,#e7eef6 16px,#e7eef6 100%)}
.chat-folder-tree__row:hover .chat-folder-tree__row-actions,.chat-folder-tree__row:has(:focus-visible) .chat-folder-tree__row-actions{opacity:1;pointer-events:auto}
.chat-folder-tree__act-btn{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;margin:0;padding:0;border:0;border-radius:4px;background:transparent;color:#64748b;font-size:13px;line-height:1;cursor:pointer;transition:background-color .12s ease,color .12s ease}
.chat-folder-tree__act-btn:hover:not(:disabled){background:#dbe5f1;color:#1e293b}
.chat-folder-tree__act-btn.is-danger:hover:not(:disabled){background:#fee2e2;color:#dc2626}
.chat-folder-tree__act-btn:disabled{opacity:.4;cursor:not-allowed}
.chat-folder-tree__scroll{scrollbar-width:thin;scrollbar-color:#cbd5e1 transparent}
/* 管理按钮在红点左侧展开，鼠标移入时红点位置不变。 */
.chat-folder-tree__row:has(.chat-folder-tree__mention) .chat-folder-tree__badges{order:1}
.chat-folder-tree__row:has(.chat-folder-tree__mention) .chat-folder-tree__row-actions{position:static;flex:none;padding:0 4px;background:none}
@media (hover:hover){
 .chat-folder-tree__row:has(.chat-folder-tree__mention):not(:hover):not(:focus-within) .chat-folder-tree__row-actions{width:0;overflow:hidden;padding:0}
}
@media (hover: none){.chat-folder-tree__row-actions{position:static;padding:0 4px 0 0;background:none!important;opacity:1;pointer-events:auto}}
</style>
<style scoped>.chat-folder-tree__all-toggle{display:flex;align-items:center;gap:8px;flex:1;min-width:0;min-height:32px;text-align:left}.chat-folder-tree__all-chevron{flex:none;font-size:12px;color:#111827;transform:rotate(-90deg)}.chat-folder-tree__all-chevron.is-collapsed{transform:rotate(90deg)}</style>

<style scoped>.chat-folder-tree__root-count{display:flex;align-items:center;gap:4px;border:0;background:transparent;padding:0 2px}.chat-folder-tree__older{display:flex;align-items:center;gap:8px;width:100%;padding:8px 6px;text-align:left;background:transparent;border:0;color:#64748b}.chat-folder-tree__day-options,.chat-folder-tree__visibility-options{display:flex;flex-direction:column;align-items:flex-start;margin:10px 0}.chat-folder-tree__visibility-options{max-height:min(400px,calc(100vh - 180px));overflow-y:auto}.chat-folder-tree__visibility-options .el-checkbox,.chat-folder-tree__day-options .el-radio{margin-right:0}</style>
<style>.chat-folder-preferences-popper{max-width:calc(100vw - 32px);box-sizing:border-box}.chat-folder-preferences-popper p{font-size:12px;color:#64748b;line-height:1.6}</style>

<style scoped>.chat-folder-tree__settings-content{max-height:min(560px,calc(100vh - 120px));overflow-y:auto}.chat-folder-tree__settings-content .chat-folder-tree__visibility-options{max-height:180px}.chat-folder-tree__date-settings{border-top:1px solid #e2e8f0;margin-top:12px;padding-top:12px}.chat-folder-tree__date-setting{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:8px;flex-wrap:wrap}.chat-folder-tree__date-setting .el-radio{margin-right:12px}.chat-folder-tree__date-setting .el-radio:last-child{margin-right:0}</style>

<style scoped>.chat-folder-tree__month{display:flex;align-items:center;gap:8px;width:100%;border:0;background:transparent;padding:8px 4px;text-align:left;border-radius:5px}.chat-folder-tree__month:hover{background:#edf1f7}.chat-folder-tree__month>span{flex:1}</style>

<style scoped>.chat-folder-tree__all-recent{border:0;padding:0;background:transparent;color:inherit;font:inherit;font-size:11.5px;font-weight:600;letter-spacing:.04em;cursor:pointer;text-align:left}.chat-folder-tree__all-recent:hover{text-decoration:underline;text-underline-offset:3px}.chat-folder-tree__all-recent:focus-visible{outline:2px solid #64748b;outline-offset:3px;border-radius:2px}</style>
