<template>
  <div class="screenshot-paste-area" :class="{'is-disabled':blocked}" :aria-busy="busy" @paste.stop="paste" @dragover.prevent @drop.prevent.stop="drop">
    <textarea class="screenshot-paste-area__box" :aria-label="label" :placeholder="placeholder" :disabled="blocked" rows="2" :value="''" @input="$event.target.value=''" @paste="paste" />
    <div v-if="showPicker || hint" class="screenshot-paste-area__tools">
      <label v-if="showPicker" class="screenshot-paste-area__pick"><span>{{ busy?'处理中…':buttonText }}</span><input type="file" :accept="accept" :multiple="multiple" :disabled="blocked" :aria-label="buttonText" @change="choose" /></label>
      <small v-if="hint">{{ hint }}</small>
    </div>
  </div>
</template>
<script setup>
import { computed,inject } from 'vue'
import { formContextKey } from 'element-plus'
import { clipboardScreenshotFiles } from '@/utils/screenshotFiles'
const props=defineProps({disabled:Boolean,busy:Boolean,multiple:{type:Boolean,default:true},showPicker:{type:Boolean,default:true},accept:{type:String,default:'image/png,image/jpeg,image/webp'},label:{type:String,default:'截图粘贴框'},placeholder:{type:String,default:'点击此框后按 Ctrl+V 粘贴截图，也可拖入图片'},buttonText:{type:String,default:'选择截图文件'},hint:{type:String,default:''}})
const emit=defineEmits(['files']),form=inject(formContextKey,undefined)
const blocked=computed(()=>props.disabled||props.busy||form?.disabled)
function receive(files){if(!blocked.value&&files.length)emit('files',props.multiple?files:files.slice(0,1))}
function paste(event){event.preventDefault();event.stopPropagation();const files=clipboardScreenshotFiles(event.clipboardData);files.push(...Array.from(event.clipboardData?.files||[]).filter(file=>props.accept.toLowerCase().split(',').includes('.'+(file.name||'').split('.').pop().toLowerCase())));receive([...new Set(files)])}
function choose(event){receive(Array.from(event.target.files||[]));event.target.value=''}
function drop(event){receive(Array.from(event.dataTransfer?.files||[]).filter(file=>file.type?.startsWith('image/')||props.accept.toLowerCase().split(',').includes('.'+(file.name||'').split('.').pop().toLowerCase())))}
</script>
<style scoped>
.screenshot-paste-area{width:100%;min-width:0}.screenshot-paste-area__box{display:block;box-sizing:border-box;width:100%;min-height:62px;padding:10px 12px;border:1px dashed var(--el-border-color,#cbd5e1);border-radius:6px;background:#fff;color:var(--el-text-color-primary);font:inherit;resize:vertical;outline:none}.screenshot-paste-area__box:focus{border-color:var(--el-color-primary);box-shadow:0 0 0 1px var(--el-color-primary)}.screenshot-paste-area__box::placeholder{color:var(--el-text-color-secondary)}.screenshot-paste-area__tools{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:6px}.screenshot-paste-area__pick{position:relative;display:inline-flex;padding:5px 10px;border:1px solid var(--el-border-color);border-radius:4px;color:var(--el-color-primary);cursor:pointer}.screenshot-paste-area__pick input{position:absolute;inset:0;opacity:0;width:100%;cursor:pointer}.screenshot-paste-area__tools small{font-size:12px;color:var(--el-text-color-secondary)}.is-disabled{opacity:.65}.is-disabled input,.is-disabled textarea{cursor:not-allowed}
</style>
