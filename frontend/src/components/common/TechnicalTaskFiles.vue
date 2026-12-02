<template><el-popover trigger="click" placement="left" :width="400" title="任务文件" @show="load"><template #reference><el-button link type="primary">上传文件 / 查看</el-button></template><input ref="input" type="file" multiple hidden @change="upload"><el-button :loading="busy" @click="input.click()">选择多个文件</el-button><p>每个文件不超过25MB，每项任务最多20个。</p><ScreenshotPasteArea :disabled="busy" :show-picker="false" label="任务文件截图粘贴框" @files="uploadFiles" /><p v-for="file in files" :key="file.id"><el-button link @click="download(file)">{{file.file_name}}</el-button></p></el-popover></template>
<script setup>
import {openFilePreview} from '@/utils/filePreview'
import {ref} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import ScreenshotPasteArea from './ScreenshotPasteArea.vue'
const props=defineProps({taskId:{type:String,required:true}}),files=ref([]),input=ref(),busy=ref(false)
const base=()=>`/technical-development/tasks/${props.taskId}/files`
async function load(){try{files.value=await api.get(base())}catch(e){ElMessage.error(e.detail||'文件列表读取失败')}}
async function upload(event){const incoming=Array.from(event.target.files||[]);event.target.value='';await uploadFiles(incoming)}
async function uploadFiles(incoming){if(busy.value)return;busy.value=true;let uploaded=0;try{for(const file of incoming){if(file.size>25*1024*1024){ElMessage.warning(file.name+' 超过25MB');continue}const data=new FormData();data.append('file',file);files.value=await api.post(base(),data,{headers:{'Content-Type':'multipart/form-data'},timeout:120000});uploaded++}if(uploaded)ElMessage.success(`${uploaded} 个文件上传完成`)}catch(e){ElMessage.error(e.detail||'上传失败，已成功的文件会保留')}finally{busy.value=false}}
async function download(file){try{const data=await api.get(`${base()}/${file.id}`,{responseType:'blob'});openFilePreview(data,file.file_name)}catch(e){ElMessage.error(e.detail||'下载失败')}}
</script>
