<template>
  <span v-if="ids.length" class="proof-reader" aria-live="polite" @click.stop.prevent>
    <span v-for="(id,index) in ids" :key="id" class="proof-image">
      <span v-if="ids.length>1">截图 {{ index+1 }}</span>
      <span class="proof-results" v-if="jobs[id]?.result">
        <el-popover v-for="(row,i) in jobs[id].result.transactions" :key="i"
          :title="`客户支付截图 ${index+1} · 第 ${i+1} 笔识别详情`" trigger="click" placement="left" :width="760" :popper-style="{maxWidth:'calc(100vw - 32px)'}">
          <template #reference>
            <button type="button" class="proof-summary" title="点击查看付款截图识别详情">
              <span v-if="jobs[id].result.transactions.length>1">第 {{ i+1 }} 笔</span>
              <span>{{ jobs[id].checks?.[i]?.name || row.payer.account_name || '户名未识别' }}</span>
              <span>{{ payerAmount(row,jobs[id].checks?.[i]) }}</span>
              <span>{{ displayTime(row,jobs[id].checks?.[i]) }}</span>
              <b v-if="row.review_fields.length" class="warning">需复核 {{ row.review_fields.length }} 项</b>
              <span aria-hidden="true">▾</span>
            </button>
          </template>
          <div class="proof-detail">
            <p>识别结果仅供核实，不会改写付款。</p>
            <div v-if="jobs[id].checks?.[i]">
              <strong>流水比对 · {{ method }}</strong>
              <p>{{ jobs[id].checks[i].status }}</p>
              <div v-for="(hit,n) in jobs[id].checks[i].matches" :key="n">
                {{ hit.account }} · 截图 {{ hit.image }} <span v-if="hit.number">· 第 {{ hit.number }} 笔</span> <span v-if="hit.name_basis">· {{ hit.name_basis }}</span>
              </div>
            </div>
            <span v-else>{{ jobs[id].comparing?'正在比对流水…':'比对暂不可用' }}</span>
            <el-button link type="primary" :disabled="jobs[id].comparing||jobs[id].busy" @click="compare(id)">重新比对流水</el-button>
            <h4>截图原文</h4>
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item v-for="field in fields(row,i,jobs[id].result)" :key="field.path" :label="field.label">
                <span :class="{warning:field.review}">{{ field.value ?? '无法辨认' }}{{ field.review?'（需复核）':'' }}</span>
              </el-descriptions-item>
            </el-descriptions>
            <details><summary>查看整张截图的识别 JSON</summary><pre>{{ JSON.stringify(jobs[id].result,null,2) }}</pre></details>
          </div>
        </el-popover>
        <span v-if="!jobs[id].result.transactions.length">未识别到交易，请核对原图。</span>
      </span>
      <span v-if="jobs[id]?.busy">{{ jobs[id].waiting?'排队中':'读取中…' }}</span>
      <span v-if="jobs[id]?.error" class="warning">{{ jobs[id].error }}</span>
      <el-button v-if="jobs[id]?.busy" link @click="cancel(id)">取消读取</el-button>
      <el-button v-else type="primary" link @click="read(id)">再次读取</el-button>
    </span>
  </span>
</template>
<script setup>
import {computed, nextTick, onBeforeUnmount, reactive, watch} from 'vue'
import api from '@/api'
import {screenshotIds} from '@/utils/screenshotReferences'

const props=defineProps({proofs:String,method:String})
const ids=computed(()=>screenshotIds(props.proofs))
const jobs=reactive({})
const queue=[]
let running=false,disposed=false
function cancel(id){
  jobs[id]?.comparison?.abort()
  jobs[id]?.controller.abort()
  if(jobs[id]?.result && ids.value.includes(id) && !disposed){
    jobs[id].busy=false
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
async function restore(id){
  if(jobs[id]||disposed)return
  const controller=new AbortController()
  jobs[id]={controller}
  try{
    const data=await api.get('/editor-screenshots/'+id+'/payment-vision',{
      screenshotIds:[id],signal:controller.signal,retry:false
    })
    if(!controller.signal.aborted && data?.transactions){
      jobs[id].result=data
      compare(id)
    }
  }catch{ /* 已有截图始终可手动再次读取 */ }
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
  jobs[id]={controller,busy:true,waiting:true,checks:jobs[id]?.checks,result:jobs[id]?.result}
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
        if(!controller.signal.aborted){job.result=data;compare(id)}
      }catch(e){
        if(!controller.signal.aborted)job.error=(typeof e.detail==='string'?e.detail:'读取失败，请稍后再次读取')+(job.result?'。当前显示上次结果':'')
      }finally{job.busy=false}
    }
  }finally{running=false}
}
defineExpose({async added(reference){
  await nextTick()
  for(const id of screenshotIds(reference))read(id)
}})
const names={account_number:'账号',account_name:'户名',bank_name:'银行',amount:'金额',currency:'币种',
  transaction_amount:'交易金额',amount_in_words:'大写金额',transaction_date:'交易日期',transaction_time:'交易时间',
  timestamp:'时间戳',posting_date:'记账日期',transaction_serial_number:'交易流水号',voucher_number:'凭证号',
  receipt_number:'电子回单号',reference_number:'交易参考号',postscript:'附言',remarks:'备注',summary:'摘要',
  purpose:'用途',other_transaction_notes:'其他交易说明',document_type:'凭证类型'}
watch(()=>props.method,()=>ids.value.forEach(compare))
async function compare(id){
  const job=jobs[id]
  if(!job?.result?.transactions.length)return
  job.comparison?.abort()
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
    const checks=await api.post('/editor-screenshots/payment-comparison',{method:props.method||'',transactions},
      {signal:controller.signal,retry:false,skipDraftSubmit:true})
    if(!controller.signal.aborted)job.checks=checks
  }catch{ /* 保留识别原文，允许单独重试比对 */ }
  finally{if(!controller.signal.aborted)job.comparing=false}
}
function displayTime(row,check){
  return check?.at?.slice(0,16).replace('T',' ') || [row.transaction_date,row.transaction_time].filter(Boolean).join(' ') || row.timestamp || '交易时间未识别'
}
function payerAmount(row,check){
  if(check?.amount)return (row.payer.amount==null?'交易金额 ':'')+[check.currency||row.payer.currency||row.currency,check.amount].filter(Boolean).join(' ')
  const payer=row.payer
  if(payer.amount!=null)return [payer.currency||row.currency,payer.amount].filter(Boolean).join(' ')
  if(row.transaction_amount!=null)return '交易金额 '+[row.currency,row.transaction_amount].filter(Boolean).join(' ')
  return '金额未识别'
}
function fields(row,i,doc){
  const result=[]
  function add(path,label,value){
    const review=row.review_fields.includes(path)
    if(review||value!=null)result.push({path,label,value,review})
  }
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
.proof-reader{margin-left:auto;min-width:0;max-width:100%;line-height:1.6;font-size:13px}
.proof-image,.proof-summary{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;gap:2px 10px;overflow-wrap:anywhere}
.proof-results{min-width:0;flex:1 1 auto}
.proof-summary{width:100%;color:var(--el-color-primary);border:0;background:none;font:inherit;cursor:pointer;padding:2px 0;text-align:right}
.proof-summary:hover{text-decoration:underline}
.proof-detail{max-height:min(560px,70vh);overflow:auto;overflow-wrap:anywhere;user-select:text}
.proof-detail :deep(table){table-layout:fixed;width:100%}
.proof-detail :deep(.el-descriptions__content){white-space:pre-wrap}
summary{cursor:pointer;color:var(--el-color-primary);margin-top:8px}
.warning{color:var(--el-color-danger)}
pre{white-space:pre-wrap;user-select:text}
</style>
