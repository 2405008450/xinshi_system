<template>
  <span v-if="ids.length" class="proof-reader" aria-live="polite" @click.stop>
    <span v-for="(id,index) in ids" :key="id" class="proof-image">
      <span class="proof-actions">
        <strong v-if="ids.length>1">截图 {{ index+1 }}</strong>
        <el-tag size="small" :type="statuses[id].tone">{{statuses[id].text}}</el-tag>
        <el-button v-if="jobs[id]?.busy" link @click="cancel(id)">取消</el-button>
        <template v-else-if="jobs[id]&&!jobs[id].loading">
          <el-button v-if="jobs[id].loadError||jobs[id].cancelled" link type="primary" @click="restore(id,true)">重新加载记录</el-button>
          <el-button v-if="!jobs[id].loadError" link type="primary" @click="read(id)">{{jobs[id].result||jobs[id].error?'再次提取':'立即提取'}}</el-button>
        </template>
        <IncomingOriginal :row="{image:id}" label="查看原图"/>
      </span>
      <span v-if="jobs[id]?.metadata?.at&&!jobs[id].busy" class="proof-meta">
        最近提取 {{formatBusinessDateTime(jobs[id].metadata.at)}} · 耗时 {{proofDuration(jobs[id].metadata.duration_ms)}}
        <template v-if="jobs[id].metadata.attempts?.length>1"> · 已自动重试 {{jobs[id].metadata.attempts.length-1}} 次</template>
      </span>
      <details v-if="!jobs[id]?.busy && jobs[id]?.metadata?.attempts?.some(hasIssue)">
        <summary>查看本次提取过程</summary>
        <div v-for="(attempt,n) in jobs[id].metadata.attempts" :key="n">
          第 {{n+1}} 次 · {{formatBusinessDateTime(attempt.at)}} ·
          <span :class="{warning:hasIssue(attempt)}">{{attempt.error || (hasIssue(attempt)?'存在字段异常':'已解析')}}</span>
          <div v-for="(reason,path) in attempt.issues" :key="path" class="warning">{{issueLabel(path)}} · {{reason}}</div>
        </div>
      </details>
      <details v-if="jobs[id]?.error||jobs[id]?.loadError" class="warning">
        <summary>查看失败原因</summary>{{jobs[id].error||jobs[id].loadError}}
      </details>
      <span v-if="jobs[id]?.cancelled&&!jobs[id].waiting">已停止等待，可重新加载记录确认服务端结果。</span>
      <span v-if="jobs[id]?.result&&(jobs[id].error||jobs[id].busy||jobs[id].cancelled)" class="warning">
        下方为上次结果 {{formatBusinessDateTime(jobs[id].metadata?.previous_at||jobs[id].metadata?.at)}}
      </span>
      <span class="proof-results" v-if="jobs[id]?.result">
        <span v-if="jobs[id].result.screen_time" class="proof-meta">手机状态栏时间 {{jobs[id].result.screen_time}}（仅供参考）</span>
        <el-popover v-for="(row,i) in jobs[id].result.transactions" :key="i"
          :title="`${props.label} ${index+1} · 第 ${i+1} 笔识别详情`" trigger="click" placement="left" :width="760" :popper-style="{maxWidth:'calc(100vw - 32px)'}">
          <template #reference>
            <button type="button" class="proof-summary" title="点击查看付款截图识别详情">
              <span v-if="jobs[id].result.transactions.length>1">第 {{ i+1 }} 笔</span>
              <span>{{ jobs[id].checks?.[i]?.name || row.payer.account_name || '户名未识别' }}</span>
              <span>{{ payerAmount(row,jobs[id].checks?.[i]) }}</span>
              <span>{{ displayTime(row,jobs[id].checks?.[i]) }}</span>
              <b v-if="reviewFields(row,i).length" class="warning">待复核 {{ reviewFields(row,i).length }} 项</b>
              <span>查看提取详情 ▾</span>
            </button>
          </template>
          <div class="proof-detail">
            <p>提取结果会更新付款字段，点击“已覆盖”可查看并恢复原值。{{skipComparison?'中转后支付使用客户经理截图比对公司流水。':''}}</p>
            <div v-if="!skipComparison && jobs[id].checks?.[i]">
              <strong>流水比对 · {{ method }}</strong>
              <p>{{ jobs[id].checks[i].status }}</p>
              <div v-for="(hit,n) in jobs[id].checks[i].matches" :key="n">
                {{ hit.account }} · 截图 {{ hit.image }} <span v-if="hit.number">· 第 {{ hit.number }} 笔</span> <span v-if="hit.name_basis">· {{ hit.name_basis }}</span>
              </div>
            </div>
            <span v-else-if="!skipComparison">{{ jobs[id].comparing?'正在比对流水…':'比对暂不可用' }}</span>
            <el-button v-if="!skipComparison" link type="primary" :disabled="jobs[id].comparing||jobs[id].busy" @click="compare(id)">重新比对流水</el-button>
            <h4>截图原文</h4>
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item v-for="field in fields(row,i,jobs[id].result)" :key="field.path">
                <template #label>
                  {{ field.label }}
                  <el-tag v-if="field.review" class="review-tag" type="danger" size="small">需复核</el-tag>
                </template>
                <span>{{ field.value ?? '无法辨认' }}</span>
              </el-descriptions-item>
            </el-descriptions>
            <details><summary>查看整张截图的识别 JSON</summary><pre>{{ JSON.stringify(jobs[id].result,null,2) }}</pre></details>
          </div>
        </el-popover>
        <template v-for="(row,i) in jobs[id].result.transactions" :key="'checks'+i">
          <button v-for="field in fields(row,i,jobs[id].result).filter(f=>f.review)" :key="field.path"
            type="button" class="review-link" @click.stop.prevent="openReview({id,i,...field})">{{field.label}}待复核</button>
        </template>
        <span v-if="!jobs[id].result.transactions.length">未识别到交易，请核对原图。</span>
      </span>
    </span>
  </span>
  <DraggableFormDialog v-if="focusField" v-model="visible" :title="label+' '+(ids.indexOf(focusField.id)+1)+' · 第 '+(focusField.i+1)+' 笔复核'"
    width="min(1140px,95vw)" top="6vh" append-to-body @opened="locate" @close="releaseImage">
    <div class="review-layout">
      <div class="review-original">
        <img v-if="original" :src="original" alt="付款截图原图" :class="{zoom}" @click="zoom=!zoom"/>
        <span v-else>{{imageError||'正在加载原图…'}}</span>
      </div>
      <div class="review-list" ref="list">
        <div v-for="field in currentFields" :key="field.path" :class="['review-row',{highlight:field.path===focusField.path}]">
          <strong>{{field.label}}</strong><span>{{field.value??'无法辨认'}} <b v-if="field.review" class="warning">待复核</b></span>
        </div>
      </div>
    </div>
  </DraggableFormDialog>
</template>
<script setup>
import {computed, ref, nextTick, onBeforeUnmount, reactive, watch} from 'vue'
import api from '@/api'
import {screenshotIds} from '@/utils/screenshotReferences'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {proofStatus,proofDuration,reviewFields} from '@/utils/paymentProofStatus'
import DraggableFormDialog from './DraggableFormDialog.vue'
import IncomingOriginal from './IncomingOriginal.vue'

const props=defineProps({timing:Object,overwrites:Array,proofs:String,method:String,label:{type:String,default:'客户支付截图'},skipComparison:Boolean})
const emit=defineEmits(['extracted','restore-field'])
const ids=computed(()=>screenshotIds(props.proofs))
const jobs=reactive({})
const statuses=computed(()=>Object.fromEntries(ids.value.map(id=>[id,proofStatus(jobs[id])])))
const queue=[]
let running=false,disposed=false
function cancel(id){
  jobs[id]?.comparison?.abort()
  jobs[id]?.controller.abort()
  if(jobs[id] && ids.value.includes(id) && !disposed){
    jobs[id].busy=false
    jobs[id].cancelled=true
    jobs[id].comparing=false
    return
  }
  delete jobs[id]
}
watch(ids,list=>{
  for(const id of Object.keys(jobs))if(!list.includes(id))cancel(id)
})
onBeforeUnmount(()=>{
  disposed=true
  for(const id of Object.keys(jobs))cancel(id)
})
function applyRead(job,data){
  const {extraction,...result}=data||{}
  job.metadata=extraction
  job.error=extraction?.error
  job.result=Array.isArray(result.transactions)?result:null
}
async function restore(id,force=false){
  if((jobs[id]&&!force)||disposed)return
  jobs[id]?.controller.abort()
  jobs[id]?.comparison?.abort()
  const controller=new AbortController()
  jobs[id]={controller,loading:true}
  try{
    const data=await api.get('/editor-screenshots/'+id+'/payment-vision',{
      screenshotIds:[id],signal:controller.signal,retry:false
    })
    if(!controller.signal.aborted){
      applyRead(jobs[id],data)
      compare(id)
    }
  }catch(e){
    if(!controller.signal.aborted)jobs[id].loadError=typeof e.detail==='string'?e.detail:'无法读取历史结果，请重新加载记录'
  }finally{if(!controller.signal.aborted)jobs[id].loading=false}
}
watch(ids,async list=>{
  await nextTick()
  for(const id of list)if(ids.value.includes(id))restore(id)
},{immediate:true})
function read(id){
  if(disposed||!ids.value.includes(id)||jobs[id]?.busy)return
  jobs[id]?.controller.abort()
  jobs[id]?.comparison?.abort()
  const controller=new AbortController()
  jobs[id]={controller,busy:true,waiting:true,metadata:jobs[id]?.metadata,checks:jobs[id]?.checks,result:jobs[id]?.result}
  queue.push({id,controller})
  processQueue()
}
async function processQueue(){
  if(running)return
  running=true
  try{
    while(queue.length&&!disposed){
      const {id,controller}=queue.shift()
      if(controller.signal.aborted)continue
      const job=jobs[id]
      job.waiting=false
      try{
        const data=await api.post('/editor-screenshots/'+id+'/payment-vision',null,{
          screenshotIds:[id],signal:controller.signal,timeout:350000,retry:false,skipDraftSubmit:true
        })
        if(!controller.signal.aborted && ids.value.includes(id)){
          applyRead(job,data)
          emit('extracted',id)
          compare(id)
        }
      }catch(e){
        if(!controller.signal.aborted){
          job.error=typeof e.detail==='string'?e.detail:'提取失败，请稍后再次提取'
          try{
            const saved=await api.get('/editor-screenshots/'+id+'/payment-vision',{
              screenshotIds:[id],signal:controller.signal,retry:false
            })
            if(!controller.signal.aborted&&saved?.extraction?.error)applyRead(job,saved)
          }catch{ /* 保留本次失败原因和上次成功的结果 */ }
        }
      }finally{job.busy=false}
    }
  }finally{running=false}
}
const documents=computed(()=>ids.value.map(id=>jobs[id]?.error?null:jobs[id]?.result))
const visible=ref(false),focusField=ref(),original=ref(''),imageError=ref(''),list=ref(),zoom=ref(false)
let imageRequest
function releaseImage(){
  imageRequest?.abort()
  if(original.value)URL.revokeObjectURL(original.value)
  original.value=''
}
onBeforeUnmount(releaseImage)
watch(ids,values=>{if(focusField.value&&!values.includes(focusField.value.id))visible.value=false})
const currentFields=computed(()=>{
  const {id,i}=focusField.value
  const doc=jobs[id]?.result
  return doc?.transactions[i]?fields(doc.transactions[i],i,doc):[]
})
function locate(){
  const target=list.value?.querySelector('.highlight')
  if(target)list.value.scrollTop=target.offsetTop-(list.value.clientHeight-target.offsetHeight)/2
}
async function openReview(field){
  releaseImage()
  focusField.value=field
  visible.value=true
  imageError.value=''
  zoom.value=false
  const controller=imageRequest=new AbortController()
  try{
    const result=await api.get('/editor-screenshots/'+field.id,{responseType:'blob',screenshotIds:[field.id],signal:controller.signal})
    if(controller.signal.aborted)return
    const blob=result.data??result
    if(!blob.type?.startsWith('image/'))throw new Error()
    original.value=URL.createObjectURL(blob)
  }catch{
    if(!controller.signal.aborted)imageError.value='原图加载失败，请检查截图查看权限后重试'
  }
}
const reviews=computed(()=>ids.value.flatMap(id=>{
  const doc=jobs[id]?.result
  return doc?.transactions.flatMap((row,i)=>fields(row,i,doc).filter(f=>f.review).map(f=>({
    ...f,id,i,key:f.path.replace(/^transactions\[\d+\]\./,'')
  })))||[]
}))
defineExpose({overwrites:computed(()=>props.overwrites),restoreField:change=>emit('restore-field',change),documents,ids,reviews,openReview,async added(reference){
  await nextTick()
  for(const id of screenshotIds(reference))read(id)
}})
const names={account_number:'账号',account_name:'户名',bank_name:'银行',amount:'金额',currency:'币种',
  document:'凭证',payer:'付款方',payee:'收款方',review_fields:'复核标记',
  transaction_amount:'交易金额',amount_in_words:'大写金额',transaction_date:'交易日期',transaction_time:'交易时间',
  timestamp:'时间戳',posting_date:'记账日期',transaction_serial_number:'交易流水号',voucher_number:'凭证号',
  receipt_number:'电子回单号',reference_number:'交易参考号',postscript:'附言',remarks:'备注',summary:'摘要',
  purpose:'用途',other_transaction_notes:'其他交易说明',document_type:'凭证类型'}
function hasIssue(attempt){
  return !!attempt.error || Object.keys(attempt.issues||{}).length>0
}
function issueLabel(path){
  return path.split('.').map(part=>{
    const match=/^transactions\[(\d+)\]$/.exec(part)
    return match?'第 '+(Number(match[1])+1)+' 笔 ':names[part]||part
  }).join('')
}
const registered=computed(()=>props.timing?.date&&props.timing.time&&!props.timing.start
  ? props.timing.date+'T'+props.timing.time : '')
watch([()=>props.method,()=>props.skipComparison,registered],()=>ids.value.forEach(compare))
async function compare(id){
  const job=jobs[id]
  if(!job?.result?.transactions.length)return
  job.comparison?.abort()
  if(props.skipComparison){job.checks=null;job.comparing=false;return}
  const controller=new AbortController()
  job.comparison=controller
  job.comparing=true
  job.checks=null
  const transactions=job.result.transactions.map(row=>({
    name:row.payer.account_name, amount:row.payer.amount??row.transaction_amount,
    currency:row.payer.amount!=null?(row.payer.currency||row.currency):row.currency,
    day:row.transaction_date,clock:row.transaction_time,timestamp:row.timestamp,
    review:!!row.review_fields.length
  }))
  try{
    const [registered_day,registered_time]=registered.value?registered.value.split('T'):[]
    const checks=await api.post('/editor-screenshots/payment-comparison',{method:props.method||'',transactions,registered_day,registered_time},
      {signal:controller.signal,retry:false,skipDraftSubmit:true})
    if(!controller.signal.aborted)job.checks=checks
  }catch{ /* 保留识别原文，允许单独重试比对 */ }
  finally{if(!controller.signal.aborted)job.comparing=false}
}
function displayTime(row,check){
  return check?.at?.slice(0,16).replace('T',' ') || [row.transaction_date,row.transaction_time].filter(Boolean).join(' ') || row.timestamp || '交易时间未识别'
}
function payerAmount(row,check){
  if(check?.amount)return (row.payer.amount==null?'交易金额 ':'')+[check.amount,check.currency||row.payer.currency||row.currency].filter(Boolean).join(' ')
  const payer=row.payer
  if(payer.amount!=null)return [payer.amount,payer.currency||row.currency].filter(Boolean).join(' ')
  if(row.transaction_amount!=null)return '交易金额 '+[row.transaction_amount,row.currency].filter(Boolean).join(' ')
  return '金额未识别'
}
function fields(row,i,doc){
  const result=[]
  function add(path,label,value){
    const review=reviewFields(row,i).includes(path)
    if(path.endsWith('.transaction_time')&&!value&&!row.timestamp&&doc.screen_time&&doc.transactions.length===1){
      result.push({path,label,value:doc.screen_time+'（手机状态栏，非交易原文）',review:true,screen:true})
      return
    }
    if(review||value!=null)result.push({path,label,value,review})
  }
  if(doc.screen_time)result.push({path:'screen_time',label:'手机状态栏时间',value:doc.screen_time,
    review:false})
  for(const key of ['document_type','bank_name'])add(key,names[key],doc[key])
  for(const [key,value] of Object.entries(row)){
    const path='transactions['+i+'].'+key
    if(key==='payer'||key==='payee'){
      for(const [k,v] of Object.entries(value))add(path+'.'+k,(key==='payer'?'付款方':'收款方')+names[k],v)
    }else if(key!=='review_fields')add(path,names[key],value)
  }
  return result
}
</script>
<style scoped>
.proof-reader{width:100%;min-width:0;line-height:1.6;font-size:13px}
.proof-image{display:flex;flex-direction:column;align-items:flex-start;gap:4px;overflow-wrap:anywhere}
.proof-image+.proof-image{margin-top:6px;padding-top:6px;border-top:1px solid var(--el-border-color-light)}
.proof-actions{display:flex;align-items:center;flex-wrap:wrap;gap:4px 12px}
.proof-actions .el-button{margin-left:0}
.proof-meta{color:var(--el-text-color-regular)}
.proof-summary{display:flex;align-items:center;flex-wrap:wrap;gap:2px 10px;overflow-wrap:anywhere}
.proof-results{min-width:0;width:100%}
.proof-summary{width:100%;color:var(--el-color-primary);border:0;background:none;font:inherit;cursor:pointer;padding:2px 0;text-align:right}
.proof-summary:hover{text-decoration:underline}
.proof-detail{max-height:min(560px,70vh);overflow:auto;overflow-wrap:anywhere;user-select:text}
.proof-detail :deep(table){table-layout:fixed;width:100%}
.proof-detail :deep(.el-descriptions__content){white-space:pre-wrap}
summary{cursor:pointer;color:var(--el-color-primary);margin-top:8px}
.warning{color:#b42318}
.review-tag{user-select:none;vertical-align:middle}
.proof-reader summary{cursor:pointer}
pre{white-space:pre-wrap;user-select:text}
.review-link{margin-right:10px;border:0;background:none;color:#b42318;text-decoration:underline;cursor:pointer;padding:3px 10px 3px 0}
.review-layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);height:67vh;gap:16px}
.review-original,.review-list{overflow:auto;min-height:0;position:relative}
.review-original{background:#f1f5f9}
.review-original img{display:block;width:100%;height:100%;object-fit:contain;cursor:zoom-in}
.review-original img.zoom{width:auto;height:auto;max-width:none;min-width:100%;cursor:zoom-out}
.review-row{display:grid;grid-template-columns:36% minmax(0,1fr);padding:12px 8px;border-bottom:1px solid #dce3eb;overflow-wrap:anywhere;white-space:pre-wrap;user-select:text}
.review-row.highlight{background:#fff1df;box-shadow:inset 4px 0 #b42318}
@media(max-width:640px){.review-layout{gap:6px}.review-row{grid-template-columns:1fr}}
</style>
