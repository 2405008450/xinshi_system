<template>
  <section v-loading="loading" class="business-option-manager">
    <h4>{{ title }}</h4>
    <p>选项保存到数据库，四类项目共用。停用只影响新选择，历史记录继续显示原名称。</p>
    <div class="business-option-manager__tools">
      <el-input v-model="keyword" placeholder="搜索名称或创建人" clearable @keyup.enter="applySearch" />
      <el-button @click="applySearch">查询</el-button>
      <el-button v-if="canAdd" :disabled="busy" @click="create">新增选项</el-button>
      <el-checkbox v-if="canManage" v-model="includeInactive" @change="load">显示已停用</el-checkbox>
      <el-button link @click="load">刷新</el-button>
    </div>
    <el-alert v-if="error" type="error" :closable="false" :title="error" />
    <el-table :data="pageRows" border size="small">
      <el-table-column prop="name" label="选项名称" min-width="180" show-overflow-tooltip />
      <el-table-column label="状态" width="80"><template #default="{row}">{{ row.active?'启用':'停用' }}</template></el-table-column>
      <el-table-column prop="creator_name" label="创建人" min-width="110" />
      <el-table-column label="创建时间" min-width="180"><template #default="{row}">{{ formatBusinessDateTime(row.created_at) }}</template></el-table-column>
      <el-table-column v-if="canManage" label="详情" width="100" fixed="right"><template #default="{row}">
        <el-popover trigger="click" placement="left" :width="760" :title="row.name+' · 详情'" @show="loadHistory(row)">
          <div class="business-option-history" v-loading="historyLoading">
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item label="名称">{{row.name}}</el-descriptions-item><el-descriptions-item label="来源">{{row.builtin?'系统预置':'自定义添加'}}</el-descriptions-item>
              <el-descriptions-item label="创建人">{{row.creator_name}}</el-descriptions-item><el-descriptions-item label="创建时间">{{formatBusinessDateTime(row.created_at)}}</el-descriptions-item>
            </el-descriptions>
            <el-alert v-if="historyError" :title="historyError" type="error" :closable="false" />
            <el-table :data="history" size="small"><el-table-column label="操作"><template #default="{row:event}">{{actionLabels[event.action]||event.action}}</template></el-table-column><el-table-column prop="actor_name" label="操作人" /><el-table-column label="时间" min-width="180"><template #default="{row:event}">{{formatBusinessDateTime(event.operated_at)}}</template></el-table-column></el-table>
          </div>
          <template #reference><el-button link>查看详情</el-button></template>
        </el-popover>
      </template></el-table-column>
      <el-table-column v-if="canManage" label="操作" width="80" fixed="right"><template #default="{row}"><el-button link :disabled="busy" @click="toggle(row)">{{row.active?'停用':'启用'}}</el-button></template></el-table-column>
    </el-table>
    <el-pagination :page-sizes="[10,20,50]" v-if="filtered.length>0" v-model:current-page="page" :total="filtered.length" v-model:page-size="unifiedPageSize" @size-change="page=1" layout="total,sizes,prev,pager,next" />
  </section>
</template>
<script setup>
import {ref as paginationRef} from 'vue'
const unifiedPageSize=paginationRef(20)

import {computed,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {ElMessageBox} from 'element-plus'
import {getBusinessOptions,migrateLegacyBusinessOptions,addBusinessOption,changeBusinessOption,getBusinessOptionHistory} from '@/api/businessOptions'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {matchesSearchFields} from '@/utils/searchMatching'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({kind:{type:String,required:true},title:{type:String,default:'共用业务选项'}})
const items=ref([]),canAdd=ref(false),canManage=ref(false),loading=ref(false),busy=ref(false),error=ref(''),includeInactive=ref(false),keyword=ref(''),applied=ref(''),page=ref(1),history=ref([]),historyLoading=ref(false),historyError=ref('')
const actionLabels={create:'新增',import:'导入本机旧选项',enable:'启用',disable:'停用'}
const filtered=computed(()=>items.value.filter(row=>matchesSearchFields([row.name,row.creator_name],applied.value)))
const pageRows=computed(()=>filtered.value.slice((page.value-1)*unifiedPageSize.value,page.value*unifiedPageSize.value))
let sequence=0,historySequence=0,timer,disposed=false
const owner=()=>localStorage.getItem('user_id')||''
function applySearch(){clearTimeout(timer);applied.value=keyword.value;page.value=1}
watch(keyword,value=>{clearTimeout(timer);if(!value)applySearch();else timer=setTimeout(applySearch,400)})
async function load(){const seq=++sequence,user=owner();loading.value=true;error.value='';try{
 let result=await getBusinessOptions(props.kind,{force:true});if(seq!==sequence||user!==owner()||disposed)return
 canAdd.value=result.can_add;canManage.value=result.can_manage;items.value=result.items
 await migrateLegacyBusinessOptions(props.kind,canAdd.value)
 result=await getBusinessOptions(props.kind,{includeInactive:includeInactive.value&&canManage.value})
 if(seq!==sequence||user!==owner()||disposed)return;items.value=result.items;page.value=Math.min(page.value,Math.max(1,Math.ceil(filtered.value.length/unifiedPageSize.value)))
 }catch(e){if(seq===sequence)error.value=getLocalizedErrorMessage(e,e.message||'选项读取失败')}finally{if(seq===sequence)loading.value=false}}
async function create(){try{const {value}=await ElMessageBox.prompt('请输入共用选项名称','新增选项',{inputValidator:value=>Boolean(value?.trim())&&value.trim().length<=(props.kind==='payment_account'?50:100)||'名称为空或过长',confirmButtonText:'保存',cancelButtonText:'取消'});busy.value=true;await addBusinessOption(props.kind,value.trim());await load()}catch(e){if(e!=='cancel'&&e!=='close')error.value=getLocalizedErrorMessage(e,'新增失败')}finally{busy.value=false}}
async function toggle(row){try{await ElMessageBox.confirm(row.active?'停用后不能在新记录中选择，历史记录保留原名称。是否继续？':'是否重新启用该选项？',row.active?'停用选项':'启用选项',{type:'warning',confirmButtonText:'确定',cancelButtonText:'取消'});busy.value=true;await changeBusinessOption(props.kind,row,!row.active);await load()}catch(e){if(e!=='cancel'&&e!=='close'){error.value=getLocalizedErrorMessage(e,'选项更新失败，请刷新后重试')}}finally{busy.value=false}}
async function loadHistory(row){const seq=++historySequence,user=owner();history.value=[];historyError.value='';historyLoading.value=true;try{const result=await getBusinessOptionHistory(props.kind,row.id);if(seq===historySequence&&user===owner()&&!disposed)history.value=result.items}catch(e){if(seq===historySequence)historyError.value=getLocalizedErrorMessage(e,'操作记录读取失败')}finally{if(seq===historySequence)historyLoading.value=false}}
onMounted(load)
onBeforeUnmount(()=>{disposed=true;sequence++;historySequence++;clearTimeout(timer)})
</script>
<style scoped>
.business-option-manager{min-width:0}.business-option-manager__tools{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:12px}.business-option-manager__tools .el-input{width:min(300px,100%)}.business-option-history{max-height:560px;overflow-y:auto;overflow-wrap:anywhere}
</style>
