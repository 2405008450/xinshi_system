<template>
  <section class="assigned-incoming">
    <div class="heading">
      <button type="button" class="toggle-assignments" :aria-expanded="listOpen" @click="listOpen=!listOpen">
        <span aria-hidden="true">{{listOpen?'▼':'▶'}}</span>
        <strong>{{boss?'客户经理待核流水':'我的待核流水'}} · {{items.length}} 笔{{boss?'（按接收人计）':''}}</strong>
        <span>{{listOpen?'收起':'展开'}}</span>
      </button>
      <el-button link type="primary" :loading="loading" @click="load">刷新</el-button>
    </div>
    <div v-show="listOpen">
    <IncomingAssignmentHint/>
    <el-radio-group v-model="showMatched" size="small" aria-label="流水状态">
      <el-radio-button :value="false">待核流水 {{items.length}}</el-radio-button>
      <el-radio-button :value="true">已处理 {{matched.length}}</el-radio-button>
    </el-radio-group>
    <el-alert v-if="error" type="error" :title="error" :closable="false"/>
    <p v-else-if="!currentRows.length">{{loading?'正在加载…':showMatched?'暂无已处理流水':'暂无待核流水'}}</p>
    <p v-if="!showMatched&&matched.some(r=>r.filled_only)">
      <el-button link type="primary" @click="showMatched=true">{{[...new Set(matched.filter(r=>r.filled_only).map(r=>r.final.actor))].join('、')}} 已填写，查看处理结果</el-button>
    </p>
    <p v-if="noticeId&&!loading&&!error&&!showMatched&&!items.some(r=>r.notice_id===noticeId)">该通知下已无待核流水。
      <el-button v-if="matched.some(r=>r.notice_id===noticeId)" link type="primary" @click="showMatched=true">查看核对结果</el-button>
    </p>
    <component :is="boss?'details':'section'" v-for="group in groups" :key="group.id" :open="!boss||opened.has(group.id)"
      @toggle.self="$event.target.open?opened.add(group.id):opened.delete(group.id)">
      <summary v-if="boss">{{group.name}} · {{group.count}} 笔{{showMatched?'已处理':'待核流水'}} {{group.focus?'· 本次通知':''}}</summary>
      <section v-for="bank in group.banks" :key="bank.key">
        <h4>{{bank.name}} · {{bank.rows.length}} 笔</h4>
        <el-table :data="bank.rows" max-height="410" border size="small" :row-class-name="highlight">
          <el-table-column label="截图 / 笔次" width="140"><template #default="{row}">

            <IncomingOriginal :key="rowKey(row)" :row="row" compact/>
            <div v-if="row.notice_id===noticeId">本次通知</div>
          </template></el-table-column>
          <el-table-column v-if="!showMatched" label="通知回执" width="122"><template #default="{row}">
            <span v-if="row.acknowledged">已确认收到</span>
            <span v-else-if="row.readonly||(boss&&!row.own_assignment)">接收人未签收</span>
            <el-button v-else link type="primary" :disabled="signing" @click="sign(row)">确认收到整图</el-button>
          </template></el-table-column>
          <el-table-column label="交易时间" min-width="155"><template #default="{row}">{{formatBusinessDateTime(row.at)}}</template></el-table-column>
          <el-table-column label="付款户名 / 客户" min-width="165"><template #default="{row}">
            {{row.payer||'户名未提供'}}<IncomingPayerCandidate :row="row"/>
            <div>{{row.dispatch_reason}}</div>
          </template></el-table-column>
          <el-table-column v-if="!showMatched" label="结算单元 / 核对结果" min-width="244"><template #default="{row}">
            <IncomingResult :key="rowKey(row)" :row="row" :kind="row.review_kind||row.status"
              :on-candidate="canPick(row)?item=>matcher.start(row,null,item):undefined"
              :status="row.status==='仅金额匹配'?'需人工核对':row.match_status||row.status"/>
          </template></el-table-column>
          <el-table-column label="进账金额" min-width="120"><template #default="{row}">{{row.currency||'CNY'}} {{row.amount||row.possible_income||'待核实'}}<div v-if="!row.fingerprint">待核实</div></template></el-table-column>
          <el-table-column v-if="showMatched" label="核对结果" min-width="260"><template #default="{row}">
            <div v-if="row.match_status"><el-tag size="small" :type="row.match_status==='人工已核对'?'success':'info'">{{row.match_status}}</el-tag></div>
            <strong v-if="row.filled_only">{{row.final.actor}} 已填写 · 待核对入账</strong>
            <strong v-else-if="row.status==='新系统以前的项目'">{{row.label}} · 原表登记</strong>
            <strong v-else>{{row.label}} · {{stages[row.stage]||'已匹配'}}</strong>
            <div v-if="row.registration_review&&!row.filled_only">存疑匹配 · {{row.registration_review}}</div>
            <div>{{row.reviewer}} · {{formatBusinessDateTime(row.matched_at)}}</div>
            <div class="note">{{row.match_note}}</div>
          </template></el-table-column>
          <el-table-column v-else label="行政与财务部补充说明" min-width="220"><template #default="{row}">
            <div v-for="note in row.notes" :key="note.at" class="note">{{note.text}}<br/><small>{{note.author}} · {{formatBusinessDateTime(note.at)}}</small></div>
            <span v-if="!row.notes.length">-</span>
          </template></el-table-column>
          <el-table-column label="客户经理核对说明" min-width="238"><template #default="{row}">
            <details v-if="row.activity?.length">
              <summary>处理记录（{{row.activity.length}}）</summary>
              <div v-for="e in row.activity" :key="e.at" class="note">{{formatBusinessDateTime(e.at)}} · {{e.actor}} · {{e.action}} {{e.result}}</div>
            </details>
            <div v-for="move in row.transfers" :key="move.at" class="note">
              <b>{{move.from_name}} 转交给 {{move.to_name}}</b> · {{formatBusinessDateTime(move.at)}}<br/>{{move.note}}
            </div>
            <div v-if="row.final" class="note"><b>{{row.final.actor}} 已填写</b> · {{formatBusinessDateTime(row.final.at)}}<br/>{{row.final.text}}</div>
            <el-button v-if="row.thread_ref" link type="primary" @click="openThread(row)">打开子会话</el-button>
            <div v-for="reply in row.replies" :key="reply.at" class="note">{{reply.actor}} · {{formatBusinessDateTime(reply.at)}}<br/>{{reply.result}}</div>
            <template v-if="!showMatched&&!row.readonly">
              <el-input v-model="drafts[rowKey(row)]" type="textarea" :rows="2" maxlength="1000" show-word-limit placeholder="填写核实情况或待确认的问题" :disabled="sending.has(rowKey(row))"/>
              <div v-if="!row.final&&row.thread_ref">请先在子会话中沟通确认负责人。</div>
              <el-button link type="primary" :disabled="!drafts[rowKey(row)]?.trim()" :loading="sending.has(rowKey(row))" @click="replyTo(row)">提交说明</el-button>
              <div v-if="!row.final">
                <el-button type="primary" size="small" plain :disabled="!drafts[rowKey(row)]?.trim()||sending.has(rowKey(row))" @click="replyTo(row,true)">{{boss&&!row.own_assignment?'代为确认负责并填写':'确认负责并填写'}}</el-button>
              </div>
            </template>
          </template></el-table-column>
          <el-table-column v-if="!showMatched" label="操作" fixed="right" :width="190"><template #default="{row}">
            <div v-if="row.own_assignment&&!row.final" class="handoff">
              <el-popover title="转交待核流水" trigger="click" placement="left" :width="350" @show="prepareTransfer(row)">
                <template #reference><el-button link type="primary">转交</el-button></template>
                <div v-if="handoff.key===rowKey(row)" class="handoff-form">
                  <div>{{row.payer}} · {{row.currency||'CNY'}} {{row.amount}}</div>
                  <el-select v-model="handoff.recipient" :teleported="false" filterable placeholder="客户部、销售部在职人员">
                    <el-option v-for="p in handoff.people" :key="p.id" :label="p.name+'（'+p.account+'）'" :value="p.id"/>
                  </el-select>
                  <el-input type="textarea" v-model="handoff.note" maxlength="1000" placeholder="转交说明（选填）"/>
                  <small>转交后由对方处理，行政与财务部同步收到通知。</small>
                  <small v-if="row.thread_ref">接收人将加入内部财务群，可查看群内历史消息和流水截图。</small>
                  <el-button type="primary" :disabled="!handoff.recipient" :loading="sending.has(rowKey(row))" @click="transfer(row)">确认转交</el-button>
                </div>
              </el-popover>
              <IncomingThreadStart assigned :key="rowKey(row)" :row="row" @sent="saved"/>
            </div>
            <span v-if="row.readonly">仅查看</span>
            <template v-else>
            <span v-if="row.refund_review">请核实是否需要退回定金</span>
            <span v-else-if="row.thread_ref&&!row.final&&!boss">可在交叉匹配明细中确认关联，或先确认负责</span>
            <span v-else-if="row.dispatch_reason==='户名识别不一致'">请先对照原图核实户名</span>
            <span v-else-if="(row.thread_ref||row.dispatch_reason)&&!row.assigned_client&&!row.registered_link">可在交叉匹配明细中确认关联，或由行政与财务部指定客户</span>
            <template v-else-if="row.registered_link">
              <div><el-button link type="primary" @click="confirmLink(row)">确认关联</el-button></div>
              <el-button link type="primary" @click="matcher.start(row)">人工匹配和调整</el-button>
            </template>
            <template v-else>
              <el-button link type="primary" @click="matcher.start(row)">{{boss?'代为匹配':'人工匹配'}}</el-button>
            </template>
            <IncomingLegacyProject v-if="(!row.thread_ref||row.final||boss)&&row.status==='客户无项目'" :key="[row.receipt,row.image,row.line,row.manager_id,row.fingerprint].join('/')" :row="row" @saved="saved" @refresh="load"/>
            </template>
          </template></el-table-column>
        </el-table>
      </section>
    </component>
    </div>
    <IncomingReview ref="matcher" assigned :assigned-rows="items" :entries="empty" :accounts="accounts" :keys="empty" @saved="saved" @refresh="load"/>
    <DraggableFormDialog v-model="threadVisible" title="进账子会话" width="min(600px, calc(100vw - 32px))"
      top="5vh" append-to-body destroy-on-close help-scope="none" :close-on-click-modal="false">
      <div v-if="threadVisible" class="single-thread">
        <FinanceThreadPane :key="thread.ref" active :room="thread.room" :target="thread.message"
          :standalone="thread" @open-group="openGroup" @close="threadVisible=false"/>
      </div>
    </DraggableFormDialog>
  </section>
</template>
<script setup>
import {h,computed,defineAsyncComponent,onBeforeUnmount,reactive,ref} from 'vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import api from '@/api'
import {ElMessage,ElMessageBox} from 'element-plus'
import IncomingOriginal from './IncomingOriginal.vue'
import IncomingResult from './IncomingResult.vue'
import IncomingPayerCandidate from './IncomingPayerCandidate.vue'
import {openFinanceThread} from '@/utils/financeThreads'
import {reviewVersion} from '@/utils/incomingAccounts'
import {useIncomingSync} from '@/composables/useIncomingSync'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import IncomingLegacyProject from './IncomingLegacyProject.vue'
import IncomingThreadStart from './IncomingThreadStart.vue'
import IncomingReview from './IncomingReview.vue'
import IncomingAssignmentHint from './IncomingAssignmentHint.vue'

const props=defineProps({noticeId:String,active:{type:Boolean,default:true}})
const emit=defineEmits(['saved'])
const items=ref([]),boss=ref(false),opened=reactive(new Set()),matcher=ref(),empty=[]
const stages={deposit:'定金',mid:'进度款',final:'尾款',full:'全款'}
const matched=ref([]),showMatched=ref(false)
const listOpen=ref(true)
const currentRows=computed(()=>showMatched.value?matched.value:items.value)
const loading=ref(false),error=ref('')
const accounts=computed(()=>Object.fromEntries(items.value.map(r=>[r.account,{name:r.bank}])))
const highlight=({row})=>row.notice_id===props.noticeId?'notice-row':''
const groups=computed(()=>{
  const grouped=new Map()
  for(const row of currentRows.value){
    const id=row.manager_id
    if(!grouped.has(id))grouped.set(id,{id,name:row.manager,banks:new Map(),count:0,focus:false})
    const group=grouped.get(id)
    group.count++
    if(!group.banks.has(row.account))group.banks.set(row.account,{key:row.account,name:row.bank,rows:[]})
    const bank=group.banks.get(row.account)
    bank.rows.push(row)
    if(row.notice_id===props.noticeId)group.focus=bank.focus=true
  }
  const first=(a,b)=>Number(!!b.focus)-Number(!!a.focus)
  for(const group of grouped.values())for(const bank of group.banks.values()){
    bank.rows.sort((a,b)=>Number(b.notice_id===props.noticeId)-Number(a.notice_id===props.noticeId))
  }
  return [...grouped.values()].sort(first).map(g=>({...g,banks:[...g.banks.values()].sort(first)}))
})
const drafts=reactive({}),sending=reactive(new Set())
const rowKey=row=>[row.receipt,row.image,row.line,row.manager_id,row.assignment_token||row.fingerprint].join('/')
const endpoint=row=>['/incoming-assignments',row.receipt,row.image,row.line].join('/')
const canPick=row=>!row.readonly&&!row.refund_review&&row.dispatch_reason!=='户名识别不一致'
const handoff=ref({})
async function prepareTransfer(row){
  const key=rowKey(row)
  handoff.value={key,people:[],recipient:'',note:''}
  try{
    const people=await api.get('/incoming-assignments/transfer-options')
    if(handoff.value.key===key)handoff.value.people=people
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'读取转交名单失败'))}
}
async function transfer(row){
  const key=rowKey(row)
  if(sending.has(key)||handoff.value.key!==key)return
  sending.add(key)
  try{
    const {recipient,note}=handoff.value
    await api.post(endpoint(row)+'/transfer',{recipient,note,fingerprint:row.assignment_token},{retry:false})
    ElMessage.success('已转交并通知接收人')
    saved()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'转交失败'))}
  finally{sending.delete(key)}
}
const FinanceThreadPane=defineAsyncComponent(()=>import('../chat/FinanceThreadPane.vue'))
const threadVisible=ref(false),thread=ref(null)
let locating
async function openThread(row){
  locating?.abort()
  const controller=locating=new AbortController()
  try{
    const result=await api.get('/incoming-threads/locate/'+row.thread_ref,{params:{uid:row.receipt},signal:controller.signal})
    if(controller.signal.aborted)return
    thread.value={...result,ref:row.thread_ref,uid:row.receipt}
    threadVisible.value=true
  }catch(e){if(!controller.signal.aborted)ElMessage.error(getLocalizedErrorMessage(e,'无法打开子会话'))}
}
async function openGroup(){
  try{
    await openFinanceThread(thread.value)
    threadVisible.value=false
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'无法打开内部财务群'))}
}
async function replyTo(row,final=false){
  const key=rowKey(row),text=drafts[key]?.trim()
  if(!text||sending.has(key))return
  sending.add(key)
  try{
    if(final)await ElMessageBox.confirm((boss.value&&!row.own_assignment
      ?'确认由 '+row.manager+' 负责这笔进账，你将作为实际填写人记录。'
      :'由你负责这笔进账，其他参与人将看到你已填写。')+'本次仅记录核对结论，不会新增收款。','确认负责并填写',{modalClass:'incoming-review-confirm'})
    await api.post(endpoint(row)+(final?'/finish':'/reply'),{text,fingerprint:row.assignment_token||row.fingerprint},{params:{manager_id:row.manager_id},retry:false})
    delete drafts[key]
    ElMessage.success(final?'已确认负责并同步填写结果':'核对说明已同步')
    saved()
  }catch(e){
    if(e!=='cancel'&&e!=='close')ElMessage.error(getLocalizedErrorMessage(e,'提交失败'))
    if([403,409].includes(e.response?.status??e.status))void load()
  }
  finally{sending.delete(key)}
}
function registrationText(link){
  const date=link.end_date&&link.end_date!==link.start_date?[link.start_date,link.end_date].join(' 至 '):link.start_date
  return [link.method,link.stage_label,[link.currency,link.amount].filter(Boolean).join(' '),date].filter(Boolean).join(' · ')
}
async function confirmLink(row){
  try{
    const info=row.binding_preview
    let bind=!!info?.alias&&!info.warning
    const message=h('div',[
      h('p',[row.current_label,registrationText(row.registered_link),'确认后保留原付款，不重复入账。'].join(' · ')),
      info?.warning?h('p',{role:'alert'},info.warning):bind?h('label',[
        h('input',{type:'checkbox',checked:true,onChange:e=>{bind=e.target.checked}}),
        '绑定支付账户名 '+info.alias+' → '+info.name+'，同一收款账户后续可自动核对'
      ]):null
    ])
    const {value}=await ElMessageBox.prompt(message,'确认现有关联',{
      modalClass:'incoming-review-confirm',
      confirmButtonText:'确认关联',cancelButtonText:'取消',inputType:'textarea',inputValue:drafts[rowKey(row)]||row.final?.text||'',inputPlaceholder:'请填写确认原付款登记的依据',
      inputValidator:v=>!v?.trim()?'请填写人工匹配说明':v.length<=1000||'匹配说明不能超过1000字'
    })
    const result=await api.post(endpoint(row)+'/confirm',{version:reviewVersion(row),match_note:value.trim(),bind_payer:bind},{params:{fingerprint:row.assignment_token,manager_id:row.manager_id},retry:false})
    if(result.binding_warning)ElMessage.warning(result.binding_warning)
    delete drafts[rowKey(row)]
    saved()
  }catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(getLocalizedErrorMessage(e,'确认失败，请刷新核实'))}
}
const signing=ref(false)
let request,viewed=false
async function receipt(row,action){
  return api.post('/incoming-assignments/'+row.receipt+'/'+row.image+'/receipt/'+action,{}, {retry:false})
}
async function sign(row){
  signing.value=true
  try{
    const result=await receipt(row,'ack')
    ElMessage.success('已确认收到该截图下的 '+result.count+' 笔待核流水')
    await load()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'回执提交失败'))}
  finally{signing.value=false}
}
async function fetchInbox(){
  const current=request=new AbortController()
  loading.value=true
  try{
    const data=await api.get('/incoming-assignments',{signal:current.signal,savedSync:false})
    if(current.signal.aborted)return
    error.value=''
    items.value=data.items
    matched.value=data.matched||[]
    boss.value=data.supervisor||data.observer
    const currentNotice=props.noticeId&&items.value.find(row=>row.notice_id===props.noticeId)
    if(props.noticeId&&!currentNotice&&matched.value.some(row=>row.notice_id===props.noticeId))showMatched.value=true
    if(currentNotice?.own_assignment&&!viewed){
      viewed=true
      receipt(currentNotice,'view').catch(()=>{viewed=false})
    }
  }catch(e){
    if(!current.signal.aborted){if([401,403].includes(e.response?.status)){items.value=[];matched.value=[]}error.value=getLocalizedErrorMessage(e,'待核流水加载失败')}
  }finally{if(!current.signal.aborted)loading.value=false}
}
function saved(){void load();emit('saved')}
const load=useIncomingSync(fetchInbox,()=>props.active)
onBeforeUnmount(()=>{request?.abort();locating?.abort()})
</script>
<style scoped>
.single-thread{display:flex;height:min(720px,calc(85vh - 96px));min-height:0}
.handoff{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:6px}
.handoff-form{display:grid;gap:10px;max-width:100%}
.heading{display:flex;gap:16px;align-items:center}
.toggle-assignments{display:flex;align-items:center;gap:6px;cursor:pointer;border:0;background:none;color:inherit;font:inherit;padding:4px 0;text-align:left}
.toggle-assignments span{font-size:13px;color:var(--el-color-primary)}
.assigned-incoming{padding:8px 0;min-width:0}
details{margin-top:8px}
summary,h4{padding:10px;background:#f1f5f9;margin:6px 0}
summary{cursor:pointer;font-weight:600}
.note{white-space:pre-wrap;overflow-wrap:anywhere}
small{color:#64748b}
:deep(.notice-row){--el-table-tr-bg-color:#eef6ff}
</style>
