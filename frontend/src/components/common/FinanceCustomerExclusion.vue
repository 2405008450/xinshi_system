<template>
  <span class="exclude-customers" @mousedown.stop @click.stop>
    <WindowPopover v-model:visible="visible" title="排除客户（可多选）" :draft-filter="false" hide-selection-summary trigger="click" placement="bottom-start" :width="460"
      :popper-style="{maxWidth:'calc(100vw - 24px)'}" popper-class="finance-exclusion-popup" @show="begin">
      <template #reference>
        <el-button :type="selected.length?'primary':'default'" plain>排除客户{{selected.length?'（'+selected.length+'）':''}}</el-button>
      </template>
      <div class="exclude-content" data-auto-draft="off">
        <small>选母客户会同时排除其全部子客户。单选子客户不会影响其他客户。</small>
        <el-input v-model="keyword" clearable placeholder="搜索客户、子客户名称或编号" @input="queue" @keyup.enter.prevent="load">
          <template #append><el-button @click="load">查询</el-button></template>
        </el-input>
        <div v-if="draft.length" class="exclude-tags">
          <el-tag v-for="id in draft" :key="id" closable @close="draft=draft.filter(item=>item!==id)">{{labels[id]||'已选客户'}}</el-tag>
        </div>
        <div v-loading="loading" class="exclude-options">
          <el-alert v-if="error" type="error" :closable="false" title="客户加载失败，请重新查询"/>
          <el-checkbox-group v-model="draft" :max="100">
            <el-checkbox v-for="row in options" :key="row.value" :value="row.value">
              {{row.value.startsWith('s:')?'子客户':'母客户'}} · {{row.label}} {{row.code}}
              <small v-if="row.name&&!row.label.endsWith(row.name)">{{row.name}}</small>
            </el-checkbox>
          </el-checkbox-group>
          <small v-if="!loading&&!error&&!options.length">没有匹配的客户</small>
        </div>
        <div class="exclude-actions">
          <el-button link @click="draft=[]">清空已选</el-button>
          <span>已选 {{draft.length}} 项</span>
          <el-button @click="visible=false">取消</el-button>
          <el-button type="primary" :loading="applying" @click="apply">确定</el-button>
        </div>
      </div>
    </WindowPopover>
  </span>
</template>
<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import WindowPopover from './WindowPopover.vue'
const props=defineProps({modelValue:String,beforeChange:Function})
const emit=defineEmits(['update:modelValue','change'])
const selected=computed(()=>props.modelValue?.split(',').filter(Boolean)||[])
const visible=ref(false),draft=ref([]),keyword=ref(''),options=ref([]),labels=ref({})
const loading=ref(false),error=ref(false),applying=ref(false)
let timer,controller,seq=0
function cancel(){
  clearTimeout(timer)
  controller?.abort()
  seq++
}
function begin(){
  draft.value=[...selected.value]
  keyword.value=''
  options.value=[]
  load()
}
function queue(value){
  cancel()
  if(value)timer=setTimeout(load,400)
  else load()
}
async function load(){
  cancel()
  const current=seq
  controller=new AbortController()
  const get=params=>api.get('/translation-customer-finance/exclusion-options',{params,signal:controller.signal})
  const missing=draft.value.filter(id=>!labels.value[id])
  loading.value=true
  error.value=false
  try{
    const [items,known]=await Promise.all([get({keyword:keyword.value.trim()}),missing.length?get({selected:missing.join(',')}):[]])
    if(current!==seq)return
    options.value=items
    for(const row of [...items,...known])labels.value[row.value]=row.label
  }catch{if(current===seq)error.value=true}
  finally{if(current===seq)loading.value=false}
}
async function apply(){
  const value=draft.value.join(',')
  if(value===(props.modelValue||'')){visible.value=false;return}
  applying.value=true
  try{
    if(props.beforeChange&&await props.beforeChange()===false)return
    emit('update:modelValue',value)
    emit('change',value)
    visible.value=false
  }finally{applying.value=false}
}
watch(visible,open=>{if(!open)cancel()})
onBeforeUnmount(cancel)
</script>
<style scoped>
.exclude-customers{display:inline-flex;margin-left:8px;vertical-align:top}
.exclude-content{display:grid;gap:10px;max-height:65vh;overflow:auto;grid-template-columns:minmax(0,1fr)}
.exclude-content small{display:block;color:var(--el-text-color-secondary);line-height:1.5}
.exclude-options{max-height:32vh;overflow:auto;min-height:54px}
.exclude-options .el-checkbox{display:flex;align-items:flex-start;height:auto;white-space:normal;line-height:1.5;margin:8px 0}
.exclude-options :deep(.el-checkbox__input){margin-top:3px}
.exclude-tags,.exclude-actions{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
.exclude-tags{max-height:90px;overflow:auto;overflow-wrap:anywhere}
.exclude-tags .el-tag{max-width:100%;height:auto;white-space:normal;line-height:1.6}
.exclude-actions span{margin-right:auto}
</style>
