<template>
  <div class="customer-card" :data-customer="row.id" :draggable="canWrite&&!busy" @dragstart="drag">
    <div class="card-title"><strong>{{row.client_short_name||row.client_name}}</strong><el-button link type="primary" :disabled="busy" @mousedown.stop @click.stop="emit('open-client',row.client_id)">客户情况</el-button></div>
    <small>{{row.client_code}}</small>
    <el-select v-if="canWrite&&!target" :model-value="target||''" placeholder="分配给负责人" :disabled="busy" @change="value=>emit('assign',row.id,value)">
      <el-option label="待分配" value="" />
      <el-option v-for="node in nodes" :key="node.id" :value="node.id" :label="(node.parent_id?'二级负责人：':'一级负责人：')+node.name" />
    </el-select>
  </div>
</template>
<script setup>
const props=defineProps({row:Object,nodes:Array,target:String,canWrite:Boolean,busy:Boolean})
const emit=defineEmits(['assign','open-client'])
function drag(event){event.dataTransfer.setData('application/x-client-followup',props.row.id);event.dataTransfer.effectAllowed='move'}
</script>
<style scoped>
.customer-card{border:1px solid var(--el-border-color-light);border-radius:6px;padding:10px;margin-top:10px;background:#fff;cursor:grab;overflow-wrap:anywhere}.card-title{display:flex;align-items:flex-start;justify-content:space-between;gap:8px}.card-title strong{min-width:0}.card-title .el-button{flex-shrink:0}small{display:block;color:var(--el-text-color-secondary)}.el-select{width:100%;margin-top:8px}
</style>
