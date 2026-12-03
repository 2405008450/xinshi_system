<template>
 <DraggableFormDialog v-model="visible" title="口译设置" class="interpretation-settings-dialog" append-to-body width="min(1100px, calc(100vw - 32px))" top="8vh" :close-on-click-modal="false" :before-close="beforeClose">
  <CollapsibleHint><el-alert title="所有口译项目共用此设置。编辑窗口保存后自动发送会话；邮件由发送按钮单独触发。" type="info" :closable="false" /></CollapsibleHint>
  <el-tabs v-model="activeTab"><el-tab-pane label="会话提醒" name="mentions" /><el-tab-pane label="需求发布格式" name="release" /></el-tabs>
  <AppForm ref="formRef" v-loading="loading" :disabled="saving||!canWrite" label-position="top" :model="form" class="interpretation-settings-form">
   <div v-show="activeTab==='mentions'">
   <el-form-item label="默认 @人员"><el-select v-model="form.ids" multiple filterable clearable collapse-tags collapse-tags-tooltip :max-collapse-tags="3" style="width:100%" placeholder="选择需要默认提醒的人员"><el-option v-for="user in users" :key="user.id" :value="user.id" :label="user.name" /></el-select></el-form-item>
   <el-button :disabled="loading||saving||!canWrite" @click="form.ids=[...defaultIds]">恢复紫霞、旷娇</el-button>
   <p>当前选择会用于之后的口译项目会话；清空并保存表示不默认 @任何人。</p>
   </div>
   <section v-show="activeTab==='release'" class="release-format-section">
    <h3>需求发布内容</h3>
    <el-alert v-if="!releaseReady&&!loading" :title="releaseSupported?'需求发布设置暂不可保存，请检查后端设置表状态。':'当前后端尚未加载需求发布设置，请更新本机开发服务后重新打开。'" type="warning" :closable="false" />
    <p>已放入原有完整发布文案，包括投递说明、联系信息和公司介绍等固定文本。勾选“呈现此行”表示发布，取消勾选则不发布；内容和行后空行数均可直接修改。</p>
    <div class="release-format-selection"><strong>勾选需要呈现的内容</strong><div><el-checkbox v-for="line in form.lines" :key="line._key" v-model="line.enabled">{{ line.label }}</el-checkbox></div></div>
    <div class="release-format-toolbar"><el-button @click="addLine" :disabled="form.lines.length>=100">新增内容行</el-button><el-button @click="restoreLines">恢复默认格式</el-button></div>
    <div class="release-format-layout">
     <div class="release-format-lines">
      <div v-for="(line,index) in form.lines" :key="line._key" class="release-format-line">
       <div class="release-format-line-tools">
        <el-checkbox v-model="line.enabled" :aria-label="`发布第${index+1}行`">呈现此行</el-checkbox>
        <span>第 {{ index+1 }} 行</span>
        <el-button text :disabled="index===0" @click="moveLine(index,-1)" :aria-label="`上移第${index+1}行`">上移</el-button>
        <el-button text :disabled="index===form.lines.length-1" @click="moveLine(index,1)" :aria-label="`下移第${index+1}行`">下移</el-button>
        <el-button text type="danger" @click="form.lines.splice(index,1)">移除</el-button>
       </div>
       <el-form-item :label="`第${index+1}行名称`" :prop="`lines.${index}.label`" :rules="[{required:true,whitespace:true,message:'请填写行名称',trigger:'blur'}]"><el-input v-model="line.label" maxlength="100" /></el-form-item>
       <el-form-item :label="`${line.label||'自定义行'}内容`" :prop="`lines.${index}.content`" :rules="[{validator:validateTokens,trigger:'blur'}]"><el-input v-model="line.content" type="textarea" :autosize="{minRows:2,maxRows:6}" maxlength="10000" placeholder="填写固定文案，或插入下方占位符" /></el-form-item>
       <div class="release-format-spacing"><span>行后空行</span><el-input-number v-model="line.blank_after" :min="0" :max="5" :step="1" step-strictly :aria-label="`${line.label}行后空行数`" /><span>行</span></div>
       <details class="release-format-fields"><summary>插入项目字段</summary><div class="release-format-tokens"><el-button v-for="(_,key) in sampleValues" :key="key" size="small" @click="line.content+='{'+key+'}'">{{ key }}</el-button></div></details>
      </div>
      <el-empty v-if="!form.lines.length" description="当前没有发布内容，可新增内容行或恢复默认格式" />
     </div>
     <aside class="release-format-preview"><strong>实时预览（示例项目）</strong><p>多方向项目会自动使用“多方向语言与人数”行，单方向使用“需求人数”“项目语言”行。无内容的行自动省略。</p><pre>{{ preview||'（无发布内容）' }}</pre></aside>
    </div>
   </section>
   <section v-show="activeTab==='release'" class="release-generation-notice-settings" data-screenshot-editor="own">
    <el-divider /><h3>生成前提示</h3><p>生成需求发布前弹窗显示的提醒文字和参考截图，可在这里修改。</p>
    <el-form-item label="提示文字"><el-input v-model="form.notice.text" type="textarea" :rows="3" maxlength="10000" hide-screenshot-tools /></el-form-item>
    <el-form-item label="提示截图"><ScreenshotPasteArea :disabled="loading" :busy="noticeUploading" :multiple="false" label="生成前提示截图粘贴框" hint="可粘贴、拖入或选择截图，上传成功后点击保存设置生效" @files="uploadNoticeImage" /></el-form-item>
    <div class="release-format-toolbar"><el-button :disabled="noticeUploading||!form.notice.image" @click="form.notice.image=''">移除提示截图</el-button><el-button :disabled="noticeUploading" @click="form.notice={...defaultNotice}">恢复默认提示</el-button></div>
    <ReleaseNoticeContent :notice="form.notice" />

   </section>
  </AppForm>
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
  <template #footer><el-button :disabled="saving||noticeUploading" @click="visible=false">关闭</el-button><el-button type="primary" :loading="saving" :disabled="loading||noticeUploading||!ready||!releaseReady||!canWrite" @click="save">保存设置</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'

import ScreenshotPasteArea from '@/components/common/ScreenshotPasteArea.vue'
import ReleaseNoticeContent from './ReleaseNoticeContent.vue'
import {uploadEditorScreenshot} from '@/utils/uploadEditorScreenshot'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,reactive,ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import AppForm from '@/components/common/AppForm.vue'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({canWrite:Boolean})
const visible=defineModel({type:Boolean,default:false})
const noticeUploading=ref(false),defaultNotice=ref({text:'',image:''})
const formRef=ref(),activeTab=ref('release'),releaseSupported=ref(false),releaseReady=ref(false),defaultLines=ref([]),sampleValues=ref({})
useFilterSession("views/project/interpretation/InterpretationSettingsDialog.vue", { activeTab })

let lineKey=0
const withKeys=lines=>lines.map(line=>({...line,_key:++lineKey}))
const form=reactive({ids:[],lines:[],notice:{text:'',image:''}}),users=ref([]),defaultIds=ref([]),loading=ref(false),saving=ref(false),ready=ref(false),error=ref('')
let revision=0,sequence=0
watch(visible,async opened=>{
 const current=++sequence;if(!opened)return
 loading.value=true;error.value='';ready.value=false
 try{const result=await api.get('/projects/interpretation-settings');if(current!==sequence)return;form.ids=result.mention_user_ids;users.value=result.users;defaultIds.value=result.default_mention_user_ids;revision=result.revision;ready.value=result.ready;releaseSupported.value=Array.isArray(result.default_demand_release_lines);releaseReady.value=result.demand_release_ready===true;defaultLines.value=result.default_demand_release_lines||[];form.lines=withKeys(result.demand_release_lines||[]);sampleValues.value=result.demand_release_sample_values||{};defaultNotice.value=result.default_demand_release_notice||{text:'',image:''};form.notice={...(result.demand_release_notice||defaultNotice.value)}}
 catch(e){if(current===sequence)error.value=getLocalizedErrorMessage(e,'读取口译设置失败')}
 finally{if(current===sequence)loading.value=false}
})
const preview=computed(()=>form.lines.filter(line=>line.enabled).flatMap(line=>{
 const content=line.content.replace(/(?<!\{)\{([^{}]+)\}(?!\})/g,(_,key)=>sampleValues.value[key]??'{'+key+'}').replaceAll('{{','{').replaceAll('}}','}').trim()
 return content?[content,...Array(line.blank_after||0).fill('')]:[]
}).join('\n').trimEnd())
function addLine(){form.lines.push({label:'自定义内容',content:'',enabled:true,blank_after:0,_key:++lineKey})}
function restoreLines(){form.lines=withKeys(defaultLines.value)}
function moveLine(index,direction){const next=index+direction;[form.lines[index],form.lines[next]]=[form.lines[next],form.lines[index]]}
function validateTokens(_rule,value,callback){
 const unknown=[...value.matchAll(/(?<!\{)\{([^{}]+)\}(?!\})/g)].map(match=>match[1]).filter(key=>!(key in sampleValues.value))
 callback(unknown.length?new Error('不支持的占位符：'+unknown.join('、')):undefined)
}
async function uploadNoticeImage(files){
 if(!files.length||!props.canWrite||noticeUploading.value)return
 const current=sequence;noticeUploading.value=true;error.value=''
 try{const saved=await uploadEditorScreenshot(files[0],'business');if(current===sequence)form.notice.image=saved.reference}
 catch(e){if(current===sequence)error.value=getLocalizedErrorMessage(e,'上传提示截图失败')}
 finally{noticeUploading.value=false}
}
function beforeClose(done){if(!saving.value&&!noticeUploading.value)done()}
async function save(){
 if(saving.value||noticeUploading.value||!ready.value||!releaseReady.value||!props.canWrite)return
 if(releaseReady.value){
  activeTab.value='release'
  try{await formRef.value.validate()}catch{return}
 }
 saving.value=true;error.value=''
 try{await api.put('/projects/interpretation-settings',{mention_user_ids:form.ids,revision,...(releaseReady.value?{demand_release_notice:form.notice,demand_release_lines:form.lines.map(({_key,...line})=>line)}:{})});ElMessage.success('口译设置已保存');visible.value=false}
 catch(e){error.value=getLocalizedErrorMessage(e,'保存口译设置失败')}
 finally{saving.value=false}
}
</script>
<style scoped>.interpretation-settings-form{margin-top:18px}.interpretation-settings-form p{color:var(--el-text-color-secondary);font-size:13px}
.release-format-toolbar,.release-format-line-tools,.release-format-spacing{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.release-format-toolbar{margin-bottom:12px}
.release-format-selection{padding:12px;border:1px solid var(--el-border-color);border-radius:8px;margin-bottom:16px}.release-format-selection>div{display:flex;flex-wrap:wrap;gap:4px 20px;margin-top:8px}.release-format-selection .el-checkbox{margin-right:0}
.release-format-layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px;align-items:start}
.release-format-line{border:1px solid var(--el-border-color);border-radius:8px;padding:12px;margin-bottom:12px}
.release-format-line-tools{margin-bottom:8px}
.release-format-line :deep(.el-form-item){margin-bottom:14px}
.release-format-preview{position:sticky;top:0;min-width:0}
.release-format-preview pre{white-space:pre-wrap;overflow-wrap:anywhere;font-family:inherit;line-height:1.7;background:var(--el-fill-color-light);padding:16px;border-radius:8px;margin:8px 0}
.release-format-fields{margin-top:10px}.release-format-fields summary{cursor:pointer;color:var(--el-color-primary);font-size:13px;margin-bottom:8px}
.release-format-tokens{display:flex;flex-wrap:wrap;gap:6px}
.release-format-tokens .el-button{margin:0}
@media(max-width:760px){.release-format-layout{grid-template-columns:minmax(0,1fr)}.release-format-preview{position:static}}
</style>

<style>
.el-dialog.interpretation-settings-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
.interpretation-settings-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}
.interpretation-settings-dialog>.el-dialog__header,.interpretation-settings-dialog>.el-dialog__footer{flex-shrink:0}
.interpretation-settings-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color-lighter)}
</style>
