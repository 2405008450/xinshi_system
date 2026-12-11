<template>
  <section class="follow-up-board">
    <div class="board-heading"><strong>{{draft?'负责人层级':'负责人层级与客户分配'}}</strong><el-button v-if="canWrite" :disabled="busy" @click="beginAdd(null)">增加一级负责人</el-button><el-button v-if="!draft && showDetails" @click="emit('select','all')">全部客户明细</el-button>
      <div v-if="!draft" class="board-customer-search"><el-input v-model="customerKeyword" clearable placeholder="搜索下方客户简称、全称或编号" aria-label="搜索分配区域客户" @input="queueCustomerSearch" @keyup.enter="applyCustomerSearch" /><el-button @click="applyCustomerSearch">查询</el-button><small v-if="appliedCustomerKeyword">匹配 {{matchedCount}} / {{(rows||[]).length}} 个客户</small></div>
      <el-dropdown v-if="!draft&&canWrite" trigger="click" :disabled="busy||!(rows||[]).length" @command="clearRegion"><el-button :disabled="busy||!(rows||[]).length" :loading="clearing">清空客户 ▾</el-button><template #dropdown><el-dropdown-menu><el-dropdown-item v-for="region in ['all','1','2','3','4']" :key="region" :command="region" :disabled="!regionRows(region).length">{{region==='all'?'所有区域':'区域'+region}}（{{regionRows(region).length}}）</el-dropdown-item></el-dropdown-menu></template></el-dropdown>
    </div>
    <p v-if="!draft">拖动客户卡片到一级或二级负责人下，分配后会从待分配区移除。待分配客户也可用下拉分配；已分配客户拖到其他负责人下可调整，拖回待分配区可撤回。</p>
    <div v-if="adding" class="board-add">
      <span>{{parentId?'增加二级负责人':'增加一级负责人'}}</span>
      <el-select v-model="personId" filterable placeholder="选择公司人员" :disabled="busy">
        <el-option v-for="person in staff" :key="person.id" :value="person.id" :label="[person.name,person.department].filter(Boolean).join(' · ')" />
      </el-select>
      <el-button :disabled="!personId || busy" @click="add">确定增加</el-button><el-button :disabled="busy" @click="adding=false">取消</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div class="board-columns" :class="{'draft-board':draft}">
      <section v-for="region in draft?[2]:[1,2,3,4]" :key="region" class="board-region" :data-region="region" @dragover.prevent @drop.prevent="(region===1||region===4)&&drop($event,null)">
        <template v-if="region===1||region===4">
          <strong>区域{{region}} · 待分配客户（{{poolPart(region).length}}）</strong>
          <FollowUpCustomerCard v-for="row in poolPart(region)" :key="row.id" :row="row" :nodes="nodes" :can-write="canWrite" :busy="busy" @assign="assign" @open-client="id=>emit('open-client',id)" />
          <el-empty v-if="!poolPart(region).length" description="暂无待分配客户" :image-size="38" />
        </template>
        <template v-else>
          <strong v-if="!draft">区域{{region}} · 负责人</strong>
          <div v-for="node in ownerPart(region)" :key="node.id" class="board-lane" :class="{secondary:node.parent_id}" :data-lane="node.id" @dragover.stop.prevent @drop.stop.prevent="drop($event,node.id)">
            <div class="lane-title"><span>{{nodeLabel(node)}}（{{members(node.id).length}}）</span>
              <el-button v-if="canWrite&&!node.parent_id" link :disabled="busy" @click="beginAdd(node.id)">增加二级负责人</el-button>
              <el-button v-if="canWrite" link type="danger" :disabled="busy" @click="remove(node)">移除负责人</el-button>
            </div>
            <small v-if="node.parent_id">所属一级负责人：{{nodes.find(parent=>parent.id===node.parent_id)?.name||'-'}}</small>
            <FollowUpCustomerCard v-for="row in members(node.id)" :key="row.id" :row="row" :nodes="nodes" :target="node.id" :can-write="canWrite" :busy="busy" @assign="assign" @open-client="id=>emit('open-client',id)" />
            <small v-if="!draft&&!members(node.id).length">将客户拖到这里</small>
          </div>
        </template>
      </section>
    </div>
  </section>
</template>
<script setup>
import {ref,computed,nextTick,onBeforeUnmount} from 'vue'
import FollowUpCustomerCard from './FollowUpCustomerCard.vue'
import {ElMessageBox} from 'element-plus'
import api from '@/api'
import {createUuid} from '@/utils/uuid'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {matchesSearchFields} from '@/utils/searchMatching'
const props=defineProps({actionId:String,plan:Object,rows:Array,staff:Array,canWrite:Boolean,disabled:Boolean,draft:Boolean,showDetails:{type:Boolean,default:true}})
const emit=defineEmits(['saved','cleared','select','busy','open-client','assign-start'])
const persisting=ref(false),error=ref(''),adding=ref(false),personId=ref(''),parentId=ref(null)
const clearing=ref(false)
const busy=computed(()=>persisting.value||clearing.value||props.disabled)
const customerKeyword=ref(''),appliedCustomerKeyword=ref('')
let customerSearchTimer
function applyCustomerSearch(){clearTimeout(customerSearchTimer);appliedCustomerKeyword.value=customerKeyword.value}
function queueCustomerSearch(){clearTimeout(customerSearchTimer);if(!customerKeyword.value.trim())applyCustomerSearch();else customerSearchTimer=setTimeout(applyCustomerSearch,400)}
const matchesCustomer=row=>matchesSearchFields([row.client_short_name,row.client_name,row.client_code],appliedCustomerKeyword.value)
const matchedCount=computed(()=>(props.rows||[]).filter(matchesCustomer).length)
onBeforeUnmount(()=>clearTimeout(customerSearchTimer))
const nodes=computed(()=>props.plan?.nodes||[]),roots=computed(()=>nodes.value.filter(node=>!node.parent_id))
const assignments=computed(()=>props.plan?.assignments||{})
const children=id=>nodes.value.filter(node=>node.parent_id===id)
const allMembers=id=>(props.rows||[]).filter(row=>(assignments.value[row.id]||null)===(id||null))
const members=id=>allMembers(id).filter(matchesCustomer)
const orderedNodes=computed(()=>roots.value.flatMap(root=>[root,...children(root.id)]))
function poolPart(region){const pool=allMembers(null),half=Math.ceil(pool.length/2);return (region===1?pool.slice(0,half):pool.slice(half)).filter(matchesCustomer)}
function ownerPart(region){if(props.draft)return orderedNodes.value;const half=Math.ceil(orderedNodes.value.length/2);return region===2?orderedNodes.value.slice(0,half):orderedNodes.value.slice(half)}
function regionRows(region){
  if(region==='all')return props.rows||[]
  const number=Number(region)
  if(number===1||number===4){const pool=allMembers(null),half=Math.ceil(pool.length/2);return number===1?pool.slice(0,half):pool.slice(half)}
  const owners=new Set(ownerPart(number).map(node=>node.id))
  return (props.rows||[]).filter(row=>owners.has(assignments.value[row.id]))
}
async function clearRegion(region){
  if(busy.value||!props.canWrite)return
  const targets=regionRows(region),label=region==='all'?'所有区域':'区域'+region
  if(!targets.length)return
  const payload={region,plan_revision:props.plan?.revision||0,item_revisions:Object.fromEntries(targets.map(row=>[row.id,row.revision]))}
  clearing.value=true;emit('busy',true);error.value=''
  try{
    try{await ElMessageBox.confirm(`确认清空${label}的${targets.length}个客户？此操作包含被搜索隐藏的客户，会从本次行动及其关联跟进名单移除。客户档案与负责人保留；已填写内容及操作记录保留在行动修改记录中。`,'清空客户',{type:'warning',confirmButtonText:'确认清空',cancelButtonText:'取消'})}catch{return}
    const data=await api.post(`/clients/follow-up-actions/${props.actionId}/clear-clients`,payload)
    emit('cleared',data)
  }catch(e){error.value=getLocalizedErrorMessage(e,'清空客户失败，未清空的名单已保留')}
  finally{clearing.value=false;emit('busy',false)}
}
const nodeLabel=node=>(node.parent_id?'二级负责人：':'一级负责人：')+node.name
function beginAdd(parent){parentId.value=parent;personId.value='';adding.value=true}
async function persist(nextNodes,nextAssignments){
  if(busy.value||!props.canWrite)return false
  if(props.draft){emit('saved',{nodes:nextNodes,assignments:nextAssignments,revision:0});return true}
  persisting.value=true;emit('busy',true);error.value=''
  try{const data=await api.put(`/clients/follow-up-actions/${props.actionId}/plan`,{revision:props.plan?.revision||0,nodes:nextNodes.map(({id,user_id,parent_id})=>({id,user_id,parent_id})),assignments:nextAssignments});emit('saved',data);return true}
  catch(e){error.value=getLocalizedErrorMessage(e,'保存负责人及客户分配失败');return false}
  finally{persisting.value=false;emit('busy',false)}
}
async function add(){
  if(!personId.value)return
  if(nodes.value.some(node=>node.user_id===personId.value && (node.parent_id||null)===(parentId.value||null))){error.value='同一级别下不能重复添加同一负责人';return}
  error.value=''
  const person=props.staff.find(row=>row.id===personId.value)
  if(await persist([...nodes.value,{id:createUuid(),user_id:person.id,name:person.name,parent_id:parentId.value}],{...assignments.value}))adding.value=false
}
async function assign(itemId,target){
  if(busy.value||!props.canWrite)return
  emit('assign-start')
  await nextTick()
  const next={...assignments.value};if(target)next[itemId]=target;else delete next[itemId]
  if(await persist(nodes.value,next))emit('select',target||'')
}
function drop(event,target){const id=event.dataTransfer.getData('application/x-client-followup');if((props.rows||[]).some(row=>row.id===id))void assign(id,target)}
async function remove(node){
  try{await ElMessageBox.confirm('移除该负责人及其二级负责人，名下客户将返回待分配区。原有跟进内容保留。','移除负责人',{confirmButtonText:'移除',cancelButtonText:'取消',type:'warning'})}catch{return}
  const removed=new Set([node.id,...children(node.id).map(row=>row.id)])
  const next=Object.fromEntries(Object.entries(assignments.value).filter(([,target])=>!removed.has(target)))
  if(await persist(nodes.value.filter(row=>!removed.has(row.id)),next))emit('select','')
}
</script>
<style scoped>
.follow-up-board{border:1px solid var(--el-border-color-light);padding:16px;border-radius:8px;margin:16px 0}.board-heading,.lane-title,.board-add{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.board-add{margin:12px 0}.board-add .el-select{width:260px}p,small{color:var(--el-text-color-secondary);font-size:13px}small{display:block}.board-columns{display:grid;grid-template-columns:minmax(190px,.85fr) repeat(2,minmax(220px,1fr)) minmax(190px,.85fr);gap:12px;align-items:start;margin-top:12px}.board-region{min-width:0;border:1px solid var(--el-border-color-light);border-radius:8px;padding:10px;min-height:150px;max-height:600px;overflow-y:auto}.board-lane{border:1px solid var(--el-border-color);border-radius:8px;padding:10px;min-height:100px;margin-top:10px}.lane-title{font-weight:600}.secondary{border-style:dashed}.draft-board{grid-template-columns:minmax(0,1fr)}.draft-board .board-region{border:0;padding:0;max-height:none}@media(max-width:1100px){.board-columns:not(.draft-board){grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:600px){.board-columns:not(.draft-board){grid-template-columns:minmax(0,1fr)}}
</style>
<style scoped>
.board-customer-search{display:flex;align-items:center;gap:8px;flex-wrap:wrap;max-width:100%}.board-customer-search .el-input{width:min(340px,100%)}.board-customer-search small{white-space:nowrap}
</style>
