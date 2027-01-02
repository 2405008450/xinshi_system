<template>
  <span>
    <el-button v-if="!hideTrigger" :disabled="!targetId&&!deferSave" :link="scope==='project'&&!deferSave" type="primary"
      :loading="opening" @pointerenter="preload" @focus="preload" @click="open()">{{scope==='client'?'口译参考价及调整记录':'价格与付款'}}</el-button>
    <Editor ref="editor" v-bind="$attrs" :target-id="targetId" :scope="scope" :defer-save="deferSave" hide-trigger />
  </span>
</template>
<script setup>
import {ref} from 'vue'
import {deferredPublicComponent} from './deferredPublicComponent.js'
defineOptions({inheritAttrs:false})
defineProps({targetId:[String,Number],scope:{type:String,default:'project'},deferSave:Boolean,hideTrigger:Boolean})
const Editor=deferredPublicComponent(()=>import('./InterpretationFinanceEditor.vue'),['open'])
const editor=ref(),opening=ref(false)
function preload(){void editor.value?.preload().catch(()=>{})}
async function open(...args){
  if(opening.value)return
  opening.value=true
  try{return await editor.value?.open(...args)}finally{opening.value=false}
}
defineExpose({open})
</script>
