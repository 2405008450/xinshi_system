<template>
  <section class="follow-up-board">
    <div class="board-heading"><strong>{{draft?'负责人层级':'负责人层级与客户分配'}}</strong><el-button v-if="canWrite" :disabled="busy" @click="beginAdd(null)">增加一级负责人</el-button><el-button v-if="!draft && showDetails" @click="emit('select','all')">全部客户明细</el-button></div>
    <p v-if="!draft">拖动客户卡片到一级或二级负责人下，分配后会从待分配区移除。也可在客户卡片中用下拉分配；拖回待分配区可撤回。</p>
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
import {ref,computed,nextTick} from 'vue'
import FollowUpCustomerCard from './FollowUpCustomerCard.vue'
import {ElMessageBox} from 'element-plus'
import api from '@/api'
import {createUuid} from '@/utils/uuid'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({actionId:String,plan:Object,rows:Array,staff:Array,canWrite:Boolean,disabled:Boolean,draft:Boolean,showDetails:{type:Boolean,default:true}})
const emit=defineEmits(['saved','select','busy','open-client','assign-start'])
const persisting=ref(false),error=ref(''),adding=ref(false),personId=ref(''),parentId=ref(null)
const busy=computed(()=>persisting.value||props.disabled)
const nodes=computed(()=>props.plan?.nodes||[]),roots=computed(()=>nodes.value.filter(node=>!node.parent_id))
const assignments=computed(()=>props.plan?.assignments||{})
const children=id=>nodes.value.filter(node=>node.parent_id===id)
const members=id=>(props.rows||[]).filter(row=>(assignments.value[row.id]||null)===(id||null))
const orderedNodes=computed(()=>roots.value.flatMap(root=>[root,...children(root.id)]))
function poolPart(region){const pool=members(null),half=Math.ceil(pool.length/2);return region===1?pool.slice(0,half):pool.slice(half)}
function ownerPart(region){if(props.draft)return orderedNodes.value;const half=Math.ceil(orderedNodes.value.length/2);return region===2?orderedNodes.value.slice(0,half):orderedNodes.value.slice(half)}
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
