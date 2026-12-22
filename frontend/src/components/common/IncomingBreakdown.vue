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
            :trigger="viewing===item?'focus':'click'" placement="left" :width="760" :persistent="false"
            :popper-style="{maxWidth:'calc(100vw - 32px)'}" title="进账核对详情" @show="load">
            <template #reference><button type="button" class="detail-link" @click.stop>{{item.text}}</button></template>
            <div v-if="loading" role="status">{{row.comparison_ref?'正在读取核对明细…':'旧记录仅保存了数量，正在按当前台账查询，请稍候…'}}</div>
            <div v-else-if="error">{{error}} <el-button link type="primary" @click="load">重试</el-button></div>
            <IncomingComparison v-else-if="data" :data="data" :row="row" :kind="item.detail"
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
    <small v-if="interactive && data && !row.amount_comparison?.dates && !data.saved">明细按当前台账查询，未改写原核对结果。</small>
  </div>
</template>

<script setup>
import { computed, ref, shallowRef, watch, onBeforeUnmount } from 'vue'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import IncomingComparison from './IncomingComparison.vue'
import { incomingBreakdown } from '@/utils/incomingMatchDetails'
import { formatBusinessDateTime } from '@/utils/dateTime'
const props=defineProps({row:{type:Object,required:true},interactive:Boolean,onCandidate:Function})
const data=shallowRef(null),loading=ref(false),error=ref('')
const popovers=new WeakMap()
const viewing=shallowRef(null)
let request
const version=computed(()=>props.row.comparison_ref||props.row.processed_at||'')
watch(()=>[props.row.receipt,props.row.image,props.row.line,props.row.manager_id,version.value].join('/'),()=>{
  request?.abort()
  loading.value=false
  data.value=null
  error.value=''
})
onBeforeUnmount(()=>request?.abort())
async function load(){
  if(loading.value||data.value)return
  const {receipt,image,line,manager_id}=props.row
  const {signal}=request=new AbortController()
  loading.value=true
  error.value=''
  try{
    const response=await api.get('/incoming-assignments/'+receipt+'/'+image+'/'+line+'/comparison',
      {params:{version:version.value,manager_id},signal,retry:false,timeout:360000})
    if(!signal.aborted)data.value=response
  }catch(e){
    if(!signal.aborted)error.value=getLocalizedErrorMessage(e,'核对明细加载失败')
  }finally{if(!signal.aborted)loading.value=false}
}
const report=computed(()=>{
  const row=props.row
  const result=incomingBreakdown(row,!row.at?'':row.date_only?row.at.slice(0,10):formatBusinessDateTime(row.at))
  if(props.interactive && row.amount_comparison && row.amount_comparison.payer_count==null)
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
