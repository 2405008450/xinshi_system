<template>
  <DraggableFormDialog :model-value="true" title="查看负责人结构" append-to-body width="min(760px, calc(100vw - 32px))" top="5vh" class="follow-up-action-dialog" @update:model-value="value=>!value&&emit('close')">
    <el-tree :data="tree" node-key="id" default-expand-all :expand-on-click-node="false" empty-text="暂无负责人">
      <template #default="{data}"><span class="structure-node">{{data.label}}</span></template>
    </el-tree>
    <template #footer><el-button @click="emit('close')">关闭</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed} from 'vue'
const props=defineProps({ownerName:String,plan:Object,rows:Array})
const emit=defineEmits(['close'])
const tree=computed(()=>{
  const nodes=props.plan?.nodes||[],assignments=props.plan?.assignments||{}
  const label=node=>`${node.parent_id?'二级负责人':'一级负责人'}：${node.name}（${(props.rows||[]).filter(row=>assignments[row.id]===node.id).length}个客户）`
  return [{id:'primary',label:'行动主负责人：'+(props.ownerName||'-'),children:nodes.filter(node=>!node.parent_id).map(node=>({id:node.id,label:label(node),children:nodes.filter(child=>child.parent_id===node.id).map(child=>({id:child.id,label:label(child)}))}))}]
})
</script>
<style scoped>.structure-node{white-space:normal;overflow-wrap:anywhere;line-height:1.6}:deep(.el-tree-node__content){height:auto;min-height:34px}</style>
