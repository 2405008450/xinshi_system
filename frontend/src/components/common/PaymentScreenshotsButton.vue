<template>
    <div ref="body" v-loading="loading">
      <el-alert v-if="error" type="error" :title="error" :closable="false">
        <el-button link type="primary" :disabled="loading" @click="config.groups?loadEntries():open()">重新加载</el-button>
      </el-alert>
      <div v-if="config.groups" class="receipt-actions">
        <el-button plain type="primary" :loading="querying||paidLoading" :disabled="loading||dispatching"
          @click="loadEntries(undefined,{live:true})">查询最新匹配情况</el-button>
        <el-button v-if="config.can_confirm" :loading="dispatching" :disabled="loading||querying||paidLoading"
          @click="dispatchPending">补发待核通知</el-button>
        <span>{{liveResults?'已查询当前客户资料和覆盖历史':'当前显示已保存的流水。查询最新匹配情况可查看覆盖历史、当前负责人和同额候选。'}}</span>
      </div>
      <p v-if="processingAccount" role="status">{{processingAccount.name}} 正在处理。{{processingAccount.uploading?'可继续向该账户添加截图。':'请等待本次提取完成。'}}</p>
      <p v-if="paidLoading">正在查询已付全款记录和同额候选…</p>
      <el-alert v-if="paidError" type="warning" :title="paidError" :closable="false"/>
      <p>四类项目共用，按收款账户长期保存。多张截图依次处理，同名文件不重复接收。优先继续提取未完成的截图，没有未完成截图时可再次提取最近存档。其他截图可在历史记录中选择。备注自动保存。</p>
        <el-tabs v-model="group" class="app-secondary-tabs">
          <el-tab-pane v-for="(items,title) in config.groups" :key="title" :label="title" :name="title">
            <details class="receipt-panel incoming-group-summary">
              <summary>进账汇总</summary>
              <IncomingReview v-bind="shared" :keys="Object.keys(items)" v-on="events"/>
            </details>
            <details v-for="a in Object.keys(items).map(k=>accounts[k])" :key="a.key" data-dialog-field-search-group>
              <summary data-dialog-field-search-group-title>{{ a.name }}</summary>
              <details class="receipt-panel">
              <summary>进账截图</summary>
              <AppForm :model="a" label-position="top" data-auto-draft="off">
                <el-form-item :label="'信实收款截图及备注 · '+a.name">
                  <ScreenshotInput v-model="a.content" @update:model-value="queueSave(a)" allow-screenshots images-only queue-uploads
                    @queue-files="files=>enqueue(a,files)" :upload-only="a.uploading" type="textarea" :rows="2" :maxlength="20000"
                    :readonly="!config.can_write || (a.busy&&!a.uploading) || !!(processingAccount&&processingAccount.key!==a.key)" placeholder="拖入或粘贴截图，可填写备注"
                    />
                </el-form-item>
              </AppForm>
              <ReceiptUploadStatus v-if="a.queue" :queue="a.queue"
                :stage="a.queue.image ? stages[progress[jobKey(a.key,a,a.queue.image)]?.phase] : '上传并保存截图'"
                @control="action=>controlUpload(a,action)"/>
              <div class="receipt-actions">
                <el-button type="primary" plain :aria-expanded="!!a.historyOpen" @click="toggleHistory(a)">历史记录</el-button>
                <el-button v-if="config.can_write" type="primary"
                  :disabled="a.busy||a.uploading||a.loadingFiles"
                  @click="repeatLatest(a)">{{unfinished(a).length?'继续提取未完成截图':'再次提取'}}</el-button>
                <span v-if="unfinished(a).length&&!a.uploading" role="status">未完成 {{unfinished(a).length}} 张 · {{a.results._upload_names?.[unfinished(a)[0]]||shortId(unfinished(a)[0])}}</span>
                <span v-if="a.loadingFiles" role="status">正在加载本账户存档列表…</span>
                <span v-else-if="a.latest">最近存档 · {{formatBusinessDateTime(a.latest.archived_at)}} · 文件 {{shortId(a.latest.image)}}</span>
                <span v-else-if="a.history&&!a.historyError">暂无可提取的存档</span>
                <span v-if="a.historyTotal">共 {{a.historyTotal}} 组存档</span>
              </div>
              <div v-if="a.historyError" class="warning">{{a.historyError}} <el-button link type="primary" @click="history(a)">重新加载</el-button></div>
              <p v-if="a.activeJob&&progress[a.activeJob]" role="status" class="ocr-status">{{progressLabel(a.activeJob)}}</p>
              <div v-for="(id,i) in screenshotIds(a.content)" :key="id">
                截图 {{ i+1 }} {{a.results._upload_names?.[id]||''}}
                <span v-if="!a.uploading&&progress[jobKey(a.key,a,id)]" role="status" class="ocr-status">{{progressLabel(jobKey(a.key,a,id))}}</span>
                <el-button v-else-if="isTable(a.results[id]) || (a.results[id] && !a.busy)" type="primary" link @click="preview(a.key,a,id)">{{ isTable(a.results[id]) ? completed(a.results[id]) : '还原原表' }}</el-button>
                <el-button v-else-if="config.can_write" link :disabled="a.busy||a.uploading" @click="save(a,id)">重新读取</el-button>
                <el-button v-if="config.can_write && isTable(a.results[id])" link type="primary" :disabled="a.busy||a.uploading" @click="repeat(a,a,id)">再次提取</el-button>
                <el-button v-if="config.can_write" link type="danger" :disabled="a.busy||a.uploading||a.saved!==a.content" @click="removeImage(a,a,id)">删除</el-button>
              </div>
              <el-alert v-if="a.error" type="warning" :title="a.error" :closable="false"/>
              <p v-if="a.feedback" role="status" class="receipt-feedback">{{a.feedback}}</p>
              <IncomingNoticeGroup v-if="a.duplicates?.length" :key="a.feedbackKey" title="已入账，本次未重复入账"
                :items="a.duplicates" v-slot="{ item }">{{duplicateText(item)}}</IncomingNoticeGroup>
              <IncomingNoticeGroup v-if="a.possibleDuplicates?.length" :key="'possible-'+a.feedbackKey" title="同额结算单元已有付款，请人工核实"
                :items="a.possibleDuplicates" v-slot="{ item }">{{duplicateText(item)}}</IncomingNoticeGroup>
              <div v-if="a.historyOpen" class="history" v-loading="a.loadingFiles">
                <p v-if="!a.loadingFiles&&!a.historyError&&!historyRows[a.key]?.length">暂无历史记录</p>
                <article v-for="event in historyRows[a.key]" :key="event.key" class="event">
                  <header>
                    <strong>{{event.action}}<template v-if="event.matching?.automatic&&event.action!=='匹配'"> → 自动匹配</template></strong>
                    <span>{{formatBusinessDateTime(event.at)}} · {{event.actor||'历史记录'}} · 文件 {{event.filename||shortId(event.image)}}</span>
                    <span v-if="event.deleted">文件已删除</span>
                    <span v-else-if="event.draft">待存档</span>
                    <span v-if="event.groupSize>1">同组上传 {{event.groupSize}} 份</span>
                    <template v-if="event.file">
                      <el-button type="primary" link :disabled="a.busy" @click="preview(a.key,event.file,event.image)">
                        {{isTable(event.file.results[event.image])?'查看原表':'还原原表'}}
                      </el-button>
                      <el-button v-if="config.can_write" link type="primary" :disabled="a.busy||a.uploading||a.loadingFiles"
                        @click="repeat(a,event.file,event.image)">再次提取</el-button>
                      <el-button v-if="config.can_confirm&&automaticAccounts.includes(a.key)" link type="primary"
                        :disabled="a.busy||a.uploading||a.loadingFiles" @click="repeat(a,event.file,event.image,true)">匹配</el-button>
                      <el-button v-if="config.can_write" link type="danger" :disabled="a.busy||a.uploading||a.loadingFiles"
                        @click="removeImage(a,event.file,event.image)">删除</el-button>
                    </template>
                    <el-button v-else-if="isTable(event.table)&&!event.deleted" link type="primary"
                      @click="preview(a.key,{id:event.receipt,content:event.reference,results:{[event.image]:event.table},snapshot:true},event.image)">查看本次提取</el-button>
                  </header>
                  <p v-if="event.file?.note">备注 {{event.file.note}}</p>
                  <p v-if="event.file?.confirmed_name">确认人 {{event.file.confirmed_name}} · {{formatBusinessDateTime(event.file.confirmed_at)}}</p>
                  <div v-if="event.error" class="warning">{{event.error}}</div>
                  <div v-if="event.protected">旧版记录 · 该次仅存档，未匹配</div>
                  <div v-if="event.linked">保留 {{event.linked}} 条关联记录</div>
                  <div v-if="event.action==='整批删除'">提取时间 {{formatBusinessDateTime(event.extracted_at)}} · 删除 {{event.removed}} 行 · 撤销 {{event.unmatched}} 笔匹配</div>
                  <div v-if="!event.protected&&(event.counts||event.matching)">{{checkSummary(event)}}</div>
                  <p v-if="event.file?.manual_excluded" class="warning">当前结果已人工剔除 {{event.file.manual_excluded}} 笔。点击“再次提取”会重新核对新流水，原剔除操作保留在历史中。</p>
                  <IncomingNoticeGroup v-if="event.duplicate_payments?.length" title="已入账，本次未重复入账"
                    :items="event.duplicate_payments" v-slot="{ item }">{{duplicateText(item)}}</IncomingNoticeGroup>
                  <IncomingNoticeGroup v-if="event.possible_duplicates?.length" title="同额结算单元已有付款，请人工核实"
                    :items="event.possible_duplicates" v-slot="{ item }">{{duplicateText(item)}}</IncomingNoticeGroup>
                  <details v-if="event.overwrites?.length" class="overwrites">
                    <summary>覆盖明细（{{event.overwrites.length}} 笔）</summary>
                    <div v-for="(record,i) in event.overwrites" :key="i">
                      <div>{{record.transaction_no?'本次第'+record.transaction_no+'笔覆盖':record.line?'本次覆盖':'本次未识别到'}}原文件 {{shortId(record.previous_image)}}{{record.before?.transaction_no?' · 第'+record.before.transaction_no+'笔':''}}
                        <span v-if="record.previous_receipt"> · 原存档 {{shortId(record.previous_receipt)}}</span>
                      </div>
                      <div>覆盖前 · <IncomingPartyDetails v-if="record.before" :row="record.before"/> {{previousText(record.before)}}</div>
                      <div v-if="record.cells?.length">原表内容 · {{record.cells.map(c=>c.text||'—').join(' ｜ ')}}</div>
                    </div>
                  </details>
                </article>
                <el-button v-if="a.more" link type="primary" :disabled="a.loadingFiles" @click="history(a,a.history.length)">加载更多</el-button>
              </div>
              </details>
              <details class="receipt-panel">
                <summary>绑定支付账户名（{{bindings[a.key]?.length||0}}）</summary>
                <p v-if="!bindings[a.key]?.length">暂无绑定</p>
                <article v-for="b in bindings[a.key]" :key="b.receipt+b.image+':'+b.line">
                  <strong>{{b.alias}} → {{b.name}}</strong> <span v-if="b.number">对方账号 {{b.number}}</span>
                  <div>来源截图 {{shortId(b.image)}}<span v-if="b.transaction_no"> · 第{{b.transaction_no}}笔</span> · {{formatBusinessDateTime(b.at)}} · {{b.currency}} {{b.amount}}</div>
                  <div>{{b.project}} · {{b.payment?'关联已有付款':'登记收款'}}</div>
                  <div>{{b.actor}} · {{formatBusinessDateTime(b.confirmed_at)}} · {{b.note}}</div>
                </article>
              </details>
              <details class="receipt-panel" @toggle.self="revealReview">
                <summary>进账核对 · {{entries.filter(r=>r.account===a.key&&r.line&&!r.archived_override).length}} 笔</summary>
                <p v-if="unfinished(a).length&&!a.uploading" role="status">有 {{unfinished(a).length}} 张截图尚未完成提取，请在「进账截图」中继续提取。</p>
                <IncomingReview v-bind="shared" :keys="[a.key]" v-on="events"/>
                <template v-if="!automaticAccounts.includes(a.key)">
                  <p>本账户请人工核对。点击截图查看原图和识别结果。</p>
                  <el-button v-for="(id,i) in screenshotIds(a.content)" :key="id" :disabled="!isTable(a.results[id])" link type="primary" @click="preview(a.key,a,id)">核对截图 {{i+1}}</el-button>
                </template>
              </details>
            </details>
          </el-tab-pane>
          <el-tab-pane label="核对汇总" name="summary" lazy>
            <template v-if="config.can_supervise&&group==='summary'">
              <el-button v-if="!showAssignments" plain @click="showAssignments=true">查询客户经理待核流水</el-button>
              <IncomingAssignments v-else :active="assignmentsActive" @saved="events.saved()"/>
            </template>
            <IncomingReview v-if="group==='summary'" v-bind="shared" :keys="Object.keys(accounts)" :groups="config.groups" v-on="events" summary/>
          </el-tab-pane>
        </el-tabs>
    <DraggableFormDialog v-model="view" title="进账截图与原表还原" append-to-body width="min(1280px, calc(100vw - 32px))" top="5vh" class="receipt-book" @closed="release">
      <div class="comparison">
        <div><strong>信实收款截图</strong><img :src="url" alt="信实收款截图"/></div>
        <div v-if="reading||failure" class="result">
          <strong>原表还原</strong>
          <p v-if="reading" role="status">{{progressLabel(previewJob)}}</p>
          <el-alert v-else :title="failure" type="warning" :closable="false"/>
        </div>
        <IncomingSourceTable v-else-if="table" :table="table" :line-map="lineMap" :focus-line="focusLine"
          :can-confirm="config.can_confirm" :updating="updating" @toggle-line="toggleLine" />
      </div>
    </DraggableFormDialog>
    </div>
</template>
<script setup>
import IncomingAssignments from './IncomingAssignments.vue'
import IncomingReview from './IncomingReview.vue'
import IncomingSourceTable from './IncomingSourceTable.vue'
import '@/styles/secondaryTabs.css'
import IncomingNoticeGroup from './IncomingNoticeGroup.vue'
import {ref,computed,onMounted,onBeforeUnmount,provide} from 'vue'
import {subscribe} from '@/utils/realtimeSocket'
import {createIncomingMatchQueue} from '@/utils/incomingMatchQueue'
import {ElMessage,ElMessageBox,ElNotification} from 'element-plus'
import api from '@/api'
import {acknowledgeUnsavedModel} from '@/utils/windowUnsavedState'
import ReceiptUploadStatus from './ReceiptUploadStatus.vue'
import {newUploadQueue,enqueueScreenshots,applyUploadHistory,releaseUpload,waitForUpload,readQueuedImage} from '@/utils/receiptUploadQueue'
import {recoverReceipt,uncertainResponse} from '@/utils/receiptOperation'
import {uploadEditorScreenshot} from '@/utils/uploadEditorScreenshot'
import {insertScreenshot,screenshotIds} from '@/utils/screenshotReferences'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import ScreenshotInput from './ScreenshotInput.vue'
import IncomingPartyDetails from './IncomingPartyDetails.vue'
import {automaticAccounts,reviewVersion} from '@/utils/incomingAccounts'
import {sourceTableRequest} from '@/utils/incomingSourceRow'

defineProps({assignmentsActive:{type:Boolean,default:true}})
const change=ref(0),emit=defineEmits(['saved','statement','price'])
const entries=ref([])
const bindings=computed(()=>{
  const groups={}
  for(const row of entries.value){
    const b=row.payer_binding
    if(!b||row.archived_override||row.excluded||row.reason||row.target?.key!==b.unit)continue
    ;(groups[row.account]??=[]).push(b)
  }
  return groups
})
const matchQueue=createIncomingMatchQueue((...args)=>api.post(...args))
provide('incomingMatchQueue',matchQueue)
const retryRunning=ref(false)
provide('incomingRetryRunning',retryRunning)
onBeforeUnmount(matchQueue.reset)
const amountMatches=ref({}),paidLoading=ref(false),paidError=ref('')
const shared=computed(()=>({entries:entries.value,amountMatches:amountMatches.value,accounts:accounts.value,admin:config.value.can_confirm,canReviewLine:config.value.can_review_line===true,revision:change.value}))
const events={preview:showSource,statement:r=>emit('statement',r),price:r=>emit('price',r),refresh:loadEntries,saved:(batch,changedUnit)=>{
  change.value++
  emit('saved')
  void loadEntries(changedUnit)
  if(batch){
    const a=accounts.value[batch.account]
    if(a.id===batch.receipt){
      a.revision=batch.revision
      void refreshDraftEvents(a)
    }
    void reloadHistory(a)
  }
}}
const showAssignments=ref(false),querying=ref(false),liveResults=ref(false),dispatching=ref(false)
let seq=0
let noticeRequest, listRequest
onBeforeUnmount(()=>{visible.value=false;seq++;listRequest?.abort();noticeRequest?.abort()})
async function loadPaid(){
  noticeRequest?.abort()
  const request=noticeRequest=new AbortController()
  paidLoading.value=true
  paidError.value=''
  try{
    const result=await api.get(base+'/reconciliation/paid-notices',{params:{include_amount:true},signal:request.signal,timeout:120000})
    if(!request.signal.aborted&&noticeRequest===request){
      amountMatches.value=result.amount_matches??{}
    }
  }catch(e){if(!request.signal.aborted&&noticeRequest===request)paidError.value=getLocalizedErrorMessage(e,'已付全款记录和同额候选查询失败，请刷新')}
  finally{if(!request.signal.aborted&&noticeRequest===request)paidLoading.value=false}
}
function refreshPayments(){
  // 付款登记只影响候选和提示，替换流水列表会关闭正在使用的匹配面板。
  matchQueue.reset()
  change.value++
  noticeRequest?.abort()
  paidLoading.value=false
  amountMatches.value={}
  liveResults.value=false
}
async function loadEntries(changedUnit,{background=false,live=false}={}){
  if(background&&listRequest)return
  listRequest?.abort()
  const request=listRequest=new AbortController()
  const id=++seq
  querying.value=live
  if(!background){
    error.value=''
    noticeRequest?.abort()
    amountMatches.value={}
    paidLoading.value=false
    paidError.value=''
  }
  try{
    const list=await api.get(base+'/gz_gf/incoming',{params:live?{include_overwritten:true}:{saved_only:true},timeout:live?120000:30000,signal:request.signal,retry:false})
    if(id===seq){
      error.value=''
      if(background&&JSON.stringify(entries.value)===JSON.stringify(list))return
      if(live||changedUnit)matchQueue.refresh(list,changedUnit)
      else matchQueue.reset()
      entries.value=list
      liveResults.value=live
      if(live&&list.some(r=>!r.archived_override&&r.fingerprint&&!r.excluded)){
        void loadPaid()
      }else{
        noticeRequest?.abort()
        paidLoading.value=false
        amountMatches.value={}
      }
    }
  }catch(e){if(id===seq&&!request.signal.aborted)error.value='进账核对记录加载失败，'+getLocalizedErrorMessage(e,'请重新加载')}
  finally{if(listRequest===request){listRequest=null;querying.value=false}}
}
async function dispatchPending(){
  if(dispatching.value)return
  try{await ElMessageBox.confirm('将检查所有账户的待核流水，并向相关负责人补发通知。确认继续？','补发待核通知')}catch{return}
  dispatching.value=true
  try{
    const result=await api.post('/incoming-assignments/dispatch',{}, {timeout:120000,retry:false})
    if(visible.value){
      ElMessage.success('已发送 '+result.sent+' 条通知')
      if(result.updated)await loadEntries()
    }
  }catch(e){if(visible.value)ElMessage.warning(getLocalizedErrorMessage(e,'待核流水通知发送失败'))}
  finally{dispatching.value=false}
}
onMounted(open)
// 仅在收到核对变更时同步已保存结果。连接、重新聚焦及定时器均不发起查询。
const unsubscribe=subscribe('incoming_assignments_changed',()=>{
  if(visible.value&&!loading.value&&!retryRunning.value)void loadEntries(undefined,{background:true})
})
onBeforeUnmount(unsubscribe)
defineExpose({close,refreshPayments})
const base='/finance-payment-screenshots'
const visible=ref(false), loading=ref(false), error=ref(''), config=ref({}), group=ref(''), accounts=ref({}), body=ref()
const view=ref(false),url=ref(''),table=ref(null),reading=ref(false),failure=ref('')
function blank(){return {content:'',saved:'',results:{},id:null,revision:0,error:'',busy:false,uploading:false}}
async function open(){
  visible.value=true

  loading.value=true
  error.value=''
  config.value={}
  accounts.value={}
  try{
    const data=await api.get(base,{timeout:30000})
    for(const items of Object.values(data.groups))for(const [key,name] of Object.entries(items)){
      const record=data.drafts[key]
      accounts.value[key]={key,name,...blank(),...record,saved:record?.content||''}
    }
    group.value=Object.keys(data.groups)[0]
    config.value=data
    await loadEntries()
  }catch(e){error.value=getLocalizedErrorMessage(e,'进账截图加载失败')}
  finally{loading.value=false}
}
async function close(done){
  const entries=Object.values(accounts.value)
  if(loading.value || entries.some(a=>a.uploading||a.busy))return ElMessage.info('请等待上传、保存或读取完成')
  await Promise.all(entries.filter(a=>a.saved!==a.content).map(a=>save(a)))
  if(entries.some(a=>a.saved!==a.content)){
    try{await ElMessageBox.confirm('有未保存的修改，确定放弃并关闭？')}catch{return}
  }
  done()
}
const processingAccount=computed(()=>Object.values(accounts.value).find(a=>a.uploading||a.processing))
function processingElsewhere(a){
  const current=processingAccount.value
  if(!current||current.key===a.key)return false
  ElMessage.info(current.name+' 正在处理，请完成后再手动操作本张截图')
  return true
}
const timers=new Map()
onBeforeUnmount(()=>timers.forEach(timer=>clearTimeout(timer)))
function queueSave(a){
  clearTimeout(timers.get(a.key))
  timers.set(a.key,setTimeout(()=>{
    if(!a.busy&&!a.uploading&&a.saved!==a.content)void save(a)
  },650))
}
function enqueue(a,files){
  if(!config.value.can_write||processingElsewhere(a))return
  if(a.queue?.running){
    if(a.queue.stopped)return ElMessage.info('正在停止，请稍后重新添加截图')
    enqueueScreenshots(a.queue,files)
    return
  }
  if(a.busy)return ElMessage.info('请等待当前操作完成后添加截图')
  a.queue=newUploadQueue()
  a.queue.batchId=globalThis.crypto?.randomUUID?.()
  enqueueScreenshots(a.queue,files)
  if(!a.queue.pending.length){a.queue.running=false;return}
  void runQueue(a,a.queue)
}
let disposed=false
onBeforeUnmount(()=>{
  disposed=true
  for(const a of Object.values(accounts.value))if(a.queue?.running)releaseUpload(a.queue,'stop')
})
async function controlUpload(a,action){
  const q=a.queue
  if(!q?.running||q.controlling||q.stopped||q.deleting)return
  if(action==='resume'){
    q.message=''
    releaseUpload(q,'resume')
    return
  }
  const current=q.current,wasPaused=q.paused
  q.controlling=true
  q.paused=true
  q.message=''
  try{
    if(q.reading&&!q.interrupted){
      const endpoint=[base,a.key,a.id,'ocr',q.image,'interrupt'].join('/')
      q.interrupting=api.post(endpoint,null,{params:{revision:a.revision,action:action==='stop'?'stop':'pause'},retry:false}).then(result=>{
        a.revision=result.revision
        q.interrupted=true
      }).catch(e=>{
        q.message=getLocalizedErrorMessage(e,'未能中止当前识别，请核实最新记录')
        releaseUpload(q,action==='stop'?'stop':'resume')
      })
      await q.interrupting
    }
    if(action==='stop'){releaseUpload(q,'stop');return}
    if(action!=='delete'||!q.paused||q.current!==current)return
    try{
      await ElMessageBox.confirm('删除当前截图并保留删除记录，已核对的付款不会撤销。其余排队截图将继续处理。','删除进账截图')
    }catch{
      if(!wasPaused)releaseUpload(q,'resume')
      return
    }
    if(q.current===current)releaseUpload(q,'delete')
  }finally{q.controlling=false}
}
async function queuedRestore(a,id){
  const queue=a.queue
  queue.image=id
  const token=localStorage.getItem('token')
  function checkOwner(){
    if(disposed||token!==localStorage.getItem('token'))throw new Error('登录账号已变更，请重新打开进账核对')
  }
  const results=await readQueuedImage(queue,()=>{
    checkOwner()
    return restore(a.key,a,id)
  },async()=>{
    checkOwner()
    const data=await api.delete([base,a.key,a.id,'image',id].join('/'),{params:{revision:a.revision},retry:false})
    Object.assign(a,data,{saved:data.content})
    setFeedback(a,'已删除截图，删除记录已保留')
  })
  if(results)a.results=results
  else if(queue.stopped&&!disposed){
    checkOwner()
    if(!queue.interrupted){
      // 上传期间按下停止时，先保存为可重读的独立草稿，不进入 OCR。
      const path=[base,a.key,a.id,'ocr',id,'interrupt'].join('/')
      const result=await api.post(path,null,{params:{revision:a.revision,action:'stop'},retry:false})
      a.revision=result.revision
    }
    await refreshDraftEvents(a)
  }
}
async function runQueue(a,queue){
  a.uploading=true
  clearTimeout(timers.get(a.key))
  const token=localStorage.getItem('token')
  let started=0
  const tick=setInterval(()=>{
    if(queue.current&&!queue.paused)queue.elapsed=Math.floor((performance.now()-started)/1000)
    else if(queue.paused)started=performance.now()-queue.elapsed*1000
  },1000)
  try{
    const info=await api.get(base+'/'+a.key+'/upload-info',{retry:false})
    applyUploadHistory(queue,info)
    while(queue.pending.length&&!disposed&&!queue.stopped){
      await waitForUpload(queue)
      if(disposed||queue.stopped||!queue.pending.length)break
      if(token!==localStorage.getItem('token'))throw new Error('登录账号已变更，请重新上传')
      const {file,name}=queue.pending.shift()
      queue.current=name
      queue.elapsed=0
      started=performance.now()
      const before=a.content
      try{
        if(screenshotIds(before).length>=9)throw new Error('草稿已有 9 张截图，请先处理未完成的截图')
        const {reference}=await uploadEditorScreenshot(file)
        if(disposed)return
        if(token!==localStorage.getItem('token'))throw new Error('登录账号已变更，请重新上传')
        const id=screenshotIds(reference)[0]
        if(!id)throw new Error('截图上传未返回有效凭证')
        const content=insertScreenshot(before,reference)
        if(content.length>20000)throw new Error('备注过长，请缩短后重试')
        a.content=content
        const saved=await save(a,id,name)
        if(!saved){a.content=before;throw new Error(a.error||'截图保存失败')}
        if(a.error)throw new Error(a.error)
        if(queue.stopped||queue.deleting)continue
        queue.done++
        queue.samples.unshift(queue.seconds||Math.max(.1,(performance.now()-started)/1000))
        queue.samples.length=Math.min(10,queue.samples.length)
      }catch(e){
        queue.failed.push(name+' · '+(e.detail||e.message||'处理失败'))
      }finally{
        queue.current='';queue.seconds=0;queue.image=null;queue.deleting=false
        queue.interrupting=null;queue.interrupted=false
      }
    }
  }catch(e){
    const message=getLocalizedErrorMessage(e,'文件名检查失败，请重新上传')
    for(const {name} of queue.pending)queue.skipped.push(name+'（'+message+'）')
  }finally{
    clearInterval(tick)
    queue.pending=[]
    queue.names.clear()
    queue.running=false
    a.uploading=false
    if(!disposed){
      if(queue.done||queue.failed.length||queue.removed.length||queue.stopped){events.saved();void history(a)}
      if(a.content!==a.saved)queueSave(a)
    }
  }
}
async function save(a,image=null,uploadName=null){
  if(a.busy||(image&&processingElsewhere(a)))return false
  a.processing=!!image
  a.busy=true
  a.error=''
  try{
    const {key,id,content,revision}=a
    if(a.saved!==content){
      const result=await api.put(base+'/'+key,{id,content,revision,...(uploadName?{upload_name:uploadName}:{})})
      Object.assign(a,result,{saved:result.content})
    }
    if(image&&!a.results._archived_at&&screenshotIds(content).includes(image)&&!isTable(a.results[image])){
      try{
        if(uploadName)await queuedRestore(a,image)
        else a.results=await restore(key,a,image)
      }
      catch(e){
        a.error=extractionError(e,a,image,'读取截图')
        await refreshDraftEvents(a)
      }
    }
    if(uploadName&&!a.queue.stopped&&!a.queue.deleting){
      const table=a.results[image]
      if(!table?.rows?.length&&!a.error)a.error='未读取到截图结果，请重新读取'
      a.queue.seconds=table?.processing_seconds||table?.elapsed_seconds
    }
    if(a.results._archived_at)await finishDraft(a)
    else if(image&&a.results._events?.length)draftFeedback(a,image)
    if(!uploadName&&(image||screenshotIds(content).length))events.saved()
    return true
  }catch(e){a.error=getLocalizedErrorMessage(e,'进账截图保存失败');return false}
  finally{
    a.busy=false
    a.processing=false
    if(Object.values(accounts.value).every(item=>item.saved===item.content))acknowledgeUnsavedModel(accounts.value)
  }
}
function setFeedback(a,message,actions=[]){
  a.feedback=message
  a.feedbackKey=(a.feedbackKey||0)+1
  a.duplicates=actions.flatMap(e=>e.duplicate_payments||[])
  a.possibleDuplicates=actions.flatMap(e=>e.possible_duplicates||[])
}
function draftFeedback(a,image){
  const images=image?[image]:screenshotIds(a.content)
  const actions=images.map(image=>a.results._events?.findLast(e=>e.image===image&&(e.counts||e.matching))).filter(Boolean)
  const messages=actions.map(e=>(images.length>1?`截图 ${images.indexOf(e.image)+1} · `:'')+checkSummary(e))
  if(a.results._archived_at)messages.unshift('已自动存档')
  setFeedback(a,messages.join(' · '),actions)
}
async function finishDraft(a){
  if(!a.results._archived_at)return
  draftFeedback(a,a.results._events?.at(-1)?.image)
  Object.assign(a,blank(),{busy:a.busy,uploading:a.uploading})
  if(!a.uploading)await history(a)
}
async function refreshDraftEvents(a){
  try{
    const data=await api.get(base)
    const current=data.drafts[a.key]
    if(current?.id===a.id&&current.revision===a.revision)a.results=current.results
  }catch{/* 保留原始提取错误 */}
}
async function removeImage(a,r,id){
  try{await ElMessageBox.confirm('删除此文件并保留删除记录，已核对的付款不会撤销。','删除进账截图')}catch{return}
  if(a.busy||a.uploading)return
  a.busy=true
  a.error=''
  try{
    const data=await api.delete([base,a.key,r.id,'image',id].join('/'),{params:{revision:r.revision}})
    Object.assign(r,data)
    if(a===r){a.saved=r.content;await finishDraft(a)}
    else await history(a)
    setFeedback(a,'已删除文件，删除记录已保留')
    events.saved()
  }catch(e){a.error=getLocalizedErrorMessage(e,'删除失败');await reloadHistory(a)}
  finally{a.busy=false}
}
function checkSummary({counts:c={},matching:m,overwrites}){
  const notes=m&&!m.automatic?['已提取，请在进账核对中人工匹配']
    :[`参与匹配 ${c.checked??0} 笔`,`新增入账 ${c.booked??0} 笔`]
  const overwritten=m?.overwritten??overwrites?.length
  if(c.linked)notes.push(`关联已有付款 ${c.linked} 笔`)
  if(m?.uncertain)notes.push(`已系统自动匹配但存疑 ${m.uncertain} 笔`)
  if(m?.deposit_refunds)notes.push(`可能需退定金 ${m.deposit_refunds} 笔`)
  if(overwritten)notes.push(`覆盖重复流水 ${overwritten} 笔`)
  if(m?.missing)notes.push(`原表另有 ${m.missing} 行本次未识别，已留档备查`)
  if(c.retained)notes.push(`保留原记录 ${c.retained} 笔`)
  if(m?.manual_excluded)notes.push(`当次人工剔除 ${m.manual_excluded} 笔`)
  if(m?.duplicates&&overwritten==null)notes.push(`旧版曾跳过重复流水 ${m.duplicates} 笔`)
  if(m?.pending)notes.push(`待核对 ${m.pending} 笔`+(m.unparsed?`（其中 ${m.unparsed} 笔需核实识别结果）`:''))
  if(c.conflicts)notes.push(`${c.conflicts} 笔与原记录不一致，需人工核实`)
  return notes.join('，')
}
const shortId=value=>value?.slice(0,8)||'-'
function transactionText(item,withName=true){
  return [withName?item.payer||'户名待核实':null,item.date_only?item.at?.slice(0,10):formatBusinessDateTime(item.at),
    item.amount!=null?`${item.currency||'CNY'} ${item.amount}`:'金额待核实'].join(' · ')
}
function duplicateText(item){
  return [item.transaction_no&&'第'+item.transaction_no+'笔',transactionText(item),'原账期 '+(item.period||'-'),'关联单号 '+(item.label||'-')].filter(Boolean).join(' · ')
}
function previousText(before){
  if(!before)return '无旧流水资料'
  return [transactionText(before,false),before.reason,before.resolution,before.target?.clientName,before.target?.period,before.target?.label,before.match_note&&'匹配说明 '+before.match_note].filter(Boolean).join(' · ')
}
function extractionError(e,a,image,action){
  const status=e.response?.status
  if(uncertainResponse(e)){
    const requestId=e.config?.headers?.['X-Request-ID']||e.response?.headers?.['x-request-id']
    const reason=status===500?'服务异常':'未及时收到处理结果'
    return a.name+' · 文件 '+shortId(image)+' · '+action+'时'+reason+'。请先查看历史记录，确认本次是否已保存，再决定是否重试。'+(requestId?' 请求编号 '+requestId:'')
  }
  return getLocalizedErrorMessage(e,action+'失败')
}
async function repeat(a,r,id,matchOnly=false){
  if(a.busy||a.uploading||a.loadingFiles||processingElsewhere(a))return
  a.processing=true
  a.busy=true
  a.error=''
  a.activeJob=r===a?'':jobKey(a.key,r,id)
  setFeedback(a,matchOnly?'正在匹配，旧表收支列合并时会先重新识别…':'正在重新提取并核对…')
  try{
    const result=await restore(a.key,r,id,undefined,!matchOnly,matchOnly)
    const event=result._events.findLast(item=>item.image===id)
    const elapsed=result[id]?.elapsed_seconds
    if(a===r){
      a.results=result
      a.revision++
      await finishDraft(a)
    }
    const duration=event.action!=='匹配'&&elapsed?' · 本次耗时 '+elapsed+' 秒':''
    setFeedback(a,event.action+'完成'+duration+' · '+checkSummary(event),[event])
    if(matchOnly)ElNotification({title:'再次核对已结束',message:a.name+' · '+checkSummary(event),
      type:event.matching?.pending||event.matching?.uncertain||event.counts?.conflicts?'warning':'success',duration:8000,showClose:true})
    events.saved()
    if(r!==a)await history(a)
  }catch(e){
    a.feedback=''
    a.error=extractionError(e,a,id,matchOnly?'匹配':'再次提取')
    if(matchOnly)ElNotification({title:'再次核对失败',message:a.error,type:'error',duration:8000,showClose:true})
    if(r===a)await refreshDraftEvents(a)
    else await history(a)
  }finally{a.busy=false;a.processing=false;a.activeJob=''}
}
function revealReview(event){
  const panel=event.currentTarget
  if(panel.open)requestAnimationFrame(()=>{
    if(panel.open&&panel.isConnected)panel.scrollIntoView({block:'start',inline:'nearest'})
  })
}
function unfinished(a){
  return screenshotIds(a.content).filter(id=>!isTable(a.results[id]))
}
async function repeatLatest(a){
  if(a.busy||a.uploading||a.loadingFiles||processingElsewhere(a))return
  const pending=unfinished(a)
  if(pending.length===1)return save(a,pending[0])
  if(pending.length)return ElMessage.info('有多张截图待处理，请点击相应截图旁的「重新读取」。')
  if(!(await history(a)))return
  if(!a.latest)return ElMessage.info('本账户暂无可再次提取的存档')
  if(unfinished(a).length)return
  await repeat(a,a.latest,a.latest.image)
}
function toggleHistory(a){
  a.historyOpen=!a.historyOpen
  if(a.historyOpen&&!a.loadingFiles&&(!a.history||a.historyError))void history(a)
}
async function reloadHistory(a){
  if(a?.history)await history(a)
}
const historyRequests=new Map()
onBeforeUnmount(()=>historyRequests.forEach(controller=>controller.abort()))
async function history(a,skip=0){
  historyRequests.get(a.key)?.abort()
  const controller=new AbortController()
  historyRequests.set(a.key,controller)
  a.loadingFiles=true
  a.historyError=''
  try{
    const {items,total,latest}=await api.get(base+'/'+a.key+'/files',{params:{skip},signal:controller.signal,savedSyncReplay:true})
    if(controller.signal.aborted)return
    a.history=[...new Map([...(skip?a.history:[]),...items].map(row=>[row.file_key,row])).values()]
    a.historyTotal=total
    a.more=a.history.length<total
    a.latest=latest?{...latest,id:latest.receipt}:null
    return true
  }catch(e){
    if(!controller.signal.aborted){
      a.historyError=getLocalizedErrorMessage(e,'读取历史失败')
      if(!skip)a.latest=null
    }
  }finally{
    if(!controller.signal.aborted){a.loadingFiles=false;historyRequests.delete(a.key)}
  }
}
// 接口以文件组分页。每份未删除的原图只在最近一条记录上提供操作，旧记录保留各自的识别快照。
function timeline(a){
  const active=screenshotIds(a.content)
  const rows=(a.results._events||[]).map((e,index)=>({...e,receipt:a.id,reference:a.content,
    draft:true,deleted:!active.includes(e.image),key:'draft-'+a.id+':'+index})).reverse()
  for(const group of a.history||[]){
    const byFile=new Map()
    for(const event of group.events){
      const key=event.receipt+event.image
      const row={...event,key:key+':'+event.sequence}
      rows.push(row)
      const previous=byFile.get(key)
      if(!previous)byFile.set(key,{row,table:event.table})
      else if(!previous.table&&event.table)previous.table=event.table
    }
    for(const file of group.files){
      const key=file.receipt+file.image
      const match=byFile.get(key)
      const row=match?.row||{...file,action:'原存档',at:file.archived_at,key:key+':archive'}
      if(!match)rows.push(row)
      const primary=file.receipt===group.receipt&&file.image===group.image
      row.groupSize=group.files.length
      row.file={...file,id:file.receipt,content:file.reference,results:{[file.image]:primary?group.results[file.image]:match?.table}}
      if(primary)Object.assign(row.file,{manual_excluded:group.manual_excluded,confirmed_at:group.confirmed_at,confirmed_name:group.confirmed_name})
    }
  }
  for(const row of rows)row.sortTime=businessDateTimeInputValue(row.at||'')
  return rows.sort((a,b)=>b.sortTime.localeCompare(a.sortTime))
}
const historyRows=computed(()=>Object.fromEntries(Object.values(accounts.value).filter(a=>a.historyOpen)
  .map(a=>[a.key,timeline(a)])))
const isTable=value=>Array.isArray(value?.rows)
const progress=ref({}),previewId=ref(''),previewJob=ref('')
const jobKey=(account,row,image)=>[account,row.id,image].join('/')
const stages={queued:'等待识别',loading:'正在加载模型',recognizing:'正在识别图片',restoring:'正在还原表格',
  ledger:'正在查询台账',checking:'正在核对进账',saving:'正在保存核对结果'}
function completed(result){
  return '已读取完成'+(result.elapsed_seconds?' · 共耗时 '+result.elapsed_seconds+' 秒':'')+' · 查看原表'
}
function progressLabel(id){
  const state=progress.value[id]
  if(!state)return '正在提交识别任务…'
  const elapsed=state.elapsed||0
  if(!state.phase)return '正在处理截图 · 已用 '+elapsed+' 秒'
  if(state.remaining==null)return stages[state.phase]+' · 已用 '+elapsed+' 秒'
  const ahead=state.ahead
  const remaining=Math.ceil(state.remaining-(performance.now()-state.updated)/1000)
  const stage=ahead?'等待识别（前面还有 '+ahead+' 张）':stages[state.phase]
  return stage+' · 已用 '+elapsed+' 秒'+(remaining>0?' · 预计剩余 '+remaining+' 秒':'，仍在处理')
}
async function restore(key,row,id,signal,force=false,matchOnly=false){
  const submit=()=>submitImage(key,row,id,signal,force,matchOnly)
  if(!navigator.locks?.request)return submit()
  // 仅当前窗口维护手动上传队列，不跨窗口调度。
  return navigator.locks.request('xinshi-incoming-extraction',{ifAvailable:true},lock=>{
    if(!lock)throw Object.assign(new Error(),{detail:'其他窗口正在处理进账截图，本张未提交，请稍后手动重试'})
    return submit()
  })
}
async function submitImage(key,row,id,signal,force,matchOnly){
  const path=[base,key,row.id,'ocr',id].join('/')
  const controller=new AbortController()
  const job=jobKey(key,row,id)
  const started=performance.now()
  if(!matchOnly)progress.value[job]={started}
  const tick=setInterval(()=>{
    const current=progress.value[job]
    if(current?.started===started)current.elapsed=Math.floor((performance.now()-started)/1000)
  },1000)
  let timer
  async function check(){
    try{
      const state=await api.get(path,{signal:controller.signal,timeout:3500,savedSyncReplay:true,retry:false})
      if(!controller.signal.aborted&&state.phase==='pending'&&['loading','recognizing','restoring'].includes(progress.value[job]?.phase))
        progress.value[job]={phase:'checking',started,elapsed:Math.floor((performance.now()-started)/1000)}
      if(!controller.signal.aborted && stages[state.phase]){
        const updated=performance.now()
        progress.value[job]={...state,started,updated,elapsed:Math.floor((updated-started)/1000)}
      }
    }catch{/* 进度查询失败时仍等待识别结果。 */}
    if(!controller.signal.aborted){
      timer=setTimeout(check,progress.value[job]?.phase==='recognizing'?500:1000)
    }
  }
  timer=setTimeout(check,350)
  try{
    const endpoint=matchOnly?[base,key,row.id,'match',id].join('/'):path
    const params=matchOnly?{revision:row.revision}:{revision:row.revision,force}
    if(!force&&!matchOnly&&row.queue?.running&&row.queue.image===id&&row.queue.batchId)
      params.batch_id=row.queue.batchId
    const owner=localStorage.getItem('token')
    const requestId=globalThis.crypto?.randomUUID?.()
    const headers=requestId?{'X-Request-ID':requestId}:{}
    if(requestId)params.operation_id=requestId
    try{
      return await api.post(endpoint,null,{params,headers,retry:false,timeout:300000,signal})
    }catch(error){
      if(!requestId||!uncertainResponse(error))throw error
      controller.abort()
      clearTimeout(timer)
      if(progress.value[job])progress.value[job].phase='checking'
      const result=await recoverReceipt(
        ()=>api.get(path+'/result/'+requestId,{timeout:5000,signal,retry:false,savedSyncReplay:true}),
        requestId,id,()=>!disposed&&!signal?.aborted&&owner===localStorage.getItem('token'))
      if(!result)throw error
      return result
    }
  }finally{
    controller.abort()
    clearInterval(tick)
    clearTimeout(timer)
    if(progress.value[job]?.started===started)delete progress.value[job]
  }
}
const focusLine=ref(0)
let request, sourceSequence=0
function release(){
  sourceSequence++
  focusLine.value=0
  request?.abort()
  if(url.value)URL.revokeObjectURL(url.value)
  url.value=''
  table.value=null
}
onBeforeUnmount(release)
const sourceId=ref(''),updating=ref(false)
const lineMap=computed(()=>new Map(entries.value.filter(r=>!r.archived_override&&r.receipt===sourceId.value&&r.image===previewId.value).map(r=>[r.line,r])))
async function toggleLine(r){
  updating.value=true
  try{
    await api.post([base,r.account,r.receipt,'incoming',r.image,r.line].join('/'),{version:reviewVersion(r),action:r.excluded?'restore':'exclude'})
    await loadEntries()
    await reloadHistory(accounts.value[r.account])
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'更新核对行失败'))}
  finally{updating.value=false}
}
async function showSource(row){
  const sequence=++sourceSequence
  try{
    const query=sourceTableRequest(row)
    if(!query)throw Error('该记录仅保留原行内容')
    const data=await api.get(query.url,{params:query.params})
    if(sequence!==sourceSequence)return
    const line=row.archived_override?row.line:row.boc_evidence?.time_line||row.source_line||row.line
    await preview(row.account,{id:row.receipt,results:{[row.image]:data},snapshot:row.archived_override||row.source_event!=null},row.image,line)
  }catch(e){if(sequence===sourceSequence)ElMessage.error(getLocalizedErrorMessage(e,'无法读取原图'))}
}
async function preview(key,r,id,line=0){
  if(r.snapshot&&!isTable(r.results[id]))throw Error('该次提取原表不可用')
  release()
  screenshotIds(r.content)
  sourceId.value=r.snapshot?null:r.id
  previewId.value=id
  previewJob.value=jobKey(key,r,id)
  focusLine.value=line
  request=new AbortController()
  const {signal}=request
  failure.value=''
  try{
    const blob=await api.get('/editor-screenshots/'+id,{responseType:'blob',screenshotIds:[id],timeout:60000,signal})
    if(!visible.value||signal.aborted)return
    url.value=URL.createObjectURL(blob)
    view.value=true
    reading.value=!isTable(r.results[id])
    if(reading.value){
      const result=await restore(key,r,id,signal)
      if(signal.aborted)return
      r.results=result
      await loadEntries()
    }
    if(!isTable(r.results[id]))throw Error('未返回表格')
    table.value=r.results[id]
    if(r===accounts.value[key])await finishDraft(r)
    else if(reading.value&&config.value.can_write)await reloadHistory(accounts.value[key])
  }catch(e){
    if(signal.aborted)return
    if(view.value)failure.value=getLocalizedErrorMessage(e,'原表还原失败，请关闭后重试')
    else ElMessage.error('截图加载失败，请重试')
  }finally{if(!signal.aborted)reading.value=false}
}
</script>
<style scoped>
.receipt-feedback{color:var(--el-text-color-primary)}
.receipt-actions{display:flex;align-items:center;gap:8px 12px;flex-wrap:wrap;font-size:13px;color:var(--el-text-color-secondary)}
.receipt-actions .el-button+.el-button{margin-left:0}
.warning{color:var(--el-color-warning-dark-2)}
.event{padding:10px 0;line-height:1.7;font-size:14px;overflow-wrap:anywhere}
.event header{margin-bottom:3px}
.event header span{color:var(--el-text-color-secondary)}
.event p{margin:4px 0}
.overwrites{border:0;padding:4px 0}
.overwrites>div{margin:5px 0;padding:6px 12px;background:var(--el-fill-color-light);border-radius:4px}
.event+.event{border-top:1px solid var(--el-border-color-lighter)}
details{border-bottom:1px solid var(--el-border-color-light);padding:12px 0}
summary{cursor:pointer;font-weight:600}
details[open]>summary{color:var(--el-color-primary)}
.receipt-panel{border:1px solid var(--el-border-color-light);border-radius:8px;margin-top:10px;padding:10px 16px}
.receipt-panel[open]>summary{margin-bottom:10px}

:global(.el-dialog.receipt-book){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.receipt-book>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}
:global(.receipt-book>.el-dialog__footer),:global(.receipt-book>.el-dialog__header){flex:none}
.ocr-status{font-size:13px;color:var(--el-color-primary);font-variant-numeric:tabular-nums}
section{padding:16px;border:1px solid var(--el-border-color-light);border-radius:8px;margin-bottom:16px}
header,footer{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
strong,footer span{margin-right:auto}
header{margin-bottom:10px}footer,p{color:var(--el-text-color-secondary);font-size:13px}
.history{margin-top:10px;max-height:min(560px,55vh);overflow-y:auto}
.comparison{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}
img{display:block;width:100%;margin-top:12px}
.result{min-width:0}
@media(max-width:650px){.comparison{grid-template-columns:1fr}}
</style>
