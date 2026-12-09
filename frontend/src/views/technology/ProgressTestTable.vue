<template>
  <div class="progress-test-table">
    <div v-if="!readonly" class="test-toolbar"><el-select v-if="models.length" v-model="selectedModel" :disabled="uploading" aria-label="选择测试模型"><el-option v-for="(model,index) in models" :key="index" :label="model.subject_name || `模型${index+1}`" :value="index" /></el-select><el-button :disabled="rows.length >= 100 || uploading" @click="add()">新增测试项目</el-button></div>
    <el-table :data="rows" border max-height="min(620px, 62vh)" empty-text="暂无测试项目，点击新增测试项目填写">
      <el-table-column label="模型名称" min-width="150"><template #default="{row}"><WindowPopover title="模型资料" trigger="click" placement="bottom" :width="360"><template #reference><el-button link>{{ row.model_name || '未指定模型' }}</el-button></template><el-descriptions :column="1" border><el-descriptions-item label="厂商">{{ row.vendor || '-' }}</el-descriptions-item><el-descriptions-item label="模型说明"><div class="model-description">{{ row.description || '-' }}</div></el-descriptions-item></el-descriptions></WindowPopover></template></el-table-column>
      <el-table-column label="参数" min-width="130"><template #default="{row}"><span class="model-description">{{ row.parameters || '-' }}</span></template></el-table-column>
      <el-table-column label="测试项目" min-width="180"><template #default="{row}"><span v-if="readonly">{{ row.test_project || '-' }}</span><el-input v-else v-model="row.test_project" type="textarea" :rows="2" maxlength="1000" placeholder="填写本二级／三级任务下的测试项目" aria-label="测试项目" /></template></el-table-column>
      <el-table-column label="测试表现" min-width="380"><template #default="{row,$index}">
        <RichTextComposer v-if="!readonly && editing === $index" v-model="row.performance" format-colors enable-links placeholder="填写测试表现，支持格式、截图和附件" min-height="110px" @uploading-change="setUploading" />
        <div v-else class="test-performance-preview" :tabindex="readonly ? undefined : 0" :role="readonly ? undefined : 'button'" :aria-label="readonly ? undefined : '编辑测试表现'" @click="!readonly && !uploading && (editing=$index)" @keydown.enter.prevent="!readonly && !uploading && (editing=$index)"><RichTextContent v-if="row.performance" :document="row.performance" enable-links /><span v-else>{{ readonly ? '-' : '点击编辑测试表现' }}</span></div>
      </template></el-table-column>
      <el-table-column v-if="!readonly" label="操作" width="110" fixed="right"><template #default="{row,$index}"><el-button link @click="add(row)">增加项目</el-button><el-button link type="danger" @click="remove($index)">移除</el-button></template></el-table-column>
    </el-table>
  </div>
</template>
<script setup>
import {ref} from 'vue'
import RichTextComposer from '@/components/RichTextComposer.vue'
import RichTextContent from '@/components/RichTextContent.vue'
import WindowPopover from '@/components/common/WindowPopover.vue'
const props=defineProps({rows:{type:Array,default:()=>[]},models:{type:Array,default:()=>[]},readonly:Boolean})
const emit=defineEmits(['update:rows','uploading-change'])
const selectedModel=ref(0),editing=ref(-1),uploading=ref(false)
function setUploading(value){uploading.value=value;emit('uploading-change',value)}
function add(previous){
 if(props.rows.length>=100 || uploading.value)return
 const model=props.models[selectedModel.value]||{}
 const row=previous?{...previous,test_project:'',performance:null}:{model_name:model.subject_name||'',vendor:model.vendor||'',parameters:model.parameters||'',description:model.description||'',test_project:'',performance:null}
 emit('update:rows',[...props.rows,row]);editing.value=props.rows.length
}
function remove(index){if(uploading.value)return;emit('update:rows',props.rows.filter((_,i)=>i!==index));editing.value=-1}
</script>
<style scoped>
.test-toolbar{display:flex;gap:12px;margin-bottom:12px}.test-toolbar .el-select{width:280px}.model-description{white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto}.test-performance-preview{min-height:60px;cursor:pointer;overflow-wrap:anywhere}.test-performance-preview:focus-visible{outline:2px solid var(--el-color-primary)}
@media(max-width:680px){.test-toolbar{flex-wrap:wrap}.test-toolbar .el-select{width:100%}}
</style>
