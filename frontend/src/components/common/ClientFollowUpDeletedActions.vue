<template>
  <DraggableFormDialog v-model="visible" title="客户跟进行动 · 删除记录" append-to-body
    width="min(1100px, calc(100vw - 32px))" top="5vh" class="follow-up-action-dialog">
    <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
    <el-table v-loading="loading" :data="rows" border empty-text="暂无删除记录">
      <el-table-column label="客户跟进行动" min-width="210"><template #default="{row}">客户跟进行动 · {{dateText(row.action_date)}}</template></el-table-column>
      <el-table-column prop="responsible_name" label="行动主负责人" width="140" />
      <el-table-column prop="client_count" label="客户数" width="90" />
      <el-table-column prop="deleted_by_name" label="删除人" width="140" />
      <el-table-column label="删除时间" width="180"><template #default="{row}">{{formatBusinessDateTime(row.deleted_at)}}</template></el-table-column>
      <el-table-column label="详情" width="110" fixed="right"><template #default="{row}">
        <el-popover trigger="click" placement="left" :width="760" popper-class="deleted-followup-popover" title="客户跟进行动删除详情" @show="detail(row.action_id)">
          <template #reference><el-button link type="primary">查看详情</el-button></template>
          <div v-loading="detailLoading[row.action_id]" class="deleted-action-detail">
            <el-alert v-if="detailErrors[row.action_id]" type="error" :title="detailErrors[row.action_id]" :closable="false"><el-button link @click="detail(row.action_id)">重试</el-button></el-alert>
            <template v-if="cache[row.action_id]">
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item label="行动日期">{{dateText(row.action_date)}}</el-descriptions-item>
                <el-descriptions-item label="行动名称">{{cache[row.action_id].action_name||'-'}}</el-descriptions-item>
                <el-descriptions-item label="行动说明" :span="2">{{cache[row.action_id].action_description||'-'}}</el-descriptions-item>
                <el-descriptions-item label="行动主负责人">{{row.responsible_name||'-'}}</el-descriptions-item>
                <el-descriptions-item label="登记人">{{cache[row.action_id].created_by_name||'-'}}</el-descriptions-item>
                <el-descriptions-item label="登记时间">{{formatBusinessDateTime(cache[row.action_id].created_at)}}</el-descriptions-item>
                <el-descriptions-item label="删除人">{{row.deleted_by_name}}</el-descriptions-item>
                <el-descriptions-item label="删除时间">{{formatBusinessDateTime(row.deleted_at)}}</el-descriptions-item>
              </el-descriptions>
              <h4>负责人层级及分配</h4>
              <div class="archived-text">{{planText(cache[row.action_id])}}</div>
              <h4>客户名单及跟进内容（{{cache[row.action_id].items.length}}）</h4>
              <el-descriptions v-for="item in cache[row.action_id].items" :key="item.id" :title="item.client_short_name||item.client_name" :column="2" border size="small">
                <el-descriptions-item label="客户编号">{{item.client_code||'-'}}</el-descriptions-item>
                <el-descriptions-item label="客户全称">{{item.client_name||'-'}}</el-descriptions-item>
                <el-descriptions-item label="跟进人">{{item.followed_by||'-'}}</el-descriptions-item>
                <el-descriptions-item label="跟进日期">{{dateText(item.followed_on)}}</el-descriptions-item>
                <el-descriptions-item label="跟进时间" :span="2">{{formatBusinessDateTime(item.followed_at)}}</el-descriptions-item>
                <el-descriptions-item label="预定联系人" :span="2">{{item.planned_contact_name||'-'}}</el-descriptions-item>
                <el-descriptions-item label="客户情况说明" :span="2"><div class="archived-text">{{item.customer_description||'-'}}</div></el-descriptions-item>
                <el-descriptions-item label="跟进情况" :span="2"><div class="archived-text">{{item.content||'-'}}</div></el-descriptions-item>
              </el-descriptions>
              <details><summary>修改记录（{{cache[row.action_id].history.length}}）</summary>
                <el-descriptions v-for="(event,index) in cache[row.action_id].history" :key="index" :column="2" border size="small">
                  <el-descriptions-item label="修改人">{{event.actor_name}}</el-descriptions-item>
                  <el-descriptions-item label="修改时间">{{formatBusinessDateTime(event.created_at)}}</el-descriptions-item>
                  <el-descriptions-item label="修改前" :span="2"><div class="archived-text">{{followUpHistoryText(event.before)}}</div></el-descriptions-item>
                  <el-descriptions-item label="修改后" :span="2"><div class="archived-text">{{followUpHistoryText(event.after)}}</div></el-descriptions-item>
                </el-descriptions>
              </details>
            </template>
          </div>
        </el-popover>
      </template></el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total" :page-sizes="[10,20,50]"
      layout="total, sizes, prev, pager, next" @current-change="load" @size-change="page=1;load()" />
    <template #footer><el-button @click="visible=false">关闭</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {ref,reactive,onMounted,onBeforeUnmount} from 'vue'
import api from '@/api'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {followUpHistoryText} from '@/utils/clientFollowUpHistory'
const visible=defineModel({type:Boolean})
const rows=ref([]),page=ref(1),pageSize=ref(10),total=ref(0),loading=ref(false),error=ref('')
const cache=reactive({}),detailLoading=reactive({}),detailErrors=reactive({}),details=new Map()
let request
const dateText=value=>String(value||'').replace(/^(\d{4})-(\d{2})-(\d{2})$/,'$1年$2月$3日')
function planText(value){return followUpHistoryText({...value.plan,kind:'plan',client_names:Object.fromEntries(value.items.map(item=>[item.id,item.client_short_name||item.client_name]))})}
async function load(){
  request?.abort();const current=request=new AbortController();loading.value=true;error.value=''
  try{const data=await api.get('/clients/follow-up-actions/deleted',{params:{page:page.value,page_size:pageSize.value},signal:current.signal});if(!current.signal.aborted){rows.value=data.items;total.value=data.total}}
  catch(e){if(!current.signal.aborted)error.value=getLocalizedErrorMessage(e,'读取删除记录失败')}
  finally{if(!current.signal.aborted)loading.value=false}
}
async function detail(id){
  if(cache[id]||detailLoading[id])return
  const current=new AbortController();details.set(id,current);detailLoading[id]=true;detailErrors[id]=''
  try{const data=await api.get('/clients/follow-up-actions/deleted/'+id,{signal:current.signal});if(!current.signal.aborted)cache[id]=data.snapshot}
  catch(e){if(!current.signal.aborted)detailErrors[id]=getLocalizedErrorMessage(e,'读取删除详情失败')}
  finally{detailLoading[id]=false}
}
onMounted(load)
onBeforeUnmount(()=>{request?.abort();for(const current of details.values())current.abort()})
</script>
<style scoped>
.deleted-action-detail{max-height:min(560px,calc(100vh - 120px));overflow-y:auto;overflow-wrap:anywhere}.archived-text{white-space:pre-wrap;overflow-wrap:anywhere}.el-descriptions{margin-bottom:12px}.el-pagination{margin-top:14px;flex-wrap:wrap}summary{cursor:pointer;padding:12px 0}
</style>
<style>.deleted-followup-popover{max-width:calc(100vw - 32px)}</style>
