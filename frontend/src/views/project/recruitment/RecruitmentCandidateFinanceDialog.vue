<template>
  <DraggableFormDialog v-model="visible" @opened="opened=true" @close="opened=false" :title="`${projectName||'招聘项目'} 简历人选跟进情况表`" width="min(980px, calc(100vw - 32px))" top="5vh" append-to-body class="finance-candidate-dialog">
    <el-alert v-if="error" :title="error" type="error" :closable="false"/><el-button v-if="error" @click="load">重新加载</el-button>
    <RecruitmentCandidateTable :rows="rows" :loading="loading" :can-write="canWrite" :resume-sources="sources" layout="cards" :dispatch="dispatch" finance-focus :salary-period="opened ? salaryPeriod : undefined" :all-candidates="allCandidates" @row-updated="replace" @source-created="sources.push($event)" @refresh="load" @salary-saved="emit('salary-saved')"/>
    <template #footer><el-button @click="visible=false">关闭</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {ref,watch} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import RecruitmentCandidateTable from './RecruitmentCandidateTable.vue'
import {getRecruitmentCandidates,getRecruitmentResumeSources} from '@/api/recruitmentProjects'
const visible=defineModel({type:Boolean,default:false}),props=defineProps({projectId:String,dispatch:Boolean,allCandidates:Boolean,salaryPeriod:String,candidateId:String,candidateIds:{type:Array,default:()=>[]},projectName:String,canWrite:Boolean}),emit=defineEmits(['salary-saved'])
const opened=ref(false),rows=ref([]),sources=ref([]),loading=ref(false),error=ref('');let sequence=0
async function load(){const current=++sequence;loading.value=true;error.value='';try{const [people,options]=await Promise.all([getRecruitmentCandidates(props.projectId),getRecruitmentResumeSources()]);if(current!==sequence)return;rows.value=props.allCandidates?people:people.filter(person=>props.candidateIds.length?props.candidateIds.includes(person.id):person.id===props.candidateId);sources.value=options}catch(e){if(current===sequence)error.value=e.detail||'候选人加载失败'}finally{if(current===sequence)loading.value=false}}
function replace(row){rows.value=rows.value.map(person=>person.id===row.id?row:person)}
watch(()=>[visible.value,props.projectId,props.candidateId,props.candidateIds,props.allCandidates],()=>{sequence++;rows.value=[];if(visible.value)void load()},{immediate:true})
</script>
<style>.finance-candidate-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.finance-candidate-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.finance-candidate-dialog>.el-dialog__header,.finance-candidate-dialog>.el-dialog__footer{flex:none}.finance-candidate-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}</style>
