<template>
  <el-popover title="查找进账子会话" popper-class="finance-thread-list" ref="pop" trigger="click" placement="bottom-end" :width="540" :popper-style="{maxWidth:'calc(100vw - 32px)'}" @show="load" @hide="stop">
    <template #reference><el-button class="finance-thread-trigger" link type="primary" @mousedown.stop>子会话</el-button></template>
    <b>进账子会话 · {{filtered.length}}</b>
    <div class="filters">
      <el-input v-model="input" placeholder="搜索户名、日期、金额、人员或消息" clearable @keyup.enter="query"/>
      <el-select popper-class="finance-thread-list-filter" v-model="filter" style="width:130px;flex:none">
        <el-option v-for="v in ['全部','@我的','已回复','待回复']" :key="v" :value="v"/>
      </el-select>
      <el-button @click="query">查询</el-button><el-button @click="input=keyword='';filter='全部'">重置</el-button>
    </div>
    <div v-loading="busy" class="results">
      <p v-if="error">{{error}}</p>
      <p v-else-if="!filtered.length&&!busy">暂无符合条件的子会话</p>
      <button v-for="t in filtered" :key="t.id" type="button" @click="select(t)">
        <strong><span v-if="t.messages.some(m=>m.mentioned)" class="mention">@我 · </span>{{t.payer}} · {{t.currency}} {{t.amount||'待核实'}}</strong>
        <div>{{t.at?.slice(0,10)||'日期待核实'}} · {{t.bank}}{{t.transaction_no?' · 第'+t.transaction_no+'笔':''}} · {{t.status}}</div>
        <div>{{t.names.join('、')}} · {{t.messages.length-1}} 条回复</div>
      </button>
    </div>
  </el-popover>
</template>
<script setup>
import {ref,computed,watch,onBeforeUnmount} from 'vue'
import api from '@/api'
import {matchesSearchFields} from '@/utils/searchMatching'
import {showFinanceThread} from '@/utils/financeThreads'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({room:String,openThread:Function})
const pop=ref(),input=ref(''),keyword=ref(''),filter=ref('全部'),rows=ref([]),busy=ref(false),error=ref('')
let timer,request
function query(){clearTimeout(timer);keyword.value=input.value}
watch(input,v=>{clearTimeout(timer);if(!v)query();else timer=setTimeout(query,400)})
const filtered=computed(()=>rows.value.filter(t=>
  (filter.value==='全部'||(filter.value==='@我的'?t.messages.some(m=>m.mentioned):filter.value==='已回复'?t.messages.length>1:t.messages.length===1))
  &&matchesSearchFields([t.payer,t.at,t.amount,t.currency,t.bank,t.status,...t.names,...t.messages.flatMap(m=>[m.author,m.text])],keyword.value)))
function stop(){request?.abort();busy.value=false}
function select(t){(props.openThread||showFinanceThread)(props.room,t.id);pop.value.hide()}
async function load(){
  stop()
  const current=request=new AbortController()
  busy.value=true;error.value='';rows.value=[]
  try{
    const data=await api.get('/incoming-threads/'+props.room,{signal:current.signal})
    if(!current.signal.aborted)rows.value=data
  }catch(e){if(!current.signal.aborted)error.value=getLocalizedErrorMessage(e,'读取子会话失败')}
  finally{if(current===request)busy.value=false}
}
onBeforeUnmount(()=>{clearTimeout(timer);stop()})
</script>
<style scoped>
:global(.finance-thread-list){z-index:100028!important}
:global(.finance-thread-list-filter){z-index:100030!important}
.filters{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}.filters .el-input{flex:1;min-width:165px}
.results{max-height:min(470px,57vh);min-height:60px;overflow:auto}
.results button{display:block;text-align:left;width:100%;border:0;border-top:1px solid #e5ebf2;background:white;padding:10px;color:#475569;line-height:1.7;cursor:pointer;overflow-wrap:anywhere}
.results button:hover{background:#eff6ff}.results strong{color:#155aa8}.mention{color:#be341c}
</style>
