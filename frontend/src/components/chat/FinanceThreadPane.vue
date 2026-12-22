<template>
  <el-config-provider :z-index="overlayZ">
  <aside v-if="opened.length" class="finance-thread" aria-label="进账子会话" @keydown.esc.stop="close(selected||opened[0].id)"
    @pointerdown.capture="raiseOverlay" @focusin.capture="raiseOverlay">
    <nav ref="tabs" aria-label="已打开的子会话">
      <div v-for="t in opened" :key="t.id" class="thread-tab" :class="{active:selected===t.id}" :data-thread="t.id">
        <button type="button" class="switch" :title="[t.payer,t.bank,t.amount,...t.names].join(' · ')" :aria-expanded="selected===t.id" @click="toggle(t)">
          <span class="payer">{{selected===t.id?'▾':'▸'}} {{t.payer}}</span>
          <span v-if="t.messages.some(m=>m.mentioned)" class="mention">@我</span>
          <span class="meta">{{t.at?.slice(0,10)||'日期待核实'}} · {{t.currency}} {{t.amount||'金额待核实'}}</span>
          <span class="names">{{t.names.map(name=>'@'+name).join(' ')}}</span>
        </button>
        <button type="button" class="close" :aria-label="'关闭子会话 '+t.payer" @click="close(t.id)">×</button>
      </div>
    </nav>
    <template v-if="current">
      <header>
        <small>{{current.bank}} · {{current.status}} {{current.uncertain?'· 金额待核实':''}}</small>
        <el-popover :key="'invite-'+current.id" ref="inviteBox" title="邀请加入子会话" trigger="click" placement="left" :width="340" @show="loadInvitees">
          <template #reference><el-button link type="primary">邀请成员</el-button></template>
          <p>限客户部、销售部和行政与财务部在职人员。邀请只用于讨论，不转交核对责任。</p>
          <el-select v-model="inviteIds" multiple filterable collapse-tags :teleported="false" :multiple-limit="20" placeholder="选择同事（可多选）">
            <el-option v-for="p in invitees" :key="p.id" :value="p.id" :label="p.name+(p.member?'':'（未入群）')"/>
          </el-select>
          <p>未入群人员将同时加入内部财务群，可查看群历史消息和完整流水截图。</p>
          <el-button type="primary" :disabled="!inviteIds.length" :loading="inviting" @click="invite">邀请并通知</el-button>
        </el-popover>
        <div v-if="current.candidate_names?.length">候选客户（待核实） · {{current.candidate_names.join('、')}}</div>
        <el-popover title="流水截图（只读）" :key="current.client_id" trigger="click" placement="bottom" :width="540" :popper-style="{maxWidth:'calc(100vw - 32px)'}" @show="loadSource(current)">
          <template #reference>
            <el-button link type="primary">查看流水截图（只读）{{current.source_line?' · 原表第 '+current.source_line+' 行':''}}</el-button>
          </template>
          <div v-if="source?.ref===current.client_id">
            <div v-if="source.error">{{source.error}}</div>
            <template v-else>
              <b>{{source.source_line?'原表第 '+source.source_line+' 行':'原表行号待核实'}}</b>
              <ScreenshotText :text="source.screenshot"/>
            </template>
          </div>
          <span v-else>正在读取截图…</span>
        </el-popover>
        <div class="thread-review" :key="current.client_id">
          <b>结算单元 / 核对结果</b>
          <IncomingResult v-if="review" open :row="review" :status="review.match_status" :kind="review.review_kind"
            :on-candidate="review.can_match?pickCandidate:undefined"/>
          <div v-else-if="reviewError">{{reviewError}} <el-button link @click="loadReview">重试</el-button></div>
          <div v-else>正在读取核对结果…</div>
        </div>
        <div v-if="current.final"><b>{{current.final.actor}} 已填写</b></div>
        <small v-else>沟通后，由最终负责人在自己的核对列表中填写。</small>
      </header>
      <component v-if="matcherComponent&&review?.can_match" :is="matcherComponent" ref="matcher"
        assigned :thread-admin="!review.manager_id" :assigned-rows="[review]" :entries="[]" :keys="[]"
        :accounts="{[review.account]:{name:review.bank}}" @saved="loadReview" @refresh="loadReview"/>
      <div ref="log" class="messages" :key="current.id">
        <article v-for="m in current.messages" :key="m.id" :data-message="m.id" :class="{highlight:m.id===highlight}">
          <small>{{m.author}} · {{formatBusinessDateTime(m.at)}}</small>
          <p><b v-if="m.mentioned" class="mention">@我 </b>{{m.text}}</p>
        </article>
      </div>
      <footer :key="current.id">
        <el-select v-model="recipients[current.id]" popper-class="finance-thread-mentions" multiple collapse-tags collapse-tags-tooltip filterable :multiple-limit="20" placeholder="@多人并发通知" @visible-change="loadMembers">
          <el-option v-for="p in people" :key="p.id" :label="p.name" :value="p.id"/>
        </el-select>
        <el-input v-model="drafts[current.id]" type="textarea" :rows="3" maxlength="2000" placeholder="在该子会话窗口沟通" :disabled="sending.has(current.id)" @keydown.ctrl.enter.prevent="send"/>
        <el-button size="small" type="primary" :disabled="!drafts[current.id]?.trim()" :loading="sending.has(current.id)" @click="send">{{recipients[current.id]?.length?'回复并通知 '+recipients[current.id].length+' 人':'发送回复'}}</el-button>
      </footer>
    </template>
  </aside>
  </el-config-provider>
</template>
<script setup>
import {ref,shallowRef,reactive,computed,watch,onBeforeUnmount,nextTick} from 'vue'
import {ElMessage} from 'element-plus'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
import api from '@/api'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import IncomingResult from '@/components/common/IncomingResult.vue'
import {createUuid as newClientId} from '@/utils/uuid'
import {subscribe} from '@/utils/realtimeSocket'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({room:String,active:Boolean,target:String,seq:Number,noticeId:String})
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
const current=computed(()=>opened.value.find(t=>t.id===selected.value))
const review=ref(null),reviewError=ref('')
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
    if(!controller.signal.aborted)review.value=result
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
const people=ref([]),recipients=reactive({}),drafts=reactive({}),sending=reactive(new Set())
const me=localStorage.getItem('user_id')
const seen=new Set(),pending=new Map()
let request,lastTarget='',timer,refreshTimer,disposed=false
function close(id){
  opened.value=opened.value.filter(t=>t.id!==id)
  pending.delete(id)
  if(selected.value===id)focus(opened.value[0])
}
function toggle(t){
  if(selected.value===t.id)focus(null)
  else focus(t,t.messages.findLast(m=>m.mentioned)?.id)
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
    const rows=await api.get('/incoming-threads/'+props.room,{signal:q.signal})
    if(q.signal.aborted)return
    const byId=new Map(rows.map(t=>[t.id,t]))
    const previous=current.value?.messages.at(-1)?.id
    const keep=opened.value.map(t=>byId.get(t.id)).filter(Boolean)
    const ids=new Set(keep.map(t=>t.id))
    function add(t){
      if(!ids.has(t.id)){ids.add(t.id);keep.push(t)}
      recipients[t.id]??=[]
    }
    let clicked,arrival
    for(const t of rows){
      const mention=t.messages.findLast(m=>m.mentioned)
      if(t.unread&&mention&&!seen.has(mention.id)){
        add(t)
        arrival??={t,message:mention.id}
      }
      if(mention)seen.add(mention.id)
    }
    for(const {id,noticeId,automatic} of pending.values()){
      const t=byId.get(id)||rows.find(r=>r.client_id===id||r.messages.some(m=>m.id===id))
      if(!t)continue
      const message=(noticeId&&t.messages.find(m=>m.notice_id===noticeId))||
        t.messages.find(m=>m.id===id)||(automatic&&t.messages.findLast(m=>m.mentioned))||t.messages[0]
      if(automatic&&!message.mentioned)continue
      add(t)
      if(!automatic)clicked={t,message:message.id}
      else arrival={t,message:message.id}
    }
    pending.clear()
    opened.value=keep
    if(clicked)await focus(clicked.t,clicked.message)
    else if(!current.value&&arrival)await focus(arrival.t,arrival.message)
    else if(selected.value&&!current.value)await focus(keep[0])
    else if(current.value&&previous!==current.value.messages.at(-1)?.id){
      await nextTick()
      if(log.value)log.value.scrollTop=log.value.scrollHeight
    }
  }catch(e){
    if(q.signal.aborted)return
    if([403,404].includes(e.response?.status)){opened.value=[];pending.clear();selected.value=''}
    ElMessage.error(getLocalizedErrorMessage(e,'读取子会话失败'))
  }
}
function open(e){if(e.detail.room===props.room)enqueue(e.detail.id,e.detail.noticeId)}
window.addEventListener('incoming-thread-open',open)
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
  if(n?.notification_type==='incoming_thread')enqueue(n.related_entity_id,n.id,true)
})
const unsubscribe=subscribe('chat_sessions_changed',e=>{
  if(e.projectType!=='discussion'||String(e.projectId)!==props.room)return
  if(e.kind==='message'&&e.messageId&&(!e.message||e.message.mentions?.some(m=>String(m.mentioned_user_id??m.mentionedUserId)===me))){
    enqueue(e.messageId,'',true)
  }else if(opened.value.length||e.kind==='incoming_thread')enqueue()
})
timer=setInterval(()=>{if(props.active&&!document.hidden)enqueue()},30000)
onBeforeUnmount(()=>{
  reviewRequest?.abort()
  disposed=true;clearTimeout(refreshTimer);clearInterval(timer);request?.abort()
  unsubscribe();stopNotice();stopReview();window.removeEventListener('incoming-thread-open',open)
})
const inviteBox=ref(),invitees=ref([]),inviteIds=ref([]),inviting=ref(false)
async function loadInvitees(){
  const t=current.value
  inviteIds.value=[]
  invitees.value=[]
  try{
    const list=await api.get('/incoming-threads/'+props.room+'/invite-options')
    if(current.value?.id===t.id)invitees.value=list.filter(p=>![...t.owners,...(t.invited||[]),t.sender].includes(p.id))
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'邀请名单读取失败'))}
}
async function invite(){
  const t=current.value
  if(!t||inviting.value||!inviteIds.value.length)return
  inviting.value=true
  try{
    await api.post('/incoming-threads/'+props.room+'/'+t.client_id+'/reply',{
      receipt:t.receipt,text:'请加入该子会话，协助核实这笔流水。',invite:true,owners:inviteIds.value,client_id:newClientId()
    },{retry:false})
    inviteBox.value?.hide()
    ElMessage.success('已邀请并通知')
    enqueue()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'邀请失败'))}
  finally{inviting.value=false}
}
async function loadMembers(visible){
  if(!visible)return
  try{people.value=(await api.get('/chat/discussions/'+props.room+'/group')).members.filter(p=>p.id!==me)}
  catch(e){ElMessage.error(getLocalizedErrorMessage(e,'读取群成员失败'))}
}
async function send(){
  const t=current.value,text=drafts[t.id]?.trim()
  if(!text||sending.has(t.id))return
  sending.add(t.id)
  try{
    await api.post('/incoming-threads/'+props.room+'/'+t.client_id+'/reply',{receipt:t.receipt,text,owners:recipients[t.id],client_id:newClientId()},{retry:false})
    delete drafts[t.id]
    recipients[t.id]=[]
    enqueue()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'回复失败'))}
  finally{sending.delete(t.id)}
}
</script>
<style scoped>
:global(.finance-thread-mentions){z-index:100030!important}
.finance-thread{display:flex;flex-direction:column;flex:0 0 33.333333%;box-sizing:border-box;min-width:0;min-height:0;overflow-wrap:anywhere;border-left:1px solid #cad7e6;background:white;font-size:13px;color:#203652;container-type:inline-size}
nav{position:relative;overflow:auto;flex-shrink:0;max-height:36%;border-bottom:1px solid #dbe6ef}
nav:only-child{max-height:100%}
.thread-tab{display:flex;align-items:flex-start;border-top:1px solid #e1eaf4;background:#f7fafc}
.thread-tab.active{background:#e5f2ff;box-shadow:inset 3px 0 #2977be}
.thread-tab button{border:0;cursor:pointer;text-align:left;background:transparent;color:inherit;font:inherit;padding:7px}
.thread-tab .close{flex:none;min-width:24px;min-height:28px;margin-right:9px;text-align:center;font-size:17px}
.thread-tab button:hover{background:#d7e9fb}
.switch{display:grid;flex:1;min-width:0;grid-template-columns:minmax(0,1fr) auto;gap:2px 4px}
.payer,.names,.meta{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.payer{font-weight:600}
.meta,.names{grid-column:1/-1;font-size:12px;color:#4f657a}
.names{color:#21659e}.active .names,.active .payer,.active .meta{white-space:normal}
.mention{color:#ab3219;font-weight:700}
header,footer{padding:8px;line-height:1.5;max-height:30%;overflow:auto}
header{background:#f2f8ff;max-height:36%}
.thread-review{margin-block:5px;border-block:1px solid #dae4f1;padding-block:5px}
small{color:#536b83}.messages{position:relative;flex:1;min-height:60px;overflow:auto;padding:8px}
article p{white-space:pre-wrap;background:#f1f5f9;border-radius:8px;padding:8px;margin:4px 0 14px}
.highlight p{background:#fff2d5;box-shadow:inset 3px 0 #df8819}
footer{border-top:1px solid #e2e8f0;display:grid;grid-template-columns:minmax(0,1fr);gap:6px}
footer button{justify-self:end;max-width:100%;height:auto;white-space:normal}
@container(max-width:245px){.switch{grid-template-columns:minmax(0,1fr)}.meta,.active .payer{white-space:normal}.thread-tab button{padding:4px}.names{font-size:11px}}
</style>
