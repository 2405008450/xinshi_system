<template>
 <el-card class="change-history"><template #header><div class="change-history-heading"><strong>修改记录</strong><ModuleHelpEntry /></div></template>
  <CollapsibleHint><p>修改前后内容、修改人、修改时间由系统记录。普通账号查看本人操作，系统管理员可查询系统记录；敏感凭据不记录原值。历史已有专门记录仍在原入口查看，不补造过去的修改历史。</p></CollapsibleHint>
  <div class="change-history-filters"><el-input v-model="keyword" clearable :placeholder="contentSearch?'搜索模块、记录、修改人或内容':'搜索模块、记录或修改人（内容搜索受权限限制）'" @keyup.enter="query" /><el-select v-model="resource" clearable filterable placeholder="全部数据表／模块" @change="query"><el-option v-for="name in resources" :key="name" :value="name" :label="changeResourceLabel(name)" /></el-select><el-button @click="query">查询</el-button><el-button @click="reset">重置</el-button></div>
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
  <el-table :data="items" border v-loading="loading" max-height="65vh"><el-table-column type="expand"><template #default="{row}"><div class="change-history-detail"><h4>修改前后对比 · {{row.actor_name}} · {{formatBusinessDateTime(row.occurred_at)}}</h4><el-table :data="diffRows(row)" border><el-table-column prop="label" label="字段" width="220" /><el-table-column label="修改前"><template #default="{row:cell}"><pre>{{formatValue(cell.before,cell.field)}}</pre></template></el-table-column><el-table-column label="修改后"><template #default="{row:cell}"><pre>{{formatValue(cell.after,cell.field)}}</pre></template></el-table-column></el-table></div></template></el-table-column><el-table-column label="所属模块" min-width="180"><template #default="{row}">{{changeResourceLabel(row.resource)}}</template></el-table-column><el-table-column prop="record_label" label="业务记录" min-width="240" show-overflow-tooltip /><el-table-column label="操作" width="100"><template #default="{row}">{{({create:'新增',update:'修改',delete:'删除'})[row.operation]}}</template></el-table-column><el-table-column prop="actor_name" label="修改人" width="130" /><el-table-column label="修改时间（UTC+8）" width="205"><template #default="{row}">{{formatBusinessDateTime(row.occurred_at)}}</template></el-table-column></el-table>
  <el-pagination v-model:current-page="page" v-model:page-size="limit" :page-sizes="[10,20,50]" :total="total" layout="total,sizes,prev,pager,next" @current-change="load" @size-change="query" />
 </el-card>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {ref,watch,onMounted,onBeforeUnmount} from 'vue'
import api from '@/api'
import {changeResourceLabel,changeFieldLabel,changeValueLabel} from '@/utils/systemChangeLabels'
import ModuleHelpEntry from '@/components/common/ModuleHelpEntry.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
const keyword=ref(''),resource=ref(''),items=ref([]),resources=ref([]),page=ref(1),limit=ref(20),total=ref(0),loading=ref(false),error=ref('')
useFilterSession("views/system/ChangeHistory.vue", { keyword, resource, page })

const contentSearch=ref(true)
let timer,controller,sequence=0
function query(){page.value=1;load()}
function reset(){keyword.value='';resource.value='';query()}
async function load(){clearTimeout(timer);controller?.abort();controller=new AbortController();const seq=++sequence;loading.value=true;error.value='';try{const result=await api.get('/change-history',{params:{keyword:keyword.value,resource:resource.value,page:page.value,limit:limit.value},signal:controller.signal});if(seq===sequence){items.value=result.items;total.value=result.total;resources.value=result.resources;contentSearch.value=result.content_search_available!==false;if(!result.ready)error.value='修改记录表尚未初始化'}}catch(e){if(seq===sequence&&e.code!=='ERR_CANCELED')error.value=e.detail||'读取修改记录失败'}finally{if(seq===sequence)loading.value=false}}
function diffRows(row){return (row.changed_fields||[...new Set([...Object.keys(row.before||{}),...Object.keys(row.after||{})])]).map(field=>({field,label:changeFieldLabel(field),before:typeof row.before==='string'?row.before:row.before?.[field],after:typeof row.after==='string'?row.after:row.after?.[field]}))}
const formatValue=(value,field)=>value==null?'（无）':typeof value==='object'?JSON.stringify(value,null,2):String(changeValueLabel(field,value))
watch(keyword,value=>{clearTimeout(timer);if(!value)query();else timer=setTimeout(query,400)})
onMounted(load);onBeforeUnmount(()=>{clearTimeout(timer);sequence++;controller?.abort()})
</script>
<style scoped>.change-history-heading,.change-history-filters{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.change-history-heading{justify-content:space-between}.change-history-filters{margin:16px 0}.change-history-filters .el-input{width:360px;max-width:100%}.change-history-filters .el-select{width:280px}.change-history p{font-size:13px;color:#64748b;line-height:1.7}.change-history-detail{padding:16px;min-width:0}.change-history-detail pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:0;max-height:360px;overflow:auto}.change-history .el-pagination{margin-top:16px}</style>
