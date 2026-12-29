<template>
  <div class="discussion-mention-input">
    <div class="discussion-compose-tools">
      <el-button text size="small" aria-label="提及讨论人员" title="提及用户" :disabled="disabled" @click="insert">@</el-button>
      <ChatEmojiPicker :input="field" :draft="textValue" :disabled="disabled || imageUploading || uploading" />
      <el-upload v-if="!financeThread" :auto-upload="false" :show-file-list="false" multiple accept="image/jpeg,image/png,image/gif,image/webp" :disabled="disabled || uploading" :on-change="chooseFile"><el-button text size="small" :icon="Picture" aria-label="发送图片" title="发送图片" :disabled="disabled || uploading" /></el-upload>
      <el-upload v-if="!financeThread" :auto-upload="false" :show-file-list="false" multiple :disabled="disabled || uploading" :on-change="chooseFile"><el-button text size="small" :icon="Paperclip" aria-label="发送文件" title="发送文件" :disabled="disabled || uploading" /></el-upload>
      <ChatFormattingToolbar v-if="!financeThread" :model-value="contentJson" :text="modelValue" :input="field" :disabled="disabled" @update:model-value="emit('update:contentJson',$event)" />
      <span v-if="uploading">附件上传中…</span>
    </div>
    <DiscussionFileReferences v-if="!financeThread" :text="modelValue" :room-id="roomId" removable @remove="removeFile" />
    <el-input ref="field" chat-emojis :model-value="textValue" type="textarea" :rows="3" resize="none" :hide-screenshot-tools="!financeThread" :screenshot-limit="9 - fileCount" :maxlength="financeThread ? 2000 : 10000" :placeholder="financeThread ? '输入子会话消息，@ 提及参与人' : '输入讨论消息，@ 提及人员、部门或所有人'" :disabled="disabled" @update:model-value="updateText" @uploading-change="value => { imageUploading = value; emit('uploading-change', value || uploading) }" @input="changed" @click="changed" @keydown="keydown" @compositionstart="composing=true;open=false" @compositionend="composing=false;changed()" @blur="open=false" />
    <SelectedMentionStatus :people="chosen" :active="!disabled" />
    <div v-if="open" class="discussion-mention-menu" :class="{'is-thread':financeThread}" role="listbox" aria-multiselectable="true" aria-label="选择讨论提及人员" @mousedown.prevent>
      <p>@所有人仅提醒{{ financeThread ? '当前子会话参与人' : '当前会话成员' }}</p>
      <DepartmentMentionSelection :pending="departmentPicker.pending" @confirm="departmentPicker.confirm()" />
      <template v-for="(person,index) in candidates" :key="person.id">
        <DepartmentMentionToggle v-if="index === departmentIndex" :expanded="departmentsExpanded" @toggle="toggleDepartments" />
        <div v-if="index !== departmentIndex && (!index || (person.mentionSection || !!person.outside) !== (candidates[index-1].mentionSection || !!candidates[index-1].outside))" class="discussion-mention-section" :class="{'is-outside':person.outside}">{{ person.mentionSection || (person.outside ? '群外人员 · 发送后邀请入群' : '本群成员') }}</div>
        <button type="button" role="option" :aria-selected="person.departmentGroup ? departmentPicker.pending.has(person.id) : index===selected" :class="{'is-active':index===selected}" @mouseenter="selected=index" @click="departmentPicker.select(person)">
          <span v-if="person.departmentGroup" aria-hidden="true">{{departmentPicker.pending.has(person.id) ? '☑' : '☐'}}</span>
          <span class="discussion-mention-name">{{ person.name }}<small v-if="person.outside">发送后邀请入群</small></span>
          <small v-if="person.departmentGroup">本会话 {{person.count}} 人</small><small v-if="person.all">当前会话所有人</small>
          <ChatDesktopPresence v-if="!person.all && !person.managerGroup && !person.departmentGroup" :online="presence[person.id]"
            :work-status="workStatuses[person.id]" :loading="presenceLoading" />
        </button>
      </template>
      <button v-if="users.some(person=>person.outside) && !query.trim()" type="button" class="discussion-mention-expand" @click="showExternal=!showExternal;selected=0">{{ showExternal ? '仅显示本群成员' : '显示群外人员' }}</button>
      <small v-if="!candidates.length">没有匹配的人员</small>
    </div>
  </div>
</template>
<script setup>
import { useDepartmentMentions, useDepartmentPicker } from '@/composables/useDepartmentMentions'
import DepartmentMentionSelection from './DepartmentMentionSelection.vue'
import DepartmentMentionToggle from '@/components/chat/DepartmentMentionToggle.vue'
import {computed,nextTick,ref,watch} from 'vue'
import { Picture, Paperclip } from '@element-plus/icons-vue'
import api from '@/api'
import ChatFormattingToolbar from './ChatFormattingToolbar.vue'
import ChatEmojiPicker from './ChatEmojiPicker.vue'
import DiscussionFileReferences from './DiscussionFileReferences.vue'
import {chatFileSupported} from '@/utils/chatFileTypes'
import {isEditorImage} from '@/utils/editorAttachmentFiles'
import {ElMessage} from 'element-plus'
import SelectedMentionStatus from './SelectedMentionStatus.vue'
import ChatDesktopPresence from './ChatDesktopPresence.vue'
import {useDesktopPresence} from '@/composables/useDesktopPresence'
import {editScreenshotText,screenshotEditorText} from '@/utils/screenshotReferences'
import {mentionAudience} from '@/utils/mentionAudience'
import { hasSelectedMention, mentionSelection, mentionTriggerAt } from '@/utils/chatMentionInput'
const props=defineProps({financeThread:Boolean,modelValue:{type:String,default:''},users:{type:Array,default:()=>[]},disabled:Boolean,roomId:String,contentJson:Object,selectedUsers:{type:Array,default:()=>[]}})
const emit=defineEmits(['update:modelValue','update:contentJson','selection','send','uploading-change','mention-open'])
const field=ref(),open=ref(false),query=ref(''),selected=ref(0),composing=ref(false),chosen=ref([...props.selectedUsers])
const uploading=ref(false), imageUploading=ref(false)
const filePattern=/\[附件\]\(discussion-file:\/\/[0-9a-f-]{36}\)/gi
const fileCount=computed(()=>props.modelValue.match(filePattern)?.length || 0)
const textValue=computed(()=>props.financeThread ? props.modelValue : props.modelValue.replace(/(?:\n)?\[附件\]\(discussion-file:\/\/[0-9a-f-]{36}\)/gi,''))
function updateText(value){if(props.financeThread)return emit('update:modelValue',value);const files=props.modelValue.match(filePattern)||[];emit('update:modelValue',[value,...files].filter(Boolean).join('\n'))}
let uploadChain=Promise.resolve(), pendingUploads=0
function chooseFile(item,files){files.splice(0);if(props.disabled)return;const file=item.raw;if(!chatFileSupported(file.name))return ElMessage.warning('附件名称无效或为高风险文件，无法发送');if(isEditorImage(file))return field.value?.addScreenshots([file]);const room=props.roomId;pendingUploads++;uploading.value=true;emit('uploading-change',true);uploadChain=uploadChain.then(async()=>{
  if(room!==props.roomId)return
  if(!file.size || file.size>20*1024*1024)throw new Error('文件不能为空，图片最多20MB，其他文件最多20MB')
  const {screenshotIds}=await import('@/utils/screenshotReferences')
  if(screenshotIds(props.modelValue).length+(props.modelValue.match(/discussion-file:\/\//g)||[]).length>=9)throw new Error('每条消息最多9个附件')
  const data=new FormData();data.append('file',file)
  const saved=await api.post(`/chat/discussions/${room}/files`,data,{timeout:60000,headers:{'Content-Type':'multipart/form-data'}})
  const token=`[附件](discussion-file://${saved.id})`
  if(room===props.roomId){emit('update:modelValue',[props.modelValue,token].filter(Boolean).join('\n'));await nextTick()}
}).catch(error=>ElMessage.error(error.response?.data?.detail||error.message||'附件上传失败')).finally(()=>{pendingUploads--;uploading.value=pendingUploads>0;emit('uploading-change',uploading.value || imageUploading.value)});return uploadChain}
async function addFiles(files){const room=props.roomId;for(const file of files){if(props.disabled||room!==props.roomId)break;await chooseFile({raw:file},[])}}
function removeFile(id){emit('update:modelValue',props.modelValue.replace(`[附件](discussion-file://${id})`,'').trimEnd())}
const showExternal=ref(false)
watch(open, value=>{if(!value)showExternal.value=false})
const current=localStorage.getItem('user_id')||''
let trigger=-1
const managerGroup = {id:'__managers__',name:'所有项目经理+客户经理',managerGroup:true}
const allCandidates=computed(()=>[...(managerGroup.name.includes(query.value) ? [managerGroup] : []), ...mentionAudience(props.users.filter(person=>!person.outside),props.users.filter(person=>person.outside),{query:query.value,expanded:showExternal.value,currentUserId:current})])
const { visible: candidates, expanded: departmentsExpanded, toggleIndex: departmentIndex, toggle: toggleDepartments } = useDepartmentMentions(allCandidates, open, query, selected)
const {statuses:presence,workStatuses,loading:presenceLoading}=useDesktopPresence(computed(()=>candidates.value.filter(person=>!person.all&&!person.managerGroup&&!person.departmentGroup).map(person=>person.id)),open)
watch([()=>props.selectedUsers,()=>props.modelValue],([selectedUsers,value])=>{
  // 文本与外部选人状态同一轮更新；保留本控件刚选中的人员，避免互相覆盖。
  const people=[...new Map([...selectedUsers,...chosen.value].map(person=>[person.id,person])).values()]
  const valid=value?people.filter(person=>hasSelectedMention(value,person.name)):[]
  chosen.value=valid
  if(valid.length===selectedUsers.length&&valid.every((person,index)=>person.id===selectedUsers[index].id&&person.name===selectedUsers[index].name&&!!person.all===!!selectedUsers[index].all&&!!person.managerGroup===!!selectedUsers[index].managerGroup))return
  emit('selection',{...mentionSelection(valid),selectedUsers:valid})
},{flush:'post'})
async function changed() {
  if (composing.value) return
  await nextTick()
  const input = field.value?.textarea
  if (!input) return
  const match = mentionTriggerAt(input.value, input.selectionStart)
  if (!match || input.selectionStart !== input.selectionEnd) { open.value = false; return }
  trigger = match.start
  query.value = match.query
  selected.value = 0
  if (!open.value) emit('mention-open')
  open.value = true
}
const departmentPicker=useDepartmentPicker(open,choose)
async function choose(rows){
  if(trigger<0)return
  const people=new Map(chosen.value.map(person=>[person.id,person]))
  for(const person of rows)people.set(person.id,person)
  const selectedUsers=[...people.values()]
  const selection=mentionSelection(selectedUsers)
  if(selection.mentionedUserIds.length>20)return ElMessage.warning('每条消息最多提及20人')
  if(selection.mentionDepartments?.length>100)return ElMessage.warning('每条消息最多提及100个部门')
  const input=field.value.textarea
  const token=rows.map(person=>'@'+person.name+' ').join('')
  const end=trigger+token.length
  const value=editScreenshotText(textValue.value,trigger,input.selectionStart,token,true)
  if(value.length>(props.financeThread?2000:10000))return ElMessage.warning('消息内容过长，请减少提及或缩短正文')
  chosen.value=selectedUsers
  updateText(value)
  // 候选名可能与已输入的文字相同，此时正文 watcher 不会触发。
  emit('selection',{...selection,selectedUsers})
  open.value=false
  await nextTick()
  field.value.focus()
  input.setSelectionRange(end,end)
}
async function insert(){const input=field.value?.textarea;const visible=input?.value??screenshotEditorText(textValue.value,true),start=input?.selectionStart??visible.length,end=input?.selectionEnd??start;const token=(start&&!/\s$/.test(visible.slice(0,start))?' ':'')+'@';updateText(editScreenshotText(textValue.value,start,end,token,true));await nextTick();field.value?.focus();input?.setSelectionRange(start+token.length,start+token.length);changed()}
function keydown(event){if((uploading.value || imageUploading.value) && event.key==='Enter' && !event.shiftKey){event.preventDefault();return;}if(event.isComposing||composing.value||event.keyCode===229)return;if(open.value){if(event.key==='Escape'){event.preventDefault();event.stopPropagation();open.value=false;return}if(['ArrowDown','ArrowUp'].includes(event.key)){event.preventDefault();selected.value=(selected.value+(event.key==='ArrowDown'?1:-1)+candidates.value.length)%Math.max(1,candidates.value.length);return}if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();departmentPicker.confirm(candidates.value[selected.value]);return}}if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();emit('send')}}
defineExpose({focus:()=>field.value?.focus(),addFiles})
</script>
<style scoped>.discussion-compose-tools{flex-wrap:wrap}</style>
<style scoped>
.discussion-mention-input{position:relative}
.discussion-compose-tools{display:flex;align-items:center;gap:4px;margin-bottom:6px;padding-bottom:4px;border-bottom:1px solid #f1f5f9}
.discussion-compose-tools :deep(.el-button){margin:0;width:28px;height:28px;padding:0;border-radius:6px;color:#475569;font-size:14px}
.discussion-compose-tools :deep(.el-button:hover){background:#eef2f7;color:#1e293b}
.discussion-compose-tools :deep(.el-icon){font-size:15px}
.discussion-compose-tools>span{font-size:12px;color:#64748b}
.discussion-mention-menu{position:absolute;bottom:100%;left:0;width:min(390px,100%);max-height:280px;overflow:auto;z-index:5;padding:6px;border:1px solid #dce4ee;border-radius:10px;box-shadow:0 8px 24px rgba(15,23,42,.14);background:#fff;box-sizing:border-box}
.discussion-mention-menu.is-thread{max-height:min(270px,40vh);z-index:15}.discussion-mention-menu.is-thread>button{flex-wrap:wrap}.discussion-mention-menu.is-thread .chat-presence{flex:1 1 100%}
.discussion-mention-menu p{font-size:11px;color:#64748b;margin:5px}
.discussion-mention-menu>button{display:flex;align-items:center;gap:10px;width:100%;border:0;border-radius:6px;background:#fff;color:#334155;padding:8px;text-align:left;cursor:pointer}
.discussion-mention-menu button.is-active{background:#eef3f9;color:#1e293b}
.discussion-mention-menu small{font-size:10px;color:#64748b}
.discussion-mention-name{flex:1;min-width:0;overflow-wrap:anywhere}
.discussion-mention-name small{display:block}
.discussion-mention-menu .chat-presence{flex:0 1 72%;min-width:0}
.discussion-mention-menu :deep(.chat-work-presence){white-space:normal;overflow-wrap:anywhere}
.discussion-mention-section{padding:5px 8px;border-radius:4px;font-size:11px;font-weight:600;background:#f1f5f9;color:#475569}
.discussion-mention-section.is-outside{background:#fff7ed;color:#9a3412}
.discussion-mention-menu .discussion-mention-expand{justify-content:center;color:var(--el-color-primary);font-size:12px;border-top:1px solid #e2e8f0;margin-top:4px;padding-top:8px}
</style>
