<template>
  <el-config-provider :z-index="overlayZ">
  <aside v-if="opened.length||standalone||unreadTotal" class="finance-thread" :class="{'pane-collapsed':paneCollapsed}"
    :style="{flexBasis:standalone?'100%':paneCollapsed?'36px':width + '%'}" aria-label="进账子会话" @keydown.esc.stop="!paneCollapsed && close(selected||opened[0]?.id)"
    @pointerdown.capture="raiseOverlay" @focusin.capture="raiseOverlay">
    <div v-if="!standalone&&!paneCollapsed" class="thread-resizer" role="separator" aria-orientation="vertical" tabindex="0" aria-label="调整子会话宽度"
      :aria-valuenow="Math.round(width)" aria-valuemin="15" aria-valuemax="85" title="拖动调整宽度，双击恢复默认宽度"
      @pointerdown.prevent.stop="beginResize" @pointermove="resize" @dblclick="resetWidth"
      @keydown.left.prevent="setWidth(width+2)" @keydown.right.prevent="setWidth(width-2)" @keydown.home.prevent="resetWidth" />
    <div class="thread-tools" :class="{'standalone-tools':standalone,'collapsed-rail':paneCollapsed&&!standalone,'compact-tools':headerCompact&&!paneCollapsed}">
      <button v-if="unreadTotal" type="button" class="thread-badge" :aria-label="unreadTotal+' 条子会话未读提及，点击定位'"
        title="定位到未读的子会话提及" @click="jumpUnread()">{{unreadTotal}}</button>
      <el-button v-if="standalone&&!paneCollapsed" size="small" @click="emit('open-group')">打开内部财务群</el-button>
      <template v-else-if="!paneCollapsed">
        <b class="thread-heading">进账子会话</b>
        <span v-if="headerCompact" class="current-payer" :title="current.payer">{{current.payer}}</span>
        <button v-if="current" type="button" class="pane-toggle header-toggle" :aria-expanded="!headerCompact"
          :title="headerCompact?'展开子会话列表和核对信息':'收起子会话列表和核对信息'"
          :aria-label="headerCompact?'展开子会话列表和核对信息':'收起子会话列表和核对信息'"
          @click="headerCollapsed=!headerCollapsed">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
            <path d="M3 10 L8 5 L13 10"/>
          </svg>
        </button>
        <el-button link size="small" @click="resetWidth">默认宽</el-button>
      </template>
      <button type="button" class="pane-toggle" :aria-expanded="!paneCollapsed"
        :title="paneCollapsed?'展开整个子会话窗口':'折叠整个子会话窗口'" @click="paneCollapsed=!paneCollapsed">
        {{paneCollapsed ? '展开子会话（'+opened.length+'）' : '折叠'}}
      </button>
    </div>
    <div v-show="!paneCollapsed" class="pane-content">
    <div v-if="standalone&&!opened.length" role="status">
      {{standaloneError||'正在打开子会话…'}}
      <el-button v-if="standaloneError" link @click="enqueue(target)">重试</el-button>
    </div>
    <nav v-show="!headerCompact" ref="tabs" aria-label="已打开的子会话">
      <div v-for="t in opened" :key="t.id" class="thread-tab" :class="{active:selected===t.id}" :data-thread="t.id">
        <button type="button" class="switch" :title="threadTooltip(t)" :aria-expanded="selected===t.id" @click="toggle(t)">
          <span class="payer">{{selected===t.id?'▾':'▸'}} {{t.payer}}</span>
          <span class="meta">{{threadMeta(t)}}</span>
          <span class="thread-labels">
            <span class="thread-state" role="status" :class="{confirmed:threadStatus(t)==='人工已核对'}">{{threadStatus(t)}}</span>
          </span>
        </button>
        <button v-if="unreadCount(t)" type="button" class="thread-badge" :aria-label="t.payer+' '+unreadCount(t)+' 条未读提及，点击定位'"
          title="定位到本子会话未读提及" @click="jumpUnread(t)">{{unreadCount(t)}}</button>
        <el-popover trigger="click" placement="bottom-end" :width="190" popper-class="thread-more-popper"
          :persistent="false" @hide="hideParticipants(t)">
          <template #reference><button type="button" class="more" :aria-label="t.payer+' 更多操作'" title="更多操作">•••</button></template>
          <ChatParticipantsPopover :model-value="inviteIds" :members="participants(t)" :invitable-users="invitees"
            :current-user-id="me" :z-index="overlayZ+2" :loading="loadingInvitees" :inviting="inviting"
            @update:model-value="selectInvitees" @show="showParticipants(t)" @hide="hideParticipants(t)" @invite="invite(t)">
            <template #reference>
              <el-button link :icon="User" @click="raiseOverlay">参与人（{{t.participants?.length ?? participants(t).length}}）</el-button>
            </template>
            <template #members="{people:visible}">
              <div class="thread-people">
                <div v-for="person in visible" :key="person.id">
                  <b>{{person.name}} {{person.id===t.sender?'（发起人）':''}}</b>
                  <ChatDesktopPresence :online="statuses[person.id]" :work-status="workStatuses[person.id]" :loading="loading"/>
                </div>
              </div>
            </template>
            <template #invite-hint>
              <p>限客户部、销售部和行政与财务部在职人员。邀请并通知，不转交核对责任。未入群人员将加入内部财务群，可查看群历史消息和完整流水截图。</p>
            </template>
          </ChatParticipantsPopover>
        </el-popover>
        <button v-if="!standalone" type="button" class="close" :aria-label="'关闭子会话 '+t.payer" @click="close(t.id)">×</button>
      </div>
    </nav>
    <template v-if="current">
      <header v-show="!headerCompact">
        <div class="thread-source" :title="sourceSummary">
          <span class="thread-source-summary">{{ sourceSummary }}</span>
          <el-popover title="流水截图（只读）" :key="current.client_id" trigger="click" placement="bottom" :width="540" :popper-style="{maxWidth:'calc(100vw - 32px)'}" @show="loadSource(current)">
            <template #reference>
              <el-button link type="primary" :title="sourceAction" :aria-label="sourceAction"><span class="source-label">查看流水截图（只读）</span><span class="source-short">流水截图</span><span v-if="current.transaction_no" class="source-number"> · 第{{ current.transaction_no }}笔</span></el-button>
            </template>
            <div v-if="source?.ref===current.client_id">
              <div v-if="source.error">{{source.error}}</div>
              <template v-else>
                <b>{{source.transaction_no?'第'+source.transaction_no+'笔':'笔次待核实'}}</b>
                <ScreenshotText :text="source.screenshot"/>
              </template>
            </div>
            <span v-else>正在读取截图…</span>
          </el-popover>
        </div>
        <details class="thread-review" :key="current.client_id">
          <summary>结算单元 / 核对结果</summary>
          <div v-if="!review">{{current.status}}</div>
          <IncomingResult v-if="review" open :row="displayRow(review)" :status="review.match_status" :kind="review.review_kind"
            :on-candidate="review.can_match?pickCandidate:undefined"/>
          <div v-else-if="reviewError">{{reviewError}} <el-button link @click="loadReview">重试</el-button></div>
          <div v-else>正在读取核对结果…</div>
          <div v-if="current.final"><b>{{current.final.actor}} 已填写</b></div>
          <small v-else>沟通后，由最终负责人在自己的核对列表中填写。</small>
        </details>
      </header>
      <component v-if="matcherComponent&&review?.can_match" :is="matcherComponent" ref="matcher"
        assigned :thread-admin="!review.manager_id" :assigned-rows="[review]" :entries="[]" :keys="[]"
        :accounts="{[review.account]:{name:review.bank}}" @saved="loadReview" @refresh="loadReview"/>
      <div ref="log" class="messages" :key="'log:'+current.client_id" @scroll.passive="scheduleRead">
        <article v-for="m in current.messages" :key="m.id" :data-message="m.id" :class="{highlight:m.id===highlight}">
          <small>{{m.author}} · {{formatBusinessDateTime(m.at)}}</small>
          <button class="pane-toggle" type="button" aria-label="子会话消息操作" title="更多操作" @click="threadMenu.open($event,m)">•••</button>
          <blockquote v-if="m.reply_to" @click="focus(current,m.reply_to)">{{quoteLabel(m.reply_to)}}</blockquote>
          <div class="bubble"><b v-if="m.mentioned" class="mention">@我 </b>
            <ChatFormattedText v-if="m.discussion" :message="m" :user-id="me" kind="discussion" />
            <!-- 子会话回复属于流水业务记录，使用接口返回的截图授权，不能把回复 UUID 当成项目消息 ID。 -->
            <ScreenshotText v-else :text="m.text" chat-stickers />
          </div>
          <ChatMessageActions :message="m" :current-user-id="me" :acknowledging="ackPending.has(m.id)"
            @reply="quote" @acknowledge="acknowledge" @references="id=>focus(current,id)" />
        </article>
      </div>
      <ChatMessageContextMenu ref="threadMenu" project-type="discussion" :project-id="room" :thread-ref="current.client_id"
        :active="active&&!paneCollapsed" :messages="current.messages" :current-user-id="me" :can-progress="false" :handlers="{reply:quote}"/>
      <footer :key="'composer:'+current.client_id">
        <div v-if="draft.replyTo" class="quote-preview"><span>{{quoteLabel(draft.replyTo)}}</span>
          <button type="button" aria-label="取消引用" :disabled="sending.has(current.id)" @click="cancelQuote">×</button>
        </div>
        <DiscussionMentionInput ref="editor" :key="current.client_id" finance-thread :room-id="room" :model-value="draft.text"
          :users="participants(current)" :selected-users="draft.users" :disabled="switching || sending.has(current.id)"
          @mention-open="loadMembers" v-on="editorEvents"/>
        <div class="thread-send"><small>{{switching?'正在切换子会话…':'Enter 发送 · Shift+Enter 换行'}}</small>
          <el-button size="small" type="primary" :disabled="switching || !draft.text.trim() || draft.uploading" :loading="sending.has(current.id)" @click="editorEvents.send()">发送</el-button>
        </div>
      </footer>
    </template>
    </div>
  </aside>
  </el-config-provider>
</template>
<script setup>
import {displayRow} from '@/utils/incomingOcr'
import {ref,shallowRef,reactive,computed,watch,onBeforeUnmount,nextTick} from 'vue'
import {ElMessage} from 'element-plus'
import {User} from '@element-plus/icons-vue'
import {chatRequest} from '@/api/projectChat'
import {useDesktopPresence} from '@/composables/useDesktopPresence'
import {screenshotPreview} from '@/utils/screenshotReferences'
import {mentionSelection,hasSelectedMention} from '@/utils/chatMentionInput'
import {quoteSpeakerMention,clearAutomaticQuoteMention} from '@/utils/quoteSpeakerMention'
import DiscussionMentionInput from './DiscussionMentionInput.vue'
import ChatMessageActions from './ChatMessageActions.vue'
import ChatMessageContextMenu from './ChatMessageContextMenu.vue'
import ChatParticipantsPopover from './ChatParticipantsPopover.vue'
import ChatDesktopPresence from './ChatDesktopPresence.vue'
import ChatFormattedText from './ChatFormattedText.vue'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
import api from '@/api'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import IncomingResult from '@/components/common/IncomingResult.vue'
import {createUuid as newClientId} from '@/utils/uuid'
import {subscribe} from '@/utils/realtimeSocket'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({room:String,active:Boolean,target:String,seq:Number,noticeId:String,standalone:Object,embedded:Boolean})
const emit=defineEmits(['close','open-group'])
const standaloneError=ref('')
const paneCollapsed=ref(false)
const threadMenu=ref()
const overlayZ=ref(3000)
function raiseOverlay(event){
  overlayZ.value=Math.max(overlayZ.value,chatOverlayZIndex(event.currentTarget))
}
const source=ref()
let sourceRequest=0
async function loadSource(thread){
  if(!thread)return
  const seq=++sourceRequest
  const ref=thread.client_id
  source.value=null
  try{
    const result=await api.get('/incoming-threads/'+props.room+'/'+ref+'/source',{params:{uid:thread.receipt}})
    if(seq===sourceRequest)source.value={ref,...result}
  }catch(e){
    if(seq===sourceRequest)source.value={ref,error:getLocalizedErrorMessage(e,'读取流水截图失败')}
  }
}
const opened=ref([]),selected=ref(''),highlight=ref(''),log=ref(),tabs=ref()
const unreadThreads=ref([])
const isUnreadReply=m=>!!(m.notice_id && m.unread_mention)
const unreadCount=t=>t.messages.filter(isUnreadReply).length
const unreadTotal=computed(()=>unreadThreads.value.reduce((sum,t)=>sum+unreadCount(t),0))
function jumpUnread(thread){
  const t=thread||unreadThreads.value.find(unreadCount)
  const m=t?.messages.find(isUnreadReply)
  if(m)enqueue(t.id,m.notice_id)
}
const current=computed(()=>opened.value.find(t=>t.id===selected.value))
const headerCollapsed=ref(false)
const headerCompact=computed(()=>headerCollapsed.value && !!current.value)
const sourceSummary = computed(() => {
  const row = current.value
  return [row?.bank, row?.uncertain && '金额待核实',
    row?.candidate_names?.length && '候选客户（待核实） · ' + row.candidate_names.join('、')
  ].filter(Boolean).join(' · ')
})
const sourceAction = computed(() => '查看流水截图（只读）' + (current.value?.transaction_no ? ' · 第' + current.value.transaction_no + '笔' : ''))
const review=ref(null),reviewError=ref('')
const threadStatus=t=>(selected.value===t.id&&review.value?.match_status)||t.status||'待核对'
function threadMeta(t, full=false) {
  const date = t.at?.slice(0,10) || '日期待核实'
  const amount = String(t.amount ?? '') || '金额待核实'
  if (full) return [date, [t.currency, amount].filter(Boolean).join(' '),
    t.transaction_no && '原流水截图第' + t.transaction_no + '笔'].filter(Boolean).join(' · ')
  return date.replace(/^\d{4}-/, '') + ' · ' + amount.replace(/\.00$/, '')
}
const threadTooltip = t => [t.payer, t.bank, threadMeta(t,true), threadStatus(t)].filter(Boolean).join(' · ')
const matcherComponent=shallowRef(null),matcher=ref()
async function pickCandidate(item){
  const row=review.value
  if(!row?.can_match)return
  try{
    matcherComponent.value=(await import('@/components/common/IncomingReview.vue')).default
    await nextTick()
    if(row===review.value)await matcher.value?.start(row,null,item)
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'无法打开人工匹配'))}
}
let reviewRequest
async function loadReview(){
  reviewRequest?.abort()
  const thread=current.value
  if(!thread||!props.active)return
  const controller=reviewRequest=new AbortController()
  reviewError.value=''
  try{
    const result=await api.get('/incoming-threads/'+props.room+'/'+thread.client_id+'/review',
      {params:{uid:thread.receipt},signal:controller.signal})
    if(!controller.signal.aborted){
      review.value=result
      if(result.match_status&&current.value?.id===thread.id)current.value.status=result.match_status
    }
  }catch(e){
    if(controller.signal.aborted)return
    review.value=null
    reviewError.value=getLocalizedErrorMessage(e,'读取核对结果失败')
  }
}
watch([()=>current.value?.client_id,()=>props.room,()=>props.active],()=>{
  review.value=null
  void loadReview()
})
const people=ref([]), drafts=reactive({}), sending=reactive(new Set()), ackPending=reactive(new Set())
const emptyDraft=()=>({text:'',users:[],replyTo:'',automatic:null,uploading:false})
const draft=computed(()=>drafts[current.value?.client_id])
// 每个编辑器只操作创建时绑定的子会话，上传或输入法回调不能写入刚切换的窗口。
const editorEvents=computed(()=>{
  const thread=current.value, owner=draft.value
  return {
    'update:modelValue': value=>{ owner.text=value },
    selection: value=>{ owner.users=value.selectedUsers },
    'uploading-change': value=>{ owner.uploading=value },
    send: ()=>send(thread,owner),
  }
})
const editor=ref(), width=ref(100/3)
function setWidth(value){ width.value=Math.max(15,Math.min(85,value)) }
function resetWidth(){ width.value=100/3 }
function beginResize(event){
  if(event.button===0)event.currentTarget.setPointerCapture(event.pointerId)
}
function resize(event){
  if(!event.currentTarget.hasPointerCapture(event.pointerId))return
  const bounds=event.currentTarget.parentElement.parentElement.getBoundingClientRect()
  if(bounds.width)setWidth((bounds.right-event.clientX)*100/bounds.width)
}
const me=localStorage.getItem('user_id')
const seen=new Set(),pending=new Map()
const switching=ref(false)
let request,lastTarget='',timer,refreshTimer,disposed=false
function close(id){
  if(props.standalone)return emit('close')
  cancelPendingFocus()
  opened.value=opened.value.filter(t=>t.id!==id)
  pending.delete(id)
  if(selected.value===id)focus(opened.value[0])
}
function toggle(t){
  cancelPendingFocus()
  if(selected.value===t.id)focus(null)
  else focus(t,t.messages.find(isUnreadReply)?.id || t.messages.findLast(m=>m.mentioned)?.id)
}
function cancelPendingFocus(){
  // 手动切换优先于仍在等待列表返回的旧跳转。
  switching.value=false
  for(const [key,entry] of pending)if(!entry.automatic)pending.delete(key)
}
async function focus(t,message=''){
  selected.value=t?.id||''
  highlight.value=message
  if(!t)return
  await nextTick()
  if(selected.value!==t.id)return
  const tab=[...tabs.value?.children||[]].find(el=>el.dataset.thread===t.id)
  if(tab)tabs.value.scrollTop=tab.offsetTop
  const target=[...log.value?.children||[]].find(el=>el.dataset.message===message)
  if(log.value)log.value.scrollTop=target?target.offsetTop:log.value.scrollHeight
}
// 合并同时到达的群 @、铃铛和刷新请求。每条流水只保留一个窗口，主动点击优先。
function enqueue(id='',noticeId='',automatic=false){
  if(id){
    const key=String(id)
    if(!automatic){
      cancelPendingFocus()
      switching.value=key!==selected.value
    }
    if(!automatic||!pending.has(key)){
      pending.delete(key)
      pending.set(key,{id:key,noticeId,automatic})
    }
  }
  if(!props.active||disposed)return
  clearTimeout(refreshTimer)
  refreshTimer=setTimeout(load,70)
}
async function load(){
  if(!props.active||disposed)return
  request?.abort()
  const q=request=new AbortController()
  try{
    const single=props.standalone
    const result=await api.get('/incoming-threads/'+props.room,{signal:q.signal,params:single?{uid:single.uid,ref:single.ref}:undefined})
    if(q.signal.aborted)return
    // 新建接口返回根消息 ID，列表刷新前还没有子会话 ref。
    const rows=single?result.filter(t=>t.receipt===single.uid&&String(t.id)===String(single.message)&&(!single.ref||single.ref===t.client_id)):result
    if(single)standaloneError.value=rows.length?'':'子会话不存在或已撤回'
    for(const thread of rows){
      thread.messages=thread.messages.map(m=>({...m,content:m.text,senderUserId:m.author_id,
        senderName:m.author,isAcknowledged:m.is_acknowledged,discussion:/^\d+$/.test(m.id),
        reply:m.reply_to ? {id:m.reply_to} : null}))
    }
    unreadThreads.value=rows.filter(unreadCount)
    const byId=new Map(rows.map(t=>[t.id,t]))
    const previous=current.value?.messages.at(-1)?.id
    const atBottom=!log.value || log.value.scrollHeight-log.value.scrollTop-log.value.clientHeight<48
    const keep=opened.value.map(t=>byId.get(t.id)).filter(Boolean)
    const ids=new Set(keep.map(t=>t.id))
    function add(t){
      if(!ids.has(t.id)){ids.add(t.id);keep.push(t)}
      drafts[t.client_id]??=emptyDraft()
    }
    let clicked,arrival
    for(const t of rows){
      const mention=t.messages.findLast(m=>m.mentioned)
      if((t.unread||unreadCount(t))&&mention&&!seen.has(mention.id)){
        add(t)
        arrival??={t,message:t.messages.find(isUnreadReply)?.id || mention.id}
      }
      if(mention)seen.add(mention.id)
    }
    for(const {id,noticeId,automatic} of pending.values()){
      const t=byId.get(id)||rows.find(r=>r.client_id===id)||rows.find(r=>r.messages.some(m=>m.id===id))
      if(!t)continue
      const message=(noticeId&&t.messages.find(m=>m.notice_id===noticeId))||
        t.messages.find(m=>m.id===id)||(automatic&&t.messages.findLast(m=>m.mentioned))||t.messages[0]
      if(automatic&&!message.mentioned)continue
      add(t)
      if(!automatic)clicked={t,message:message.id}
      else arrival={t,message:message.id}
    }
    pending.clear()
    switching.value=false
    opened.value=keep
    if(clicked){
      paneCollapsed.value=false
      await focus(clicked.t,clicked.message)
    }
    else if(!current.value&&arrival)await focus(arrival.t,arrival.message)
    else if(selected.value&&!current.value)await focus(keep[0])
    else if(current.value&&previous!==current.value.messages.at(-1)?.id && (atBottom || current.value.messages.at(-1)?.author_id===me)){
      await nextTick()
      if(log.value)log.value.scrollTop=log.value.scrollHeight
    }
  }catch(e){
    if(q.signal.aborted)return
    cancelPendingFocus()
    if(props.standalone)standaloneError.value='读取子会话失败'
    if([403,404].includes(e.response?.status)){opened.value=[];unreadThreads.value=[];pending.clear();selected.value=''}
    ElMessage.error(getLocalizedErrorMessage(e,'读取子会话失败'))
  }
}
let readTimer,readResize
const reading=new Set()
function scheduleRead(){
  clearTimeout(readTimer)
  if(props.active&&!paneCollapsed.value&&current.value&&unreadCount(current.value))
    readTimer=setTimeout(readVisible,400)
}
async function readVisible(){
  const t=current.value,box=log.value
  if(disposed||!props.active||paneCollapsed.value||switching.value||!box||!t||document.hidden||!box.clientHeight)return
  const bounds=box.getBoundingClientRect()
  const top=Math.max(0,bounds.top),bottom=Math.min(window.innerHeight,bounds.bottom)
  if(bottom<=top||bounds.right<=0||bounds.left>=window.innerWidth)return
  const visible=new Set()
  for(const el of box.children){
    const r=el.getBoundingClientRect()
    if(r.height>0 && Math.min(bottom,r.bottom)-Math.max(top,r.top)>=Math.min(r.height,bottom-top)*0.6)
      visible.add(el.dataset.message)
  }
  const ids=t.messages.filter(m=>isUnreadReply(m)&&visible.has(m.id)&&!reading.has(m.notice_id)).map(m=>m.notice_id)
  if(!ids.length)return
  ids.forEach(id=>reading.add(id))
  try{
    await api.put('/incoming-threads/'+props.room+'/'+t.client_id+'/mentions/read',ids)
    if(disposed)return
    for(const row of unreadThreads.value)if(row.client_id===t.client_id)
      for(const m of row.messages)if(ids.includes(m.notice_id))m.unread_mention=false
    enqueue()
  }catch{
    // 下次刷新时仅重试仍在可视区域内的消息。
  }finally{ids.forEach(id=>reading.delete(id))}
}
watch([current,log,paneCollapsed,headerCompact,()=>props.active,switching],()=>{
  readResize?.disconnect()
  if(log.value&&typeof ResizeObserver!=='undefined'){
    readResize=new ResizeObserver(scheduleRead)
    readResize.observe(log.value)
  }
  scheduleRead()
},{flush:'post'})
if(typeof document!=='undefined')document.addEventListener('visibilitychange',scheduleRead)
function open(e){if(e.detail.room===props.room)enqueue(e.detail.id,e.detail.noticeId)}
if(!props.embedded&&!props.standalone)window.addEventListener('incoming-thread-open',open)
watch(()=>props.standalone,(single,previous)=>{
  if(previous&&!single)enqueue(selected.value||props.target)
})
watch(()=>[props.active,props.target,props.seq,props.noticeId],([active,target,seq,notice])=>{
  if(!active){request?.abort();return}
  const key=target+':'+seq
  if(target&&key!==lastTarget){lastTarget=key;enqueue(target,notice)}
  else enqueue()
},{immediate:true})
const stopReview=subscribe('incoming_assignments_changed',()=>{
  if(opened.value.length)enqueue()
  if(current.value)void loadReview()
})
const stopNotice=subscribe('notification',e=>{
  const n=e?.notification
  if(!props.standalone&&n?.notification_type==='incoming_thread')enqueue(n.related_entity_id,n.id,true)
})
const unsubscribe=subscribe('chat_sessions_changed',e=>{
  if(e.projectType!=='discussion'||String(e.projectId)!==props.room)return
  if(e.membersChanged && opened.value.length)void loadMembers()
  if(!props.standalone&&e.kind==='message'&&e.messageId&&(!e.message||e.message.mentions?.some(m=>String(m.mentioned_user_id??m.mentionedUserId)===me))){
    enqueue(e.messageId,'',true)
  }else if(opened.value.length||e.kind==='incoming_thread')enqueue()
})
timer=setInterval(()=>{if(props.active&&!document.hidden)enqueue()},30000)
onBeforeUnmount(()=>{
  clearTimeout(readTimer)
  readResize?.disconnect()
  document.removeEventListener('visibilitychange',scheduleRead)
  reviewRequest?.abort()
  disposed=true;clearTimeout(refreshTimer);clearInterval(timer);request?.abort()
  unsubscribe();stopNotice();stopReview();window.removeEventListener('incoming-thread-open',open)
})
const loadingInvitees=ref(false),invitees=ref([]),inviteIds=ref([]),inviting=ref(false)
let inviteVersion=0
function selectInvitees(ids){
  if(ids.length>20)return ElMessage.warning('每次最多邀请20人')
  inviteIds.value=ids
}
async function loadInvitees(t){
  const version=++inviteVersion
  loadingInvitees.value=true
  inviteIds.value=[]
  invitees.value=[]
  try{
    const list=await api.get('/incoming-threads/'+props.room+'/invite-options')
    if(version!==inviteVersion || peopleThread.value!==t.id)return
    const existing=participantIds(t)
    invitees.value=list.filter(p=>!p.member || !existing.has(p.id))
      .map(p=>p.member ? p : {...p,name:p.name+'（未入群）'})
  }catch(e){if(version===inviteVersion)ElMessage.error(getLocalizedErrorMessage(e,'邀请名单读取失败'))}
  finally{if(version===inviteVersion)loadingInvitees.value=false}
}
async function invite(t){
  if(!t||peopleThread.value!==t.id||loadingInvitees.value||inviting.value||!inviteIds.value.length)return
  const ids=[...inviteIds.value]
  inviting.value=true
  try{
    await api.post('/incoming-threads/'+props.room+'/'+t.client_id+'/reply',{
      receipt:t.receipt,root_id:String(t.id),text:'请加入该子会话，协助核实这笔流水。',invite:true,owners:ids,client_id:newClientId()
    },{retry:false})
    if(peopleThread.value===t.id){
      invitees.value=invitees.value.filter(p=>!ids.includes(p.id))
      inviteIds.value=[]
      void loadMembers()
    }
    ElMessage.success('已邀请并通知')
    enqueue()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'邀请失败'))}
  finally{inviting.value=false}
}
const peopleThread=ref('')
function participantIds(thread){
  return new Set(thread.participants || [thread.sender,...(thread.owners||[]),...(thread.invited||[])])
}
function participants(thread){
  if(!thread)return []
  const ids=participantIds(thread)
  return people.value.filter(p=>ids.has(p.id))
}
const displayedPeople=computed(()=>participants(opened.value.find(t=>t.id===peopleThread.value)))
const {statuses,workStatuses,loading}=useDesktopPresence(computed(()=>displayedPeople.value.map(p=>p.id)),
  computed(()=>props.active && !!peopleThread.value))
function showParticipants(t){
  peopleThread.value=t.id
  void loadInvitees(t)
  void loadMembers()
}
function hideParticipants(t){
  if(peopleThread.value===t.id){peopleThread.value='';inviteVersion++}
}
let memberRequest
async function loadMembers(){
  if(memberRequest)return memberRequest
  memberRequest=chatRequest('discussions/'+props.room+'/group')
    .then(group=>{if(!disposed)people.value=group.members||[]})
    .catch(e=>{if(!disposed)ElMessage.error(getLocalizedErrorMessage(e,'读取群成员失败'))})
    .finally(()=>{memberRequest=null})
  return memberRequest
}
watch(()=>current.value?.client_id,(id,previous)=>{
  if(previous && drafts[previous])drafts[previous].uploading=false
  if(id)void loadMembers()
})
const messageMap=computed(()=>new Map(current.value?.messages.map(m=>[m.id,m])))
function quoteLabel(id){
  const message=messageMap.value.get(id)
  return message ? message.author+'：'+screenshotPreview(message.text).slice(0,160) : '原消息已不可用'
}
function setQuote(result,id){
  Object.assign(draft.value,{text:result.content,users:result.selectedUsers,automatic:result.automatic,replyTo:id})
  if(result.warning)ElMessage.warning(result.warning)
  nextTick(()=>editor.value?.focus())
}
function quote(message){
  if(sending.has(current.value.id))return
  const d=draft.value
  const result=quoteSpeakerMention({content:d.text,selectedUsers:[...d.users],automatic:d.automatic,
    message,currentUserId:me,users:people.value})
  if(result.content.length>2000)return ElMessage.warning('引用后消息超过2000字，请缩短内容')
  setQuote(result,message.id)
}
function cancelQuote(){
  const d=draft.value
  setQuote(clearAutomaticQuoteMention(d.text,d.users,d.automatic),'')
}
async function acknowledge(message){
  const t=current.value
  if(!t || ackPending.has(message.id))return
  ackPending.add(message.id)
  try{
    if(message.discussion){
      await chatRequest('discussions/'+props.room+'/message-actions/'+message.id+'/acknowledgement',
        {method:message.isAcknowledged?'delete':'put'})
    }else{
      await api.put('/incoming-threads/'+props.room+'/'+t.client_id+'/replies/'+message.id+'/acknowledgement',
        {receipt:t.receipt,enabled:!message.isAcknowledged})
    }
    enqueue()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'更新收到状态失败'))}
  finally{ackPending.delete(message.id)}
}
async function send(t,d){
  if(disposed||!props.active||switching.value||!t||t.client_id!==current.value?.client_id||t.id!==current.value?.id||
    t.receipt!==current.value?.receipt||d!==draft.value)return
  const text=d?.text.trim()
  if(!t||!text||d.uploading||sending.has(t.id))return
  if(text.length>2000)return ElMessage.warning('子会话消息最多2000字')
  if(d.replyTo&&!messageMap.value.has(d.replyTo))return ElMessage.warning('原消息已不可用，请取消引用')
  const selected=mentionSelection(d.users.filter(person=>hasSelectedMention(text,person.name)))
  const payload={receipt:t.receipt,root_id:String(t.id),text,owners:selected.mentionedUserIds,inline_mentions:true,auto_quote:!!d.automatic,
    mention_all:selected.mentionAll,mention_managers:selected.mentionManagers,
    mention_departments:selected.mentionDepartments||[],reply_to:d.replyTo||null}
  const signature=JSON.stringify(payload)
  if(d.signature!==signature)Object.assign(d,{signature,clientId:newClientId()})
  sending.add(t.id)
  try{
    await api.post('/incoming-threads/'+props.room+'/'+t.client_id+'/reply',{...payload,client_id:d.clientId},{retry:false})
    if(drafts[t.client_id]===d)drafts[t.client_id]=emptyDraft()
    enqueue()
    await nextTick()
    if(current.value?.id===t.id)editor.value?.focus()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'回复失败'))}
  finally{sending.delete(t.id)}
}
</script>
<style scoped>
.thread-tools,.thread-send,.quote-preview{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:4px}
.thread-tools.standalone-tools{justify-content:flex-end}
.thread-tools.compact-tools{flex-wrap:nowrap;white-space:nowrap}
.current-payer{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;color:#205d96;font-weight:600}
.thread-tools .header-toggle{margin-left:auto;display:grid;place-items:center;padding:4px}
.header-toggle[aria-expanded=false] svg{transform:rotate(180deg)}
@container(max-width:320px){
  .compact-tools .thread-heading{display:none}
  .thread-tools.compact-tools{padding-inline:3px;gap:2px}
}
.finance-thread.pane-collapsed{min-width:0}
.pane-content{display:contents}
.pane-toggle{border:0;border-radius:4px;background:transparent;color:#365779;font:inherit;cursor:pointer;padding:3px 5px}
.pane-toggle:hover,.pane-toggle:focus-visible{background:#d7e9fb}
.thread-tools.collapsed-rail{flex:1;padding:6px 0;flex-direction:column;flex-wrap:nowrap}
.collapsed-rail .pane-toggle{writing-mode:vertical-rl;letter-spacing:2px;width:100%;flex:1}
.finance-thread button.thread-badge{flex:none;background:#dc2626;color:white;min-width:19px;padding:0 5px;border:0;border-radius:12px;font:bold 12px/19px sans-serif;text-align:center;cursor:pointer}
.finance-thread button.thread-badge:hover{background:#b91c1c}
.thread-heading{order:-1}
.thread-tools{padding:4px 8px;background:#f2f8ff;flex:none}
.thread-resizer{position:absolute;inset:0 auto 0 -4px;width:9px;cursor:col-resize;touch-action:none;z-index:18;user-select:none}
.thread-resizer::before{content:"";position:absolute;inset:0 3px;background:#cad7e6}
.thread-resizer:hover::before,.thread-resizer:focus-visible::before,.thread-resizer:active::before{background:#4386d5}
.thread-source{display:flex;align-items:center;gap:8px;min-width:0;white-space:nowrap}
.thread-source-summary{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}
.thread-source .el-button{flex:none;font-size:inherit}
.thread-people{overflow:auto;max-height:min(175px,24vh)}
.thread-people>div{display:grid;padding:6px 0;border-top:1px solid #edf2f7}
.quote-preview{flex-wrap:nowrap;background:#f1f5f9;padding:4px}
.quote-preview span,blockquote{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.quote-preview button{border:0;background:transparent;cursor:pointer}
blockquote{margin:4px 0;padding-left:6px;border-left:2px solid #94a3b8;cursor:pointer;color:#64748b}
.finance-thread{position:relative;display:flex;flex-direction:column;flex:0 0 33.333333%;box-sizing:border-box;min-width:min(190px,45%);min-height:0;overflow-wrap:anywhere;border-left:1px solid #cad7e6;background:white;font-size:13px;color:#203652;container-type:size}
nav{position:relative;overflow:auto;flex-shrink:0;max-height:24%;border-bottom:1px solid #dbe6ef}
nav:last-child{max-height:100%}
.thread-tab{display:flex;align-items:center;border-top:1px solid #e1eaf4;background:#f7fafc}
.thread-tab.active{background:#e5f2ff;box-shadow:inset 3px 0 #2977be}
.thread-tab button{border:0;cursor:pointer;text-align:left;background:transparent;color:inherit;font:inherit;padding:7px}
.thread-tab .more{flex:none;letter-spacing:1px}
.thread-tab .close{flex:none;min-width:24px;min-height:28px;margin-right:9px;text-align:center;font-size:17px}
.thread-tab button:hover{background:#d7e9fb}
.switch{display:flex;flex:1;min-width:0;align-items:center;gap:6px;white-space:nowrap}
.payer,.meta{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.payer{font-weight:600;max-width:50cqw;min-width:0}
.thread-labels{display:flex;align-items:center;justify-content:flex-end;gap:5px;margin-left:auto;min-width:0;max-width:38cqw}
.thread-state{overflow:hidden;text-overflow:ellipsis}
.thread-state{color:#425973;background:#e7edf5;padding:1px 5px;border-radius:4px;font-size:12px}
.thread-state.confirmed{color:#116041;background:#d9f6e7}
.meta{flex-shrink:0;font-size:12px;color:#4f657a}
.mention{color:#ab3219;font-weight:700}
header,footer{padding:8px;line-height:1.5;min-height:0}
header{background:#f2f8ff;max-height:30%;overflow:auto}
.source-short{display:none}
@container(max-width:520px){.source-label{display:none}.source-short{display:inline}}
@container(max-width:300px){.source-number{display:none}}
.thread-review>summary{cursor:pointer;font-weight:600}
.thread-review{margin-block:5px;border-block:1px solid #dae4f1;padding-block:5px}
small{color:#536b83}.messages{position:relative;flex:1;min-height:60px;overflow:auto;padding:8px}
article{margin-bottom:12px}.bubble{white-space:pre-wrap;background:#f1f5f9;border-radius:8px;padding:8px;margin:4px 0}
.highlight .bubble{background:#fff2d5;box-shadow:inset 3px 0 #df8819}
footer{flex:none;min-width:0;position:relative;border-top:1px solid #e2e8f0;display:grid;grid-template-columns:minmax(0,1fr);gap:6px}
footer :deep(.discussion-mention-input){min-width:0}
footer :deep(.discussion-mention-menu){max-height:min(270px,45cqh)}
footer :deep(.selected-mention-status){max-height:54px;overflow:auto}
footer :deep(.app-screenshot-tools){flex-wrap:wrap}
footer :deep(.app-screenshot-tools small){display:none}
footer :deep(.screenshot-text--with-images){max-height:75px;overflow:auto}
.bubble :deep(.el-image){max-width:100%}
@container(max-height:520px){
  nav{max-height:16%}
  header{max-height:17%}
  footer :deep(.el-textarea__inner){max-height:54px}
  footer :deep(.selected-mention-status){max-height:28px}
}
.thread-send small{font-size:11px}
@container(max-width:255px){.thread-send small{display:none}.thread-send{justify-content:flex-end}}
@container(max-width:280px){.switch{gap:3px}.meta{flex-shrink:1}.thread-state{display:none}.thread-tab button{padding:4px}}
</style>
