<template>
  <section class="follow-up-matcher" v-if="canWrite">
    <div class="matcher-heading"><SectionToggleTitle :expanded="expanded" @toggle="expanded=!expanded"><strong>复制客户名单匹配</strong></SectionToggleTitle></div>
    <div v-show="expanded" class="matcher-body">
    <p>一个客户一行，按客户简称或全称做连续子串包含匹配；每行都需要确认，多个结果请选择一个。</p>
    <el-input v-model="names" type="textarea" screenshot-tools-prefix="（暂不使用）" :rows="4" placeholder="请粘贴客户名单，一个客户一行" :disabled="disabled || !!confirming" @input="invalidate" />
    <el-button :loading="matching" :disabled="disabled || !names.trim() || !!confirming" @click="match">匹配客户</el-button>
    <el-button :disabled="disabled || !!confirming || (!names && !results.length && !error)" @click="clear()">清空</el-button>
    <el-alert v-if="error" type="error" :closable="false" :title="error" />
    <el-table v-if="results.length" :data="results" border>
      <el-table-column prop="input" label="名单原文" min-width="150" />
      <el-table-column label="匹配客户（请选择并逐个确认）" min-width="350"><template #default="{row,$index}">
        <el-select v-if="row.candidates.length" v-model="row.selected" filterable :disabled="disabled || row.confirmed || !!confirming" style="width:100%" placeholder="请选择匹配客户">
          <el-option v-for="client in row.candidates" :key="client.id" :value="client.id" :label="candidateLabel(client)" />
        </el-select>
        <span v-else>未匹配到，请修正名单或使用上方搜索</span>
        <small v-if="row.candidates.length>1">匹配到 {{row.candidates.length}} 个客户，请核对客户编号后选择。</small>
        <small v-if="alreadyAdded(row)" class="duplicate-warning">该客户已加入本次行动，无需重复加入。</small>
        <small v-if="duplicateLines(row,$index).length" class="duplicate-warning">与名单第 {{duplicateLines(row,$index).join('、')}} 行匹配到相同客户，请核对；同一客户只需确认加入一次。</small>
      </template></el-table-column>
      <el-table-column label="确认" width="135"><template #default="{row,$index}">
        <el-button :disabled="disabled || !row.selected || row.confirmed || alreadyAdded(row) || !!confirming" :loading="confirming===String($index)" @click="confirm(row,$index)">{{row.confirmed?'已确认加入':alreadyAdded(row)?'已在行动中':'确认加入'}}</el-button>
      </template></el-table-column>
    </el-table>
    </div>
  </section>
</template>
<script setup>
import SectionToggleTitle from '@/components/common/SectionToggleTitle.vue'
import {ref,onBeforeUnmount} from 'vue'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {notifyClientFollowUpChanged} from '@/utils/clientFollowUpSync'
const props=defineProps({actionId:String,canWrite:Boolean,disabled:Boolean})
const emit=defineEmits(['added','busy'])
const names=ref(''),results=ref([]),matching=ref(false),confirming=ref(''),error=ref('')
const expanded=ref(true)
function collapse(){expanded.value=false}
function clear(force=false){if((props.disabled&&force!==true)||confirming.value)return;names.value='';invalidate()}
defineExpose({collapse,clear,invalidate})
let request
const label=row=>[row.client_short_name,row.client_name,row.client_code].filter(Boolean).join(' · ')
const selectedClient=row=>row.candidates.find(client=>client.id===row.selected)
const alreadyAdded=row=>!!selectedClient(row)?.already_added
function duplicateLines(row,index){
  const ids=new Set(row.selected?[row.selected]:row.candidates.map(client=>client.id))
  return results.value.flatMap((other,i)=>i!==index&&other.candidates.some(client=>ids.has(client.id))?[i+1]:[])
}
function candidateLabel(client){
  const count=results.value.filter(row=>row.candidates.some(candidate=>candidate.id===client.id)).length
  return label(client)+(client.already_added?'（已加入本次行动）':'')+(count>1?'（名单多行匹配到此客户）':'')
}
function invalidate(){request?.abort();matching.value=false;results.value=[];error.value=''}
async function match(){
  if(props.disabled||confirming.value)return
  const lines=names.value.split(/\r?\n/).map(value=>value.trim()).filter(Boolean)
  if(!lines.length || lines.length>200){error.value='每次请填写1至200行客户名单';return}
  request?.abort();const current=request=new AbortController();matching.value=true;error.value=''
  try{const data=await api.post(`/clients/follow-up-actions/${props.actionId}/match`,{names:lines},{signal:current.signal})
    if(!current.signal.aborted)results.value=data.items.map(row=>({...row,selected:row.candidates.length===1?row.candidates[0].id:'',confirmed:false}))
  }catch(e){if(!current.signal.aborted)error.value=getLocalizedErrorMessage(e,'匹配客户失败')}
  finally{if(!current.signal.aborted)matching.value=false}
}
async function confirm(row,index){
  if(props.disabled || confirming.value || !row.selected || row.confirmed || alreadyAdded(row))return
  confirming.value=String(index);emit('busy',true);error.value=''
  try{await api.post(`/clients/follow-up-actions/${props.actionId}/clients/${row.selected}`);row.confirmed=true
    for(const result of results.value)for(const client of result.candidates)if(client.id===row.selected)client.already_added=true
    notifyClientFollowUpChanged({clientId:row.selected,actionId:props.actionId});emit('added')}
  catch(e){error.value=getLocalizedErrorMessage(e,'确认加入失败')}
  finally{confirming.value='';emit('busy',false)}
}
onBeforeUnmount(()=>request?.abort())
</script>
<style scoped>
.follow-up-matcher{border:1px solid var(--el-border-color-light);border-radius:8px;padding:16px;margin:14px 0;display:grid;gap:10px}
p{margin:0;color:var(--el-text-color-secondary);font-size:13px}small{display:block;color:var(--el-text-color-secondary)}
.duplicate-warning{color:var(--el-color-warning-dark-2);margin-top:6px}
.el-button{justify-self:start}
.matcher-heading{display:flex;justify-content:space-between;align-items:center}.matcher-body{display:grid;gap:10px}
</style>
