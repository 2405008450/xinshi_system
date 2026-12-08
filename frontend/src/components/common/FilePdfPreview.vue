<template><div class="pdf-preview"><div class="pdf-preview-tools"><el-button :disabled="page<=1||loading" @click="page--">上一页</el-button><el-input-number v-model="page" :min="1" :max="Math.max(1,total)" :precision="0" aria-label="PDF页码"/><span>共 {{total}} 页</span><el-button :disabled="page>=total||loading" @click="page++">下一页</el-button><el-select v-model="zoom" aria-label="PDF缩放"><el-option v-for="value in [0.75,1,1.25,1.5,2]" :key="value" :value="value" :label="Math.round(value*100)+'%'"/></el-select></div><el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert><div ref="surface" v-loading="loading" class="pdf-preview-surface"><canvas ref="canvas" :aria-label="`PDF 第${page}页，共${total}页`"/></div></div></template>
<script setup>
import {nextTick,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {getDocument,GlobalWorkerOptions} from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
GlobalWorkerOptions.workerSrc=workerUrl
const props=defineProps({blob:{type:Blob,required:true}}),page=ref(1),total=ref(0),zoom=ref(1),loading=ref(false),error=ref(''),surface=ref(),canvas=ref()
let documentTask,document,renderTask,generation=0,renderVersion=0,observer,lastWidth=0
async function stopRender(){const task=renderTask;if(task){task.cancel();try{await task.promise}catch{}finally{if(renderTask===task)renderTask=null}}}
function failure(e){if(e?.name==='PasswordException')return '此 PDF 需要密码，请下载原文件后输入密码查看';if(e?.name==='InvalidPDFException')return 'PDF 内容读取失败，请下载原文件核对';return 'PDF 预览加载失败，请点击重新加载；也可下载原文件查看'}
async function draw(){
 if(!document||!canvas.value)return
 const version=++renderVersion,pdf=document,number=page.value
 loading.value=true
 try{
  await stopRender()
  if(version!==renderVersion||pdf!==document)return
  const sheet=await pdf.getPage(number)
  if(version!==renderVersion||pdf!==document)return
  const width=surface.value?.clientWidth||0
  if(width<=32)return
  const original=sheet.getViewport({scale:1}),scale=Math.min((width-32)/original.width,1.5)*zoom.value,viewport=sheet.getViewport({scale}),ratio=Math.min(window.devicePixelRatio||1,2)
  canvas.value.width=Math.ceil(viewport.width*ratio);canvas.value.height=Math.ceil(viewport.height*ratio)
  canvas.value.style.width=viewport.width+'px';canvas.value.style.height=viewport.height+'px'
  const task=sheet.render({canvasContext:canvas.value.getContext('2d'),viewport,transform:ratio===1?undefined:[ratio,0,0,ratio,0,0]});renderTask=task
  await task.promise
  if(version===renderVersion)error.value=''
 }catch(e){if(version===renderVersion&&e.name!=='RenderingCancelledException'){console.error('PDF preview render failed',e);error.value=failure(e)}}finally{if(version===renderVersion)loading.value=false}
}
async function load(){
 const version=++generation,oldTask=documentTask;documentTask=null;document=null;renderVersion++
 total.value=0;page.value=1;error.value='';loading.value=true
 try{
  await stopRender();if(oldTask)await oldTask.destroy()
  const data=new Uint8Array(await props.blob.arrayBuffer())
  if(version!==generation)return
  const task=getDocument({data,isEvalSupported:false,enableXfa:false,useSystemFonts:true});documentTask=task
  const pdf=await task.promise
  if(version!==generation){await pdf.destroy();return}
  document=pdf;total.value=pdf.numPages;await nextTick();await draw()
 }catch(e){if(version===generation){console.error('PDF preview load failed',e);error.value=failure(e);loading.value=false}}
}
watch([page,zoom],draw);watch(()=>props.blob,load)
onMounted(()=>{load();observer=new ResizeObserver(entries=>{const width=entries[0]?.contentRect.width;if(width&&Math.abs(width-lastWidth)>1){lastWidth=width;draw()}});observer.observe(surface.value)})
onBeforeUnmount(()=>{generation++;renderVersion++;observer?.disconnect();renderTask?.cancel();documentTask?.destroy().catch(()=>{})})
</script>
<style scoped>.pdf-preview{height:100%;display:flex;flex-direction:column;min-height:0}.pdf-preview-tools{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:8px;border-bottom:1px solid #cbd5e1;flex:none}.pdf-preview-tools .el-select{width:100px}.pdf-preview-surface{flex:1;min-height:200px;overflow:auto;padding:16px;background:#e2e8f0;text-align:center}.pdf-preview-surface canvas{display:block;margin:auto;background:white;box-shadow:0 2px 8px #64748b55}</style>
