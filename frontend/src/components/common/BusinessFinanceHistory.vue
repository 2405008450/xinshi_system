<template>
  <details :key="`${module}:${projectId}`" class="business-finance-history">
    <summary><strong>调整记录（{{total}}）</strong></summary>
    <el-alert v-if="error" :title="error" type="warning" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert>
    <div v-loading="loading"><el-collapse><el-collapse-item v-for="item in rows" :key="item.id" :name="item.id" :title="'第'+item.revision+'次 · '+item.actor_name+' · '+formatBusinessDateTime(item.created_at)"><el-descriptions :column="1" border><el-descriptions-item v-for="(value,label) in {调整前:item.before,调整后:item.after}" :key="label" :label="label"><div v-if="value.salary_pricing">{{value.salary_period==='annual'?'年薪':'月薪'}}：{{value.salary_basis??'待填写'}} × {{value.salary_multiplier??'待填写'}}倍</div><pre>{{financeSummary(value)}}</pre></el-descriptions-item></el-descriptions></el-collapse-item></el-collapse><el-empty v-if="!loading&&!error&&!rows.length" description="暂无调整记录" :image-size="45"/></div>
    <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10,20,50]" :total="total" layout="total, sizes, prev, pager, next" @current-change="load" @size-change="page=1;load()"/>
  </details>
</template>
<script setup>
import {onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {financeSummary} from '@/utils/interpretationCustomerFinance'
const props=defineProps({module:String,projectId:String,revision:Number})
const rows=ref([]),total=ref(0),page=ref(1),pageSize=ref(10),loading=ref(false),error=ref('')
let controller,sequence=0
async function load(){controller?.abort();if(!props.projectId)return;const request=controller=new AbortController(),seq=++sequence;loading.value=true;error.value='';try{const data=await api.get(`/business-finance/${props.module}/project/${props.projectId}/history`,{params:{page:page.value,page_size:pageSize.value},signal:request.signal});if(seq===sequence){rows.value=data.items;total.value=data.total}}catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'调整记录加载失败')}finally{if(seq===sequence)loading.value=false}}
watch(()=>[props.module,props.projectId,props.revision],()=>{page.value=1;void load()},{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style scoped>.business-finance-history{margin-top:18px}.business-finance-history pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}.business-finance-history>summary{font-size:14px;cursor:pointer;margin-bottom:12px}.business-finance-history .el-pagination{margin-top:12px}</style>
