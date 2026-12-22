<template>
  <div class="transfer-search">
    <div class="tools">
      <el-input :validate-event="false" v-model="keyword" clearable maxlength="300" :placeholder="'搜索客户名称、项目名称、'+timeLabel+'、订单号'"
        @focus="open" @input="schedule" @keydown.enter.prevent="search()"/>
      <el-button @click="search()">查询</el-button>
      <el-button v-if="visible" link @click="close">收起</el-button>
    </div>
    <div v-if="visible" v-loading="loading" class="results">
      <span v-if="error">{{error}}</span>
      <span v-else-if="!loading&&!rows.length">未找到项目</span>
      <button v-for="row in rows" :key="row.project_id" type="button" @click="choose(row)">
        {{row.order_no}} · {{row.client_name||'-'}} · {{row.project_name||'-'}} · {{formatBusinessDateTime(row.received_at)||'-'}}
      </button>
      <el-button v-if="more" link type="primary" :disabled="loading" @click="search(true)">加载更多</el-button>
    </div>
    <details v-if="project" :key="project.project_id" ref="detail">
      <summary>已关联 {{project.order_no}} · 项目详情</summary>
      <div class="snapshot">
        <label v-for="[name,value] in fields" :key="name">{{name}}<ReadonlyField source="auto" :model-value="value||'-'"/></label>
      </div>
    </details>
  </div>
</template>
<script setup>
import {computed,onBeforeUnmount,ref} from 'vue'
import api from '@/api'
import {formatBusinessDateTime} from '@/utils/dateTime'
import ReadonlyField from './ReadonlyField.vue'
const props=defineProps({module:String,project:Object})
const emit=defineEmits(['select'])
const timeLabel=computed(()=>props.module==='translation'?'接稿时间':'客户确认时间')
const fields=computed(()=>[['客户名称',props.project.client_name],['项目名称',props.project.project_name],
  [timeLabel.value,formatBusinessDateTime(props.project.received_at)],['订单号',props.project.order_no]])
const keyword=ref(''),rows=ref([]),visible=ref(false),loading=ref(false),more=ref(false),error=ref(''),detail=ref()
let timer,controller,seq=0
function cancel(){
  clearTimeout(timer)
  controller?.abort()
  seq++
  loading.value=false
}
function close(){cancel();visible.value=false}
onBeforeUnmount(cancel)
function open(){if(!visible.value)search()}
function schedule(){
  cancel()
  rows.value=[]
  more.value=false
  if(!keyword.value)return search()
  loading.value=visible.value=true
  timer=setTimeout(search,400)
}
async function search(append=false){
  cancel()
  const id=seq
  controller=new AbortController()
  visible.value=loading.value=true
  error.value=''
  if(!append){rows.value=[];more.value=false}
  try{
    const data=await api.get('/translation-payments/transfer/projects',{
      params:{module:props.module,keyword:keyword.value,offset:rows.value.length},signal:controller.signal})
    if(id!==seq)return
    rows.value=rows.value.concat(data.items)
    more.value=data.has_more
  }catch{
    if(id===seq)error.value='项目加载失败，请重新查询'
  }finally{if(id===seq)loading.value=false}
}
function choose(row){
  close()
  keyword.value=''
  if(detail.value)detail.value.open=false
  emit('select',row)
}
</script>
<style scoped>
.transfer-search{width:100%;min-width:0}
.tools{display:flex;gap:8px}
.results{max-height:220px;overflow:auto;min-height:40px}
.results button{display:block;text-align:left;width:100%;background:none;color:inherit;border:none;padding:8px;cursor:pointer;overflow-wrap:anywhere}
.results button:hover{background:var(--el-fill-color-light)}
summary{cursor:pointer;color:var(--el-color-primary)}
.snapshot{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr));gap:8px}
</style>
