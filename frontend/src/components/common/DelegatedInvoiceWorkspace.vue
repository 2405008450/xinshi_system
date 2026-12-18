<template>
  <section>
    <AppForm :model="filters" inline data-auto-draft="off" @submit.prevent="search"><el-form-item label="搜索"><el-input v-model="filters.keyword" clearable placeholder="对方抬头、服务项目、说明或操作人" style="width:340px" @input="queue" @keyup.enter="search"/></el-form-item><el-form-item><el-button @click="search">查询</el-button><el-button @click="filters.keyword='';search()">重置</el-button><el-button type="primary" @click="edit()">新增代开发票项目</el-button></el-form-item></AppForm>
    <el-alert v-if="error" :title="error" type="error" :closable="false"/>
    <el-table v-loading="loading" :data="items" border>
      <el-table-column label="对方发票抬头" min-width="220"><template #default="{row}">{{row.buyer.name}}</template></el-table-column><el-table-column prop="service" label="服务项目" min-width="180" show-overflow-tooltip/>
      <el-table-column label="开票金额" width="170"><template #default="{row}">{{row.currency}} {{formatFinanceAmount(row.amount,module,2,'-','total',row)}}</template></el-table-column><el-table-column prop="actor_name" label="最近操作人" width="130"/><el-table-column label="操作时间" width="190"><template #default="{row}">{{formatBusinessDateTime(row.updated_at)}}</template></el-table-column>
      <el-table-column label="详情" width="110" fixed="right"><template #default="{row}"><el-popover trigger="click" placement="left" :width="760" :title="row.buyer.name+' · 代开发票详情'"><template #reference><el-button link>查看详情</el-button></template><div class="delegated-details"><el-descriptions :column="2" border size="small"><el-descriptions-item v-for="field in buyerFields" :key="field.key" :label="field.label">{{row.buyer[field.key]||'-'}}</el-descriptions-item><el-descriptions-item label="开票说明">{{row.invoice_notes||'-'}}</el-descriptions-item><el-descriptions-item label="代开说明">{{row.delegation_notes||'-'}}</el-descriptions-item><el-descriptions-item label="创建时间">{{formatBusinessDateTime(row.created_at)}}</el-descriptions-item></el-descriptions><details><summary>操作记录（{{row.history.length}}）</summary><div v-for="(event,index) in [...row.history].reverse()" :key="index" class="delegated-event">{{event.actor_name}} · {{formatBusinessDateTime(event.operated_at)}}<p>{{event.buyer.name}} · {{event.service}} · {{event.currency}} {{formatFinanceAmount(event.amount,module,2,'-','total',row)}}</p><p>开票说明：{{event.invoice_notes||'-'}}</p><p>代开说明：{{event.delegation_notes||'-'}}</p></div></details></div></el-popover></template></el-table-column>
      <el-table-column label="操作" width="90" fixed="right"><template #default="{row}"><el-button link type="primary" @click="edit(row)">开具</el-button></template></el-table-column>
    </el-table><el-pagination :page-sizes="[10,20,50]" v-model:current-page="page" :total="total" v-model:page-size="unifiedPageSize" @size-change="page=1;load()" layout="sizes, total,prev,pager,next" @current-change="load"/>
    <DraggableFormDialog v-model="editing" class="delegated-invoice-editor" width="min(920px,calc(100vw - 32px))" top="5vh" append-to-body :before-close="closeEditor" :close-on-click-modal="false">
      <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="form.revision?'编辑代开发票项目':'新增代开发票项目'" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"/></template>
      <div ref="body"><AppForm ref="formRef" :model="form" :rules="rules" label-position="top" :disabled="saving" data-auto-draft="off"><div class="delegated-field-grid"><el-form-item v-for="field in buyerFields" :key="field.key" :label="field.label" :prop="'buyer.'+field.key"><el-input v-model="form.buyer[field.key]" :maxlength="field.max"/></el-form-item><el-form-item label="币种" prop="currency"><el-input v-model="form.currency" maxlength="3" placeholder="如 CNY、USD" @input="form.currency=form.currency.toUpperCase()"/></el-form-item><el-form-item label="开票金额" prop="amount"><el-input-number v-model="form.amount" :min="0.01" :precision="2" :controls="false" style="width:100%"/></el-form-item></div><el-form-item label="服务项目" prop="service"><el-input v-model="form.service" maxlength="500"/></el-form-item><el-form-item label="开票说明" prop="invoice_notes"><el-input v-model="form.invoice_notes" type="textarea" :rows="3" maxlength="10000" show-word-limit/></el-form-item><el-form-item label="代开说明" prop="delegation_notes"><el-input v-model="form.delegation_notes" type="textarea" :rows="3" maxlength="10000" show-word-limit/></el-form-item><p>操作人、操作时间由系统在保存时自动记录。</p></AppForm><el-alert v-if="saveError" :title="saveError" type="error" :closable="false"/></div>
      <template #footer><el-button :disabled="saving" @click="closeEditor(()=>editing=false)">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存</el-button></template>
    </DraggableFormDialog>
  </section>
</template>
<script setup>
import { createUuid } from '@/utils/uuid'
import { formatFinanceAmount } from '@/utils/financeAmountDisplay'
import {ref as paginationRef} from 'vue'
const unifiedPageSize=paginationRef(20)

import {onBeforeUnmount,reactive,ref,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import AppForm from './AppForm.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
const props=defineProps({module:{type:String,required:true}})
const buyerFields=[{key:'name',label:'对方发票抬头／公司名称',max:255},{key:'tax_number',label:'纳税人识别号',max:100},{key:'address',label:'注册地址',max:500},{key:'phone',label:'注册电话',max:100},{key:'bank',label:'开户银行',max:255},{key:'account',label:'银行账号',max:100},{key:'email',label:'收票邮箱',max:255}]
const items=ref([]),total=ref(0),page=ref(1),loading=ref(false),error=ref(''),filters=reactive({keyword:''}),editing=ref(false),saving=ref(false),saveError=ref(''),formRef=ref(),body=ref(),form=reactive({buyer:{}})
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const rules={'buyer.name':[{required:true,whitespace:true,message:'请填写对方发票抬头',trigger:'blur'}],amount:[{required:true,type:'number',min:0.01,message:'请输入大于零的开票金额',trigger:'blur'}],currency:[{required:true,pattern:/^[A-Z]{3}$/,message:'请输入三位大写币种代码',trigger:'blur'}],service:[{required:true,whitespace:true,message:'请填写服务项目',trigger:'blur'}]}
let timer,controller,sequence=0,snapshot=''
function search(){clearTimeout(timer);page.value=1;void load()}
function queue(){clearTimeout(timer);if(!filters.keyword.trim())search();else timer=setTimeout(search,400)}
async function load(){controller?.abort();const request=controller=new AbortController(),seq=++sequence;loading.value=true;error.value='';try{const data=await api.get('/finance-delegated-invoices',{params:{module:props.module,keyword:filters.keyword,skip:(page.value-1)*unifiedPageSize.value,limit:unifiedPageSize.value},signal:request.signal});if(seq===sequence){items.value=data.items;total.value=data.total}}catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'代开发票列表加载失败')}finally{if(seq===sequence)loading.value=false}}
function edit(row){Object.assign(form,row?JSON.parse(JSON.stringify(row)):{id:createUuid(),revision:0,module:props.module,buyer:Object.fromEntries(buyerFields.map(field=>[field.key,''])),amount:null,currency:'CNY',service:'',invoice_notes:'',delegation_notes:''});if(row)form.amount=Number(row.amount);snapshot=JSON.stringify(form);saveError.value='';clearFieldSearch();editing.value=true}
async function closeEditor(done){if(saving.value)return;if(JSON.stringify(form)!==snapshot){try{await ElMessageBox.confirm('尚有未保存的代开发票资料，确认放弃？','未保存内容',{type:'warning'})}catch{return}}done()}
async function save(){if(saving.value||!await formRef.value?.validate().catch(()=>false))return;saving.value=true;saveError.value='';try{await api.post('/finance-delegated-invoices',form);editing.value=false;ElMessage.success('代开发票项目已保存');await load()}catch(e){saveError.value=getLocalizedErrorMessage(e,'代开发票保存失败')}finally{saving.value=false}}
watch(()=>props.module,load,{immediate:true})
onBeforeUnmount(()=>{clearTimeout(timer);controller?.abort();sequence++})
</script>
<style scoped>.delegated-details{max-height:560px;overflow-y:auto;white-space:pre-wrap;overflow-wrap:anywhere}.delegated-field-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 18px}.delegated-event{border-top:1px solid var(--el-border-color);padding-top:10px}.el-pagination{margin-top:12px}@media(max-width:700px){.delegated-field-grid{grid-template-columns:1fr}}:global(.delegated-invoice-editor){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.delegated-invoice-editor>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.delegated-invoice-editor>.el-dialog__header),:global(.delegated-invoice-editor>.el-dialog__footer){flex:none}:global(.delegated-invoice-editor>.el-dialog__footer){border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}</style>
