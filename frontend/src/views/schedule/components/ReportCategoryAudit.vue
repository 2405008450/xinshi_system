<template>
 <section class="category-audit"><header><el-input v-model="keyword" clearable placeholder="姓名、账号、任意层级分类，多关键词" aria-label="分类新增记录搜索" @keyup.enter="query" /><el-select v-model="sender" filterable clearable placeholder="新增人员" @change="query"><el-option v-for="person in people" :key="person.id" :value="person.id" :label="person.name" /></el-select><el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" start-placeholder="新增开始日期" end-placeholder="新增结束日期" @change="query" /><el-button @click="query">查询</el-button><el-button @click="reset">重置</el-button></header>
  <p>后续新增分类自动记录实际新增时间（UTC+8）；历史未记录的时间不补造。</p><el-alert v-if="error" :title="error" type="error" :closable="false" /><DepartmentPagedList :items="result.items||[]" grouped server v-model:page="page" v-model:page-size="pageSize" :total="result.total||0" @change="load"><template #default="{ rows: departmentRows }"><el-table :data="departmentRows" border v-loading="loading"><el-table-column prop="name" label="新增人员" width="140" /><el-table-column prop="path" label="完整分类路径" min-width="350" /><el-table-column label="层级" width="100"><template #default="{row}">{{row.level}}级</template></el-table-column><el-table-column label="新增时间" width="190"><template #default="{row}">{{row.created_at?formatBusinessDateTime(row.created_at):'历史未记录'}}</template></el-table-column></el-table></template></DepartmentPagedList>
  <p>{{result.basis}}</p>
 </section>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import DepartmentPagedList from '@/components/common/DepartmentPagedList.vue'
import {onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {getReportCategoryAudit} from '@/api/tasks'
import {formatBusinessDateTime} from '@/utils/dateTime'
const keyword=ref(''),sender=ref(''),dates=ref([]),result=ref({}),people=ref([]),page=ref(1),pageSize=ref(20),loading=ref(false),error=ref('')
useFilterSession("views/schedule/components/ReportCategoryAudit.vue", { keyword, page, pageSize })

let controller,sequence=0,timer
async function load(){controller?.abort();controller=new AbortController();const current=++sequence;loading.value=true;error.value='';try{const data=await getReportCategoryAudit({keyword:keyword.value,sender_id:sender.value||undefined,date_from:dates.value?.[0],date_to:dates.value?.[1],page:page.value,page_size:pageSize.value},{signal:controller.signal});if(current===sequence){result.value=data;if(!sender.value)people.value=data.people||people.value}}catch(e){if(current===sequence&&e.code!=='ERR_CANCELED'){result.value={};error.value=e.detail||'读取分类新增记录失败'}}finally{if(current===sequence)loading.value=false}}
function query(){clearTimeout(timer);page.value=1;load()}
function reset(){keyword.value='';sender.value='';dates.value=[];query()}
watch(keyword,value=>{clearTimeout(timer);if(!value.trim())query();else timer=setTimeout(query,400)})
onMounted(()=>{load();window.addEventListener('work-report-category-created',query)});onBeforeUnmount(()=>{window.removeEventListener('work-report-category-created',query);sequence++;controller?.abort();clearTimeout(timer)})
</script>
<style scoped>.category-audit{display:grid;gap:12px}.category-audit header{display:flex;align-items:center;flex-wrap:wrap;gap:12px}.category-audit header>.el-input{width:340px}.category-audit header>.el-select{width:180px}.category-audit p{font-size:13px;color:#64748b}</style>
