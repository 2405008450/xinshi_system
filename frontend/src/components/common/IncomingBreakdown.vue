<template>
  <div class="breakdown">
    <component v-for="group in report.sections" :is="group.foldable?'details':'div'" :key="group.label" class="check">
      <summary v-if="group.foldable">
        <strong>{{group.label}}：</strong><span :class="{alert:group.first.warning}">{{group.first.text}}</span>
      </summary>
      <strong v-if="!group.foldable">{{group.label}}：</strong>
      <div>
        <div v-for="item in group.items" :key="item.text" :class="{alert:item.warning, matched:item.matched, near:item.near}">
          <el-popover v-if="interactive && item.detail && row.receipt && !row.archived_override"
            :ref="el=>el?popovers.set(item,el):popovers.delete(item)"
            :trigger="viewing===item||price?.item===item?'focus':'click'" placement="left" :width="760" :persistent="false"
            :popper-style="{maxWidth:'calc(100vw - 32px)',height:'min(600px, calc(100vh - 32px))'}"
            title="进账核对详情" @show="load()">
            <template #reference><button type="button" class="detail-link" @click.stop>{{item.text}}</button></template>
            <div v-if="loading" role="status">{{data?.missing?'正在查询当前台账…':'正在读取进账核对明细…'}}</div>
            <div v-else-if="stale" role="alert">这笔流水的核对结果已更新，请刷新列表后再打开明细。无需再次核对。</div>
            <div v-else-if="error">{{error}} <el-button link type="primary" @click="load(data?.missing?'current':'saved')">重试</el-button></div>
            <div v-else-if="data?.missing">
              未找到本次核对保存的明细。已保留原统计，尚未查询当前台账。
              <el-button type="primary" link @click.stop="load('current')">按当前台账查询（只读）</el-button>
            </div>
            <IncomingComparison v-else-if="data" :data="data" :row="row" :kind="item.detail"
              :load-orders="loadOrders"
              @price="order=>openPrice(item,order)"
              @viewing="viewing=$event?item:null"
              :on-candidate="onCandidate?candidate=>{popovers.get(item)?.hide();onCandidate(candidate)}:undefined"/>
          </el-popover>
          <template v-else>{{item.text}}</template>
          <slot v-if="item.text.startsWith('跨四类项目核对应收')" name="query"/>
        </div>
        <details v-if="group.other?.length" :key="group.label">
          <summary>其他{{group.label}}情况（{{group.other.length}}）</summary>
          <small>本账户未涉及或未记录的情况，仅供核实。</small>
          <ol>
            <li v-for="text in group.other" :key="text">{{text}}</li>
          </ol>
        </details>
      </div>
    </component>
    <component v-if="price" :is="price.component" :key="price.key" ref="editor"
      v-bind="price.options"/>
  </div>
</template>

<script setup>
import { computed, ref, shallowRef, watch, onBeforeUnmount, nextTick } from 'vue'
import {ElMessage} from 'element-plus'
import {hasPermission} from '@/utils/permission'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import IncomingComparison from './IncomingComparison.vue'
import { incomingBreakdown } from '@/utils/incomingMatchDetails'
import { accountsWithoutPayerName } from '@/utils/incomingAccounts'
import { formatBusinessDateTime } from '@/utils/dateTime'
const props=defineProps({row:{type:Object,required:true},interactive:Boolean,onCandidate:Function})
const data=shallowRef(null),loading=ref(false),error=ref('')
const stale=ref(false)
const popovers=new WeakMap()
const price=shallowRef(null),editor=ref()
let priceKey=0
async function openPrice(item,order){
  const canWrite=hasPermission('projects:write')
  const translation=order.module==='translation',oral=order.module==='interpretation'
  if(translation&&!canWrite)return ElMessage.warning('当前账号没有编辑笔译价格与付款的权限')
  const key=++priceKey
  try{
    const component=translation?await import('@/views/project/translation/CustomerFinance.vue')
      :oral?await import('./InterpretationFinanceEditor.vue'):await import('@/views/project/BusinessFinance.vue')
    if(key!==priceKey)return
    const options=translation?{editorOnly:true}:oral?{targetId:order.id,canWrite,hideTrigger:true}
      :{editorOnly:true,moduleOverride:order.module,editorRow:order}
    price.value={key,item,component:component.default,options}
    await nextTick()
    if(key!==priceKey)return
    if(translation)await editor.value.editPaymentProject(order)
    if(oral)await editor.value.open()
  }catch(e){
    if(key===priceKey)ElMessage.error(getLocalizedErrorMessage(e,'价格与付款加载失败'))
  }
}
const viewing=shallowRef(null)
let request,orderRequest
const version=computed(()=>props.row.comparison_ref||props.row.processed_at||'')
watch(()=>[props.row.receipt,props.row.image,props.row.line,props.row.manager_id,version.value].join('/'),()=>{
  request?.abort()
  orderRequest=undefined
  priceKey++
  price.value=null
  loading.value=false
  data.value=null
  stale.value=false
  error.value=''
})
onBeforeUnmount(()=>{priceKey++;request?.abort()})
function queryDetails(mode,signal){
  const {receipt,image,line,manager_id}=props.row
  return api.get('/incoming-assignments/'+receipt+'/'+image+'/'+line+'/comparison',
    {params:{version:version.value,manager_id,mode},signal,retry:false,timeout:360000})
}
function loadOrders(){
  if(!orderRequest){
    const {signal}=request
    orderRequest=queryDetails('orders',signal).then(result=>{
      if(!signal.aborted&&data.value)data.value.order_details=result.order_details||{}
      return result.order_details
    }).catch(e=>{
      if(!signal.aborted)orderRequest=undefined
      throw e
    })
  }
  return orderRequest
}
async function load(mode='saved'){
  if(loading.value||data.value&&mode==='saved')return
  request?.abort()
  orderRequest=undefined
  const {signal}=request=new AbortController()
  loading.value=true
  stale.value=false
  error.value=''
  try{
    const response=await queryDetails(mode,signal)
    if(!signal.aborted)data.value=response
  }catch(e){
    if(signal.aborted)return
    if((e.response?.status??e.status)===409)stale.value=true
    else error.value=getLocalizedErrorMessage(e,'核对明细加载失败')
  }finally{if(!signal.aborted)loading.value=false}
}
const report=computed(()=>{
  const row=props.row
  const result=incomingBreakdown(row,!row.at?'':row.date_only?row.at.slice(0,10):formatBusinessDateTime(row.at))
  if(props.interactive && !accountsWithoutPayerName.includes(row.account) && row.amount_comparison && row.amount_comparison.payer_count==null)
    result.sections.push({label:'交叉匹配',items:[{text:'查看客户名、金额和日期同时符合的项目（当前台账）',detail:'combined_date'}]})
  for(const group of result.sections){
    if(!['金额','客户名','日期'].includes(group.label)||!group.items.length)continue
    group.foldable=true
    group.first=group.items[0]
    // 星号客户等记录的首行也可能是明细入口，展开后保留可点击链接。
    if(!group.first.detail)group.items=group.items.slice(1)
  }
  return result
})
</script>

<style scoped>
.breakdown { overflow-wrap:anywhere; line-height:1.55; }
.check { margin-block:5px; }
div.check { display:flex; }
details.check>summary { color:inherit; }
details.check>div { padding-inline-start:1.25em; }
.check strong { flex:none; }
.alert { color:var(--el-color-danger); }
.matched { color:var(--el-color-success); }
.near { color:var(--el-color-warning); }
.detail-link { font:inherit;color:inherit;border:0;background:none;text-align:left;padding:0;cursor:pointer;text-decoration:underline;text-underline-offset:3px;white-space:normal }
details { margin-block:6px; color:var(--el-text-color-regular); }
summary { cursor:pointer; color:var(--el-color-primary); }
ol { margin:4px 0; padding-left:1.6em; }
li { margin:4px 0; }
</style>
