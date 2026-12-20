<template>
  <el-button :loading="loading" @click="load">刷新付款请求</el-button>
  <el-table :data="rows" v-loading="loading" border row-key="id" empty-text="暂无招聘付款请求">
    <el-table-column prop="order_no" label="订单号" width="170"/>
    <el-table-column prop="project_name" label="项目名称" min-width="190"/>
    <el-table-column prop="candidate_name" label="人选" width="120"/>
    <el-table-column prop="month" label="薪资月份" width="110"/>
    <el-table-column label="付款金额" width="150"><template #default="{row}">{{row.currency}} {{row.amount}}</template></el-table-column>
    <el-table-column prop="requester" label="请求人" width="110"/>
    <el-table-column prop="due" label="付款期限" width="125"/>
    <el-table-column prop="payer" label="付款人" width="110"/>
    <el-table-column label="付款日期" width="165"><template #default="{row}">{{formatBusinessDateTimeMinute(row.paid_at)}}</template></el-table-column>
    <el-table-column label="付款状态" fixed="right" width="130"><template #default="{row}"><el-button link :type="row.paid?'success':'primary'" @click="selected=row">{{row.paid?'已付':'未付'}} · 登记／查看</el-button></template></el-table-column>
  </el-table>
  <DispatchPaymentDialog v-if="selected" model-value manage :row="selected" @update:model-value="selected=null" @saved="load"/>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import api from '@/api'
import {ElMessage} from 'element-plus'
import DispatchPaymentDialog from './DispatchPaymentDialog.vue'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
const rows=ref([]),selected=ref(),loading=ref(false)
async function load(){
  loading.value=true
  try{rows.value=await api.get('/projects/recruitment/dispatch-payments/list')}
  catch(e){ElMessage.error(e.detail||'付款请求加载失败')}
  finally{loading.value=false}
}
onMounted(load)
</script>
