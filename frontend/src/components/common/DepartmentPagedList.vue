<template>
  <div class="department-paged-list">
    <section v-for="group in result.groups" :key="group.name" class="department-paged-list__group">
      <button v-if="collapsible" type="button" class="department-paged-list__heading department-paged-list__toggle" :aria-expanded="expandedGroups.includes(group.name)" @click="toggleGroup(group.name)"><span aria-hidden="true">{{expandedGroups.includes(group.name)?'▼':'▶'}}</span><strong>{{group.name}}</strong><span>{{paginateDepartments?'共':'本页'}} {{paginateDepartments?group.total:group.rows.length}} 条</span></button>
      <header v-else-if="grouped" class="department-paged-list__heading"><strong>{{group.name}}</strong><span>本页 {{group.rows.length}} 条</span></header>
      <slot v-if="!collapsible||expandedGroups.includes(group.name)" :rows="group.rows" :department="group.name" />
      <el-pagination v-if="paginateDepartments && !hidePagination && group.total>10 && (!collapsible||expandedGroups.includes(group.name))" :current-page="group.page" v-model:page-size="currentSize" :page-sizes="[10, 20, 50]" :total="group.total" layout="total,sizes,prev,pager,next" @update:current-page="value=>departmentPages[group.name]=value" @size-change="sizeChanged" />
    </section>
    <slot v-if="!result.groups.length" :rows="[]" :department="''" />
    <el-pagination v-if="!hidePagination&&!paginateDepartments" v-model:current-page="currentPage" v-model:page-size="currentSize" :page-sizes="[10, 20, 50]" :total="rowTotal" layout="total,sizes,prev,pager,next" @current-change="changed" @size-change="sizeChanged" />
  </div>
</template>
<script setup>
import {computed,inject,ref,watch} from 'vue'
import {departmentPagedLists} from '@/utils/departmentPagedLists'
const props=defineProps({items:{type:Array,default:()=>[]},grouped:Boolean,perDepartment:Boolean,server:Boolean,hidePagination:Boolean,total:{type:Number,default:0},page:{type:Number,default:1},pageSize:{type:Number,default:20}})
const emit=defineEmits(['update:page','update:pageSize','change'])
const names=inject('attendance-department-names',computed(()=>({})))
const attendanceDisplay=inject('attendance-department-display',null)
const grouped=computed(()=>props.grouped&&(attendanceDisplay?attendanceDisplay.grouped.value:true))
const paginateDepartments=computed(()=>props.perDepartment&&grouped.value&&!props.server)
const departmentPages=ref({})
const collapsible=computed(()=>grouped.value&&!!attendanceDisplay?.collapsible.value)
const expandedGroups=ref([])
function toggleGroup(name){expandedGroups.value=expandedGroups.value.includes(name)?expandedGroups.value.filter(value=>value!==name):[...expandedGroups.value,name]}
watch(grouped,()=>{expandedGroups.value=[]})
const localPage=ref(1),localSize=ref(20)
const currentPage=computed({get:()=>props.server?props.page:localPage.value,set:value=>props.server?emit('update:page',value):localPage.value=value})
const currentSize=computed({get:()=>props.server?props.pageSize:localSize.value,set:value=>props.server?emit('update:pageSize',value):localSize.value=value})
const result=computed(()=>departmentPagedLists(props.items,{names:names.value,grouped:grouped.value,page:currentPage.value,pageSize:currentSize.value,server:props.server,perDepartment:paginateDepartments.value,departmentPages:departmentPages.value}))
const rowTotal=computed(()=>props.server?props.total:result.value.total)
watch(()=>props.items,()=>{if(!props.server){localPage.value=1;departmentPages.value={}}})
let queued=false
function changed(){if(props.server&&!queued){queued=true;queueMicrotask(()=>{queued=false;emit('change')})}}
function sizeChanged(){currentPage.value=1;departmentPages.value={};changed()}
</script>
<style scoped>.department-paged-list :deep(.el-table){margin:0}</style>
<style scoped>.department-paged-list{min-width:0;margin:12px 0}.department-paged-list__group{margin-bottom:16px;min-width:0}.department-paged-list__heading{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:10px 12px;background:#f1f5f9;border:1px solid #dbe3ed;border-bottom:0;border-radius:6px 6px 0 0}.department-paged-list__heading span{font-size:12px;color:#64748b}.department-paged-list :deep(.el-pagination){display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}</style>
<style scoped>.department-paged-list__toggle{width:100%;text-align:left;font:inherit;color:inherit;cursor:pointer;border-bottom:1px solid #dbe3ed;border-radius:6px}.department-paged-list__toggle:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:2px}</style>
