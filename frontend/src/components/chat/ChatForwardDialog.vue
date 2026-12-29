<template>
  <DraggableFormDialog v-model="visible" title="转发消息" width="min(880px, calc(100vw - 32px))"
    top="6vh" append-to-body :z-index="100080" :close-on-click-modal="false" :before-close="beforeClose" @closed="emit('close')">
    <div class="forward-body">
      <section>
        <b>选择消息 · {{ chosen.length }} 条</b>
        <div ref="timeline" class="rows">
          <label v-for="m in rows" :key="m.id" :class="{picked:chosen.includes(String(m.id))}" :data-mid="m.id">
            <input v-model="chosen" type="checkbox" :value="String(m.id)" :disabled="locked">
            <span><small>{{m.senderName||m.author}}</small>
              <ChatSticker v-if="chatStickerFor(m.content)" :sticker="chatStickerFor(m.content)" small
                :message-context="source.threadRef&&!m.discussion ? undefined : chatStickerContext(m,source.kind)"/>
              <span class="preview" :title="forwardPreview(m)">{{forwardPreview(m)}}</span>
              <DiscussionFileReferences v-if="m.content?.includes('discussion-file://')" :text="m.content" :room-id="source.projectId"/>
            </span>
          </label>
        </div>
      </section>
      <section>
        <b>转发到 · {{ targets.length }} 个会话</b>
        <div class="tools">
          <el-input v-model="keyword" clearable maxlength="200" placeholder="搜索会话、订单号或人员" @input="schedule" @keyup.enter="query"/>
          <el-button @click="query">查询</el-button>
        </div>
        <div class="tools">
          <button v-for="tab in ['全部会话','进账子会话']" :key="tab" type="button" :class="{active:tab===mode}" @click="mode=tab;query()">{{tab}}</button>
        </div>
        <div v-if="targets.length" class="picked-list">
          <el-tag v-for="t in targets" :key="t.key" :closable="!locked" @close="toggle(t)">{{t.title}} {{t.subtitle}}</el-tag>
        </div>
        <div v-loading="loading" class="rows">
          <p v-if="error" role="alert">{{error}}</p>
          <p v-else-if="!loading&&!options.length">没有其他符合条件的会话</p>
          <label v-for="t in options" :key="t.key" :class="{picked:has(t)}">
            <input type="checkbox" :checked="has(t)" :disabled="locked" @change="toggle(t)">
            <span>{{t.title}}<small>{{labels[t.kind]}} · {{t.subtitle}}</small></span>
          </label>
        </div>
        <el-pagination v-if="total>10" :teleported="false" small layout="sizes,prev,pager,next" :page-sizes="[10,20,50]" :pager-count="5"
          :current-page="page" :total="total" v-model:page-size="size" @size-change="query" @current-change="load"/>
      </section>
    </div>
    <template #footer>
      <div class="forward-footer">
        <div v-if="failures.length" class="failures" role="alert">
          <div v-for="(failure,i) in failures" :key="i">{{failure}}</div>
        </div>
        <span>{{locked ? '已转发 '+completed+' / '+jobs.length : '按消息原顺序逐条发送，原 @ 不会再次提醒。'}}</span>
        <el-button :disabled="busy" @click="visible=false">{{locked?'关闭':'取消'}}</el-button>
        <el-button type="primary" :loading="busy" :disabled="!selected.length||!targets.length" @click="send">
          {{locked?'重试未成功项':'确认转发'}}
        </el-button>
      </div>
    </template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed,ref,onMounted,onBeforeUnmount,nextTick,watch} from 'vue'
import {ElMessage} from 'element-plus'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import DiscussionFileReferences from './DiscussionFileReferences.vue'
import ChatSticker from './ChatSticker.vue'
import {chatStickerFor} from '@/utils/chatEmoji'
import {chatStickerContext} from '@/utils/chatStickerContext'
import {chatRequest} from '@/api/projectChat'
import api from '@/api'
import {financeRoom} from '@/utils/financeThreads'
import {matchesSearchFields} from '@/utils/searchMatching'
import {forwardPreview,forwardable,sendForward} from '@/utils/chatForward'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({source:Object,messages:Array,initialId:String})
const emit=defineEmits(['close'])
const visible=ref(true),timeline=ref(),chosen=ref([props.initialId]),targets=ref([])
const rows=computed(()=>props.messages.filter(forwardable))
const selected=computed(()=>rows.value.filter(m=>chosen.value.includes(String(m.id))))
watch(rows,list=>{chosen.value=chosen.value.filter(id=>list.some(m=>String(m.id)===id))})
const mode=ref('全部会话'),keyword=ref(''),options=ref([]),loading=ref(false),error=ref('')
const size=ref(20),page=ref(1),total=ref(0)
const labels={discussion:'群聊',translation:'笔译',annotation:'标注',direct:'私聊',thread:'进账子会话'}
const actor=localStorage.getItem('user_id')
let timer,request,version=0,disposed=false,threads
const has=t=>targets.value.some(row=>row.key===t.key)
function toggle(t){
  if(!locked.value)targets.value=has(t)?targets.value.filter(row=>row.key!==t.key):[...targets.value,t]
}
function schedule(value){
  clearTimeout(timer)
  request?.abort()
  version++
  if(!value)query()
  else timer=setTimeout(query,400)
}
function query(){load(1)}
async function load(index){
  clearTimeout(timer)
  request?.abort()
  const current=++version,signal=(request=new AbortController()).signal
  loading.value=true;error.value='';options.value=[];page.value=index
  const offset=(index-1)*size.value
  try{
    if(mode.value==='进账子会话'){
      if(!threads){
        const data=await chatRequest('sessions/history',{params:{keyword:financeRoom,limit:100,groups_only:true},signal})
        const room=data.items.find(t=>t.kind==='discussion'&&t.title.trim()===financeRoom)
        const list=room?await api.get('/incoming-threads/'+room.projectId,{signal}):[]
        if(current!==version)return
        threads=list.filter(t=>t.client_id!==props.source.threadRef).map(t=>({
          kind:'thread',key:'thread:'+t.client_id,projectId:room.projectId,threadRef:t.client_id,
          receipt:t.receipt,rootId:String(t.id),title:t.payer,
          subtitle:[t.at?.slice(0,10),t.currency,t.amount,t.bank,t.transaction_no&&'第'+t.transaction_no+'笔'].filter(Boolean).join(' '),
        }))
      }
      const matches=threads.filter(t=>matchesSearchFields([t.title,t.subtitle],keyword.value))
      options.value=matches.slice(offset,offset+size.value);total.value=matches.length
    }else{
      const result=await chatRequest('sessions/history',{params:{keyword:keyword.value,offset,limit:size.value},signal})
      if(current!==version)return
      options.value=result.items.filter(t=>labels[t.kind] && (props.source.threadRef||t.kind!==props.source.kind||String(t.projectId)!==String(props.source.projectId)))
      total.value=result.total
    }
  }catch(e){if(current===version&&!signal.aborted)error.value=getLocalizedErrorMessage(e,'读取会话失败，请重新查询')}
  finally{if(current===version)loading.value=false}
}
const jobs=[],completed=ref(0),failures=ref([]),busy=ref(false),locked=ref(false)
function beforeClose(done){if(!busy.value)done()}
async function send(){
  if(busy.value||!actor||!selected.value.length||!targets.value.length)return
  busy.value=true
  if(!locked.value){
    for(const target of targets.value)for(const message of selected.value)jobs.push({target,message:{...message}})
    locked.value=true
  }
  failures.value=[]
  try{
    for(const job of jobs){
      if(job.done)continue
      const check=()=>{
        if(disposed||actor!==localStorage.getItem('user_id'))throw new Error('账号或会话已变化')
        if(!rows.value.some(m=>m.id===job.message.id&&m.content===job.message.content))throw new Error('原消息已变化，请重新选择')
      }
      try{
        await sendForward(job,props.source,check)
        job.done=true;completed.value++
      }catch(e){
        failures.value.push(job.target.title+' · '+forwardPreview(job.message).slice(0,24)+' — '+getLocalizedErrorMessage(e,'转发失败'))
        if(disposed||actor!==localStorage.getItem('user_id'))break
      }
    }
    if(completed.value===jobs.length){
      ElMessage.success('已转发至 '+targets.value.length+' 个会话')
      visible.value=false
    }
  }finally{busy.value=false}
}
onMounted(async()=>{
  query()
  await nextTick()
  const el=Array.from(timeline.value?.children||[]).find(el=>el.dataset.mid===props.initialId)
  if(el)timeline.value.scrollTop=el.offsetTop-timeline.value.clientHeight/2
})
onBeforeUnmount(()=>{disposed=true;clearTimeout(timer);request?.abort()})
</script>
<style scoped>
.forward-body{display:grid;grid-template-columns:1fr 1fr;gap:14px;height:min(480px,54dvh)}
section{display:flex;flex-direction:column;min-width:0;min-height:0;gap:8px}
section :deep(.el-pagination){flex-wrap:wrap;row-gap:4px}
.rows{position:relative;overflow:auto;flex:1;min-height:0;border:1px solid #dce5ef;border-radius:8px}
label{display:flex;align-items:flex-start;gap:8px;cursor:pointer;padding:10px;border-bottom:1px solid #edf1f6;overflow-wrap:anywhere}
label span{min-width:0}
label:hover,.picked,.active{background:#e9f3ff;color:#184d85}
small{display:block;color:#64748b}
.preview{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;white-space:pre-wrap}
.tools,.picked-list,.forward-footer{display:flex;align-items:center;gap:6px}
.tools button{border:1px solid #dce5ef;border-radius:6px;padding:5px 10px;cursor:pointer}
.picked-list,.forward-footer{flex-wrap:wrap}
.picked-list,.failures{max-height:8dvh;overflow:auto;overflow-wrap:anywhere}
.forward-footer span{margin-right:auto;font-size:12px}
.failures{width:100%;color:#b91c1c;text-align:left}
@media(max-width:620px){.forward-body{grid-template-columns:1fr;grid-template-rows:2fr 3fr;gap:8px;height:55dvh}}
</style>
