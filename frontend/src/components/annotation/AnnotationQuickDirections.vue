<template>
  <QuickLanguageDirectionInput :languages="languages" :model-value="directions" :fixed-source="sourceLabel" :disabled="disabled||!sourceLabel" :single="single" :reset-key="resetKey" :add-direction="add" :remove-language="remove" />
</template>
<script setup>
import {computed,onBeforeUnmount,watch} from 'vue'
import QuickLanguageDirectionInput from '@/components/common/QuickLanguageDirectionInput.vue'
import {createProjectLanguage,deleteProjectLanguage} from '@/api/projectLanguages'
import {normalizeDirectionLanguage} from '@/utils/quickLanguageDirections'
import {applyAnnotationQuickDirection} from '@/utils/annotationQuickDirections'
import {TRANSLATION_SERVICE_TASKS} from '@/utils/translationServiceContent'
const props=defineProps({languages:{type:Array,required:true},items:{type:Array,required:true},item:{type:Object,required:true},single:Boolean,disabled:Boolean,resetKey:[String,Boolean,Number]})
const emit=defineEmits(['update:items','update:languages','language-removed'])
const label=id=>props.languages.find(value=>value.id===id)?.label||''
const sourceLabel=computed(()=>label(props.item.sourceLanguageId))
const directions=computed(()=>props.items.filter(item=>item.mode==='direction'&&item.targetLanguageId).map(item=>`${label(item.sourceLanguageId)}→${label(item.targetLanguageId)}`).join('；'))
const find=name=>props.languages.find(value=>normalizeDirectionLanguage(value.label)===normalizeDirectionLanguage(name))
let generation=0
watch(()=>[props.resetKey,props.item.sourceLanguageId],()=>{generation++})
onBeforeUnmount(()=>{generation++})
async function add(_source,targetLabel){
  const current=generation,owner=localStorage.getItem('user_id'),sourceId=props.item.sourceLanguageId
  const valid=()=>current===generation&&owner===localStorage.getItem('user_id')&&!props.disabled&&props.items.includes(props.item)
  if(!valid()||!sourceId)throw new Error('请先选择左侧原语种')
  if(!targetLabel.trim()||targetLabel.length>100||TRANSLATION_SERVICE_TASKS.includes(targetLabel)||/[→；;,，、\r\n]/.test(targetLabel))throw new Error('请输入单个有效的目标语种名称')
  let target=find(targetLabel)
  if(!target){
    target=await createProjectLanguage(targetLabel)
    if(!valid())return
    emit('update:languages',[...props.languages,target])
  }
  if(!valid())return
  emit('update:items',applyAnnotationQuickDirection(props.items,props.item,sourceId,target.id,props.single))
}
async function remove(name){
  const target=find(name)
  if(!target)throw new Error('该语种已不在当前目录中，请重新加载')
  const current=generation,owner=localStorage.getItem('user_id')
  await deleteProjectLanguage(target.id)
  if(current!==generation||owner!==localStorage.getItem('user_id'))return
  emit('update:languages',props.languages.filter(item=>item.id!==target.id))
  emit('language-removed',target.id)
}
</script>
