<template>
 <section v-loading="loading" class="currency-rate-settings">
  <p>1单位外币折合人民币；人民币固定为1。初始值采用最新已公布参考价，实际参考日期及来源逐项列出。修改后用于统计折算。</p>
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
  <el-alert v-if="data&&!data.ready" title="汇率存储尚未初始化，目前仅显示参考值，暂不可保存" type="warning" :closable="false" />
  <el-tabs v-model="tab"><el-tab-pane label="当前汇率" name="rates">
   <AppForm ref="formRef" :model="form" data-auto-draft="off" @submit.prevent="save">
    <el-table :data="rows" size="small" max-height="350" border><el-table-column label="货币" width="140"><template #default="{row}">{{row.code}} {{row.name}}</template></el-table-column><el-table-column label="折合人民币" min-width="180"><template #default="{row}"><ReadonlyField v-if="row.code==='CNY'||!canEdit" :model-value="form.rates[row.code]" source="auto" /><el-form-item v-else :prop="'rates.'+row.code" :rules="[{required:true,validator:validateRate,trigger:'blur'}]"><el-input v-model="form.rates[row.code]" :aria-label="row.code+'人民币汇率'" inputmode="decimal" /></el-form-item></template></el-table-column><el-table-column label="参考日期／来源" width="170"><template #default="{row}">{{row.reference_date}}<br/><a v-if="!row.manual" :href="row.source" target="_blank" rel="noopener noreferrer">{{row.code==='BRL'||row.code==='IDR'?'中行折算价':'官方中间价'}}</a><span v-else>人工设置</span></template></el-table-column></el-table>
    <template v-if="canEdit"><div class="currency-add"><el-input v-model="newCode" placeholder="新增货币代码，如 TWD" maxlength="3" aria-label="新增货币代码" /><el-button @click="addCurrency">新增货币</el-button></div><el-form-item label="修改原因" prop="reason" :rules="[{required:true,whitespace:true,message:'请填写修改原因',trigger:'blur'}]"><el-input v-model="form.reason" maxlength="500" /></el-form-item></template>
    <div class="currency-actions"><el-button :disabled="saving" @click="load">刷新</el-button><el-button v-if="canEdit" type="primary" :loading="saving" :disabled="!data?.ready" @click="save">保存汇率</el-button></div>
   </AppForm>
   <p v-if="data?.updated_at">最近修改：{{data.updated_by_name}} · {{formatBusinessDateTime(data.updated_at)}}</p>
  </el-tab-pane><el-tab-pane label="修改记录" name="history" lazy><el-table :data="history.items" size="small" border max-height="400"><el-table-column prop="actor_name" label="操作人" width="100"/><el-table-column label="时间" width="170"><template #default="{row}">{{formatBusinessDateTime(row.created_at)}}</template></el-table-column><el-table-column label="修改前 → 修改后" min-width="210"><template #default="{row}"><div v-for="change in row.changes" :key="change.currency">{{change.currency}}：{{change.before?.rate??'未设置'}} → {{change.after.rate}}</div></template></el-table-column><el-table-column prop="reason" label="原因" min-width="160"/></el-table><el-pagination v-model:current-page="historyPage" v-model:page-size="historySize" :page-sizes="[10,20,50]" :total="history.total" layout="total,sizes,prev,pager,next" @current-change="loadHistory" @size-change="historyPage=1;loadHistory()"/></el-tab-pane></el-tabs>
 </section>
</template>
<script setup>
import {computed,onMounted,ref,reactive,watch} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import ReadonlyField from './ReadonlyField.vue'
import {hasPermission} from '@/utils/permission'
import {formatBusinessDateTime} from '@/utils/dateTime'
const canEdit=hasPermission('finance:write'),loading=ref(false),saving=ref(false),error=ref(''),data=ref(null),tab=ref('rates'),newCode=ref(''),formRef=ref()
const form=reactive({rates:{},reason:''}),history=ref({items:[],total:0}),historyPage=ref(1),historySize=ref(20)
const rows=computed(()=>Object.entries(data.value?.rates||{}).map(([code,item])=>({code,...item})))
function validateRate(rule,value,callback){callback(/^(?:\d+)(?:\.\d{1,8})?$/.test(value)&&Number(value)>0&&Number(value)<=1000000?undefined:new Error('请输入大于0的汇率，最多8位小数'))}
async function load(){if(saving.value)return;loading.value=true;error.value='';try{data.value=await api.get('/currency-rates');form.rates=Object.fromEntries(Object.entries(data.value.rates).map(([code,item])=>[code,item.rate]));form.reason=''}catch(e){error.value=e.detail||'汇率读取失败'}finally{loading.value=false}}
function addCurrency(){const code=newCode.value.trim().toUpperCase();if(!/^[A-Z]{3}$/.test(code))return ElMessage.warning('请输入3位英文字母货币代码');if(data.value.rates[code])return ElMessage.warning('该货币已存在');data.value.rates={...data.value.rates,[code]:{name:code,rate:'',reference_date:'待保存',manual:true}};form.rates[code]='';newCode.value=''}
async function save(){try{await formRef.value.validate()}catch{return}if(saving.value)return;saving.value=true;error.value='';try{data.value=await api.put('/currency-rates',{revision:data.value.revision,rates:form.rates,reason:form.reason});form.reason='';ElMessage.success('汇率已保存，修改记录已保留');window.dispatchEvent(new Event('currency-rates-changed'));historyPage.value=1;historySeq++;historyReady=false;if(tab.value==='history')await loadHistory()}catch(e){error.value=e.detail||'保存失败，请稍后重试'}finally{saving.value=false}}
let historyReady=false,historySeq=0
async function loadHistory(){
 const seq=++historySeq
 historyReady=false
 try{
   const result=await api.get('/currency-rates/history',{params:{page:historyPage.value,limit:historySize.value}})
   if(seq===historySeq){history.value=result;historyReady=true}
 }catch(e){if(seq===historySeq)error.value=e.detail||'修改记录读取失败'}
}
watch(tab,value=>{if(value==='history'&&!historyReady)loadHistory()});onMounted(load)
</script>
<style scoped>.currency-rate-settings{min-width:0}.currency-rate-settings p{font-size:12px;color:#64748b;line-height:1.6}.currency-rate-settings :deep(.el-form-item){margin:6px 0}.currency-actions,.currency-add{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.currency-add .el-input{width:210px}.currency-actions{justify-content:flex-end}</style>
