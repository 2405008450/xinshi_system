<template>
  <section class="manager-deals">
    <div class="controls">
      <el-date-picker v-model="dateRange" type="daterange" value-format="YYYY-MM-DD" start-placeholder="开始日期" end-placeholder="结束日期" range-separator="至" />
      <el-button type="primary" :loading="loading" @click="refresh">查询</el-button>
      <el-button @click="reset">重置</el-button>
    </div>
    <p class="note">按新咨询记录中的客户经理及咨询时间（UTC+8）统计；接单数量为全部咨询记录数，成交数量为当前状态“已确认”的记录数，成交率＝成交数量÷接单数量。同一客户多次咨询分别计数，未指定日期时包含全部记录。点击饼图或“查看项目类型”查看该经理的项目。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-loading="loading">
      <div class="totals">接单数量 <strong>{{ total }}</strong> 成交数量 <strong>{{ won }}</strong> 成交率 <strong>{{ percent(won,total) }}</strong></div>
      <el-empty v-if="!managers.length && !loading" description="当前范围暂无咨询记录" />
      <div class="manager-grid">
        <article v-for="manager in managers" :key="manager.id" :class="{selected: selectedId === manager.id}">
          <h4>{{ manager.name }} · 成交率 {{ manager.rate.toFixed(2) }}%</h4>
          <ProjectStatusPie :title="`${manager.name}成交率`" unit="条咨询" :columns="pieColumns" :counts="{won:{count:manager.confirmed},other:{count:manager.count-manager.confirmed}}" @select="selectManager(manager)" />
          <div>接单 {{ manager.count }} · 成交 {{ manager.confirmed }} <el-button link type="primary" @click="selectManager(manager)">查看项目类型</el-button></div>
        </article>
      </div>
    </div>
    <template v-if="selectedManager">
      <h4>{{ selectedManager.name }} · 各项目类型 <el-button link type="primary" @click="selectType(null)">查看全部项目</el-button></h4>
      <el-table :data="selectedManager.types" stripe max-height="360">
        <el-table-column prop="type" label="项目类型" min-width="180" />
        <el-table-column label="接单数量" min-width="100"><template #default="{row}"><el-button link type="primary" @click="selectType(row.type)">{{ row.count }}</el-button></template></el-table-column>
        <el-table-column label="成交数量" min-width="100"><template #default="{row}"><el-button link type="primary" @click="selectType(row.type,true)">{{ row.confirmed }}</el-button></template></el-table-column>
        <el-table-column label="成交率" min-width="110"><template #default="{row}">{{ row.rate.toFixed(2) }}%</template></el-table-column>
        <el-table-column label="详情" width="130" fixed="right"><template #default="{row}"><el-button link type="primary" @click="selectType(row.type)">查看具体项目</el-button></template></el-table-column>
      </el-table>
      <h4>{{ selectedManager.name }} · {{ selectedType || '全部项目类型' }} · {{ confirmedOnly ? '成交项目' : '全部项目' }}</h4>
      <el-alert v-if="recordsError" :title="recordsError" type="error" :closable="false" />
      <el-table v-loading="recordsLoading" :data="items" stripe max-height="430">
        <el-table-column prop="consultation_code" label="咨询编号" min-width="150" />
        <el-table-column prop="project_name" label="项目名称" min-width="180" show-overflow-tooltip />
        <el-table-column prop="client_name" label="客户名称" min-width="160" show-overflow-tooltip />
        <el-table-column prop="consultation_type" label="项目类型" min-width="140" />
        <el-table-column label="咨询状态" min-width="100"><template #default="{row}">{{ statusLabel(row.status) }}</template></el-table-column>
        <el-table-column label="咨询时间" min-width="180"><template #default="{row}">{{ formatBusinessDateTimeMinute(row.consultation_time) }}</template></el-table-column>
        <el-table-column label="详情" width="110" fixed="right"><template #default="{row}">
          <el-popover trigger="click" placement="left" :width="760" title="咨询项目详情" :popper-style="{maxWidth:'calc(100vw - 32px)'}">
            <template #reference><el-button link type="primary">查看详情</el-button></template>
            <div class="detail-scroll"><el-descriptions :column="2" border size="small">
              <el-descriptions-item label="咨询编号">{{ row.consultation_code }}</el-descriptions-item>
              <el-descriptions-item label="项目名称">{{ row.project_name || '-' }}</el-descriptions-item>
              <el-descriptions-item label="客户名称">{{ row.client_name || row.client_short_name || '-' }}</el-descriptions-item>
              <el-descriptions-item label="客户经理">{{ selectedManager.name }}</el-descriptions-item>
              <el-descriptions-item label="项目类型">{{ row.consultation_type }}</el-descriptions-item>
              <el-descriptions-item label="咨询状态">{{ statusLabel(row.status) }}</el-descriptions-item>
              <el-descriptions-item label="咨询时间">{{ formatBusinessDateTimeMinute(row.consultation_time) }}</el-descriptions-item>
              <el-descriptions-item label="联系人">{{ row.contact_name || '-' }}</el-descriptions-item>
              <el-descriptions-item label="客户来源">{{ row.client_source || '-' }}</el-descriptions-item>
              <el-descriptions-item label="来源关键词">{{ row.source_keyword || '-' }}</el-descriptions-item>
              <el-descriptions-item label="咨询描述" :span="2">{{ row.consultation_description || '-' }}</el-descriptions-item>
              <el-descriptions-item label="跟进备注" :span="2">{{ row.follow_up_remarks || '-' }}</el-descriptions-item>
              <el-descriptions-item label="未成交原因" :span="2">{{ row.failure_reason ? [row.failure_reason.reason,row.failure_reason.details].filter(Boolean).join('：') : '-' }}</el-descriptions-item>
            </el-descriptions></div>
          </el-popover>
        </template></el-table-column>
      </el-table>
      <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10,20,50]" :total="recordTotal" layout="total, sizes, prev, pager, next" @current-change="loadRecords" @size-change="page=1;loadRecords()" />
    </template>
  </section>
</template>

<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import ProjectStatusPie from '@/components/common/ProjectStatusPie.vue'
import {getManagerDeals,getManagerDealRecords} from '@/api/customerSources'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
import {useFilterSession} from '@/composables/useFilterSession'
const dateRange=ref(null),selectedId=ref(null),selectedType=ref(null),confirmedOnly=ref(false)
useFilterSession('manager-deals',{dateRange,selectedId,selectedType,confirmedOnly})
const managers=ref([]),loading=ref(false),error=ref(''),recordsError=ref(''),recordsLoading=ref(false),items=ref([]),page=ref(1),pageSize=ref(20),recordTotal=ref(0)
const pieColumns=[{key:'won',label:'已成交（已确认）'},{key:'other',label:'未成交及跟进中'}]
const selectedManager=computed(()=>managers.value.find(row=>row.id===selectedId.value))
const total=computed(()=>managers.value.reduce((sum,row)=>sum+row.count,0)),won=computed(()=>managers.value.reduce((sum,row)=>sum+row.confirmed,0))
const percent=(value,count)=>count?(value/count*100).toFixed(2)+'%':'0.00%'
const statusLabel=value=>({pending:'待处理',following:'跟进中',emphasis:'重点跟进',success:'已确认',failed:'未成交'}[value]||value||'-')
const params=()=>dateRange.value?.length===2?{start:dateRange.value[0],end:dateRange.value[1]}:{}
const cancelled=e=>e?.code==='ERR_CANCELED'||e?.name==='AbortError'
let summaryController,recordsController,summarySequence=0,recordsSequence=0
async function refresh(){
  summaryController?.abort();recordsController?.abort();++recordsSequence
  const sequence=++summarySequence;summaryController=new AbortController()
  loading.value=true;error.value='';recordsError.value='';items.value=[];recordTotal.value=0;recordsLoading.value=false;managers.value=[];page.value=1
  try{
    const data=await getManagerDeals(params(),{signal:summaryController.signal})
    if(sequence!==summarySequence)return
    managers.value=data.managers
    if(selectedManager.value)await loadRecords()
  }catch(e){if(sequence===summarySequence&&!cancelled(e))error.value=typeof e?.response?.data?.detail==='string'?e.response.data.detail:'客户经理成交数据加载失败，请重试'}
  finally{if(sequence===summarySequence)loading.value=false}
}
async function loadRecords(){
  recordsController?.abort();const sequence=++recordsSequence
  if(!selectedManager.value)return
  recordsController=new AbortController();recordsLoading.value=true;recordsError.value='';items.value=[]
  try{
    const data=await getManagerDealRecords({...params(),manager_id:selectedId.value,...(selectedType.value!==null?{project_type:selectedType.value}:{}),confirmed_only:confirmedOnly.value,page:page.value,page_size:pageSize.value},{signal:recordsController.signal})
    if(sequence!==recordsSequence)return
    items.value=data.items;recordTotal.value=data.total;page.value=data.page
  }catch(e){if(sequence===recordsSequence&&!cancelled(e)){recordTotal.value=0;recordsError.value='项目明细加载失败，请重新点击查看'}}
  finally{if(sequence===recordsSequence)recordsLoading.value=false}
}
function selectManager(manager){selectedId.value=manager.id;selectType(null)}
function selectType(type,confirmed=false){selectedType.value=type;confirmedOnly.value=confirmed;page.value=1;loadRecords()}
function reset(){selectedId.value=null;selectedType.value=null;confirmedOnly.value=false;if(dateRange.value)dateRange.value=null;else refresh()}
watch(dateRange,refresh,{immediate:true})
onBeforeUnmount(()=>{++summarySequence;++recordsSequence;summaryController?.abort();recordsController?.abort()})
</script>
<style scoped>
.controls{display:flex;flex-wrap:wrap;gap:12px;align-items:center}.controls :deep(.el-date-editor){max-width:100%;flex:0 1 350px}.note{font-size:12px;color:var(--el-text-color-secondary);line-height:1.8}.totals{display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin:24px 0}.totals strong{font-size:26px;margin-right:16px}.manager-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:16px}.manager-grid article{border:1px solid var(--el-border-color-light);border-radius:8px;padding:16px;min-width:0}.manager-grid article.selected{border-color:#334155}.manager-grid h4{margin:0 0 10px}.manager-grid :deep(.statistics-pie){flex-direction:column;gap:12px;border:0;padding:0}.manager-grid :deep(.statistics-pie svg){width:180px}.manager-grid :deep(.statistics-pie-legend){gap:6px}.detail-scroll{max-height:560px;overflow-y:auto;overflow-wrap:anywhere}.detail-scroll :deep(.el-descriptions__cell){white-space:pre-wrap;word-break:break-word}.el-pagination{margin-top:16px;max-width:100%;overflow-x:auto}
</style>
