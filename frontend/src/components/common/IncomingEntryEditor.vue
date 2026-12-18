<template>
  <div ref="editor" class="entry-editor" role="group" aria-label="编辑进账流水">
    <AppForm :model="form" size="small" label-position="top" data-auto-draft="off" :saved-sync-enabled="false" @submit.prevent>
      <el-form-item v-for="item in fields" :key="item.key" :label="item.label">
        <el-input v-model="form[item.key]" :disabled="saving" :maxlength="item.limit" data-screenshot-editor="own"
          :type="item.limit===2000?'textarea':'text'" :autosize="{minRows:1,maxRows:4}"/>
      </el-form-item>
    </AppForm>
    <div class="entry-actions">
      <el-button size="small" :disabled="saving" @click="emit('close')">取消</el-button>
      <el-button size="small" type="primary" :loading="saving" @click="save">保存修改</el-button>
    </div>
  </div>
</template>

<script setup>
import { h, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '@/api'
import { reviewVersion } from '@/utils/incomingAccounts'

const props=defineProps({row:{type:Object,required:true},url:{type:String,required:true}})
const emit=defineEmits(['close','saved'])
const editor=ref(null),saving=ref(false)
const row=props.row
const fields=[
  {key:'payer',label:'对方户名',limit:250},
  {key:'amount',label:'收入（'+(row.currency||'CNY')+'）',limit:32},
  {key:'counterparty',label:'对方账号',limit:250},
].map(field=>({...field,value:String(row[field.key]??''),core:true}))
const same=(a,b)=>a&&String(a).replace(/\s/g,'')===String(b||'').replace(/\s/g,'')
const groups=['transaction_fields','transaction_remark_items']
for(const group of groups){
  for(const [i,{label,value}] of (row[group]||[]).entries()){
    if(/^(?:交易)?对(?:方|手)(?:银行)?(?:账户|账号|卡号)$/.test(label)&&same(row.counterparty,value))continue
    if(/^(?:交易)?对(?:方|手)(?:银行)?(?:户名|开户名|账户名|账户名称)$/.test(label)&&same(row.payer,value))continue
    const core=group==='transaction_fields'&&!/^(?:(?:交易|业务)?摘要|(?:交易)?类型|(?:交易)?渠道(?:\/场所)?)$/.test(label)
    fields.push({key:group+i,group,label,value,core,limit:2000})
  }
}
const form=reactive(Object.fromEntries(fields.map(field=>[field.key,field.value])))
onMounted(()=>editor.value?.querySelector('input')?.focus({preventScroll:true}))
async function save(){
  if(saving.value)return
  const changes=fields.filter(field=>form[field.key].trim()!==field.value)
  if(!changes.length)return ElMessage.info('请先修改流水内容')
  const revoke=!!(row.target||row.registered_link)&&changes.some(field=>field.core)
  const data={version:reviewVersion(row)||row.processed_at||'',fingerprint:row.fingerprint||'',cancel_match:revoke}
  for(const {key,group} of changes)if(!group)data[key]=form[key].trim()
  for(const group of groups){
    if(changes.some(item=>item.group===group)){
      data[group]=row[group].map(({label,value},i)=>({label,value:form[group+i]?.trim()??value}))
    }
  }
  const warning=revoke?(row.registered_link?'同时撤销原匹配，保留价格与付款中原有的付款登记。请重新匹配。':
    '同时撤销原匹配和本次匹配写入的付款信息。请重新匹配。'):row.target?'保留原匹配和付款信息。':'修改后保留原图和修改记录。'
  saving.value=true
  try{
    await ElMessageBox.confirm(h('div',{style:{maxHeight:'55vh',overflow:'auto',overflowWrap:'anywhere'}},[
      ...changes.map(f=>h('p',f.label+'：'+(f.value||'空')+' → '+(form[f.key].trim()||'空'))),
      h('strong',warning)
    ]),'确认修改流水',{type:'warning',confirmButtonText:revoke?'确认修改并撤销匹配':'确认修改',cancelButtonText:'取消'})
    const result=await api.patch(props.url,data,{timeout:120000,retry:false})
    ElMessage.success('流水已修改')
    emit('saved',result.revision,row)
  }catch(error){
    if(error!=='cancel'&&error!=='close')ElMessage.error(error?.response?.data?.detail||error?.message||'保存失败，请重试')
  }finally{saving.value=false}
}
</script>

<style scoped>
.entry-editor { width:100%; text-align:left; }
.entry-editor :deep(.el-form) { max-height:min(270px,42vh); overflow-y:auto; padding:2px 4px 2px 1px; }
.entry-editor :deep(.el-form-item) { margin-bottom:8px; }
.entry-editor :deep(.el-form-item__label) { margin-bottom:2px; }
.entry-actions { display:flex; flex-wrap:wrap; gap:6px; padding:6px 0; }
.entry-actions :deep(.el-button) { margin-left:0; }
</style>
