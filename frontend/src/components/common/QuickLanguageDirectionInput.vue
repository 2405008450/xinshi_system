<template>
  <el-popover v-model:visible="visible" title="多方向快捷输入" trigger="click" placement="bottom-end" :width="760" popper-style="max-width: calc(100vw - 32px)" popper-class="quick-language-directions-popper">
    <template #reference><el-button :disabled="disabled" @click.stop>多方向快捷输入</el-button></template>
    <section ref="panel" class="quick-language-directions" v-loading="busy">
      <CollapsibleHint title="使用说明">
        <ol class="quick-language-directions__help">
          <li>{{ fixedSource ? '原语言沿用当前行左侧已选语种；确认后直接填写右侧目标语种框。' : '先选择或输入一个或多个原语言，例如“中文（简体）”。' }}</li>
          <li>从文档复制目标语言，粘贴到下方输入框，一行一项。系统自动去除表格、字体、颜色等格式；也可点击“去除格式”整理已有内容。</li>
          <li>点击“解析并匹配”，重复目标语言会合并。连续相同文字达到双方长度的 2/3 时显示候选，名称、简称和别名均可匹配。</li>
          <li>{{ fixedSource ? '逐项确认目标语种：先填当前行空的目标框；继续确认其他目标时，在母订单新增相同原语种的标注方向行。子订单只替换当前目标框，不增加行。' : '逐个核对并点击“确认添加”。多个原语言分别确认，不会自动批量加入；已添加方向不会重复添加。' }}</li>
          <li>没有匹配项时，可核对原文后点击“直接添加”。新语种会立即存入笔译、口译、标注等项目共用目录；翻译方向需保存项目后才正式保存。取消项目不会删除已新增的语种。</li>
          <li>“删除添加”需再次确认：将该语种从笔译、口译、标注等项目共用的可选目录删除，同时移除当前表单中涉及它的所有方向。该操作立即生效，取消项目不会撤销删除；历史项目记录保留。</li>
        </ol>
      </CollapsibleHint>
      <AppForm label-position="top" @submit.prevent>
        <el-form-item :label="fixedSource ? '当前原语言（来自左侧语种框）' : '原语言（可多选）'">
          <ReadonlyField v-if="fixedSource" :model-value="fixedSource" source="auto" />
          <el-select v-else v-model="sources" multiple filterable allow-create default-first-option clearable :append-to="selectPopperTarget" placeholder="先选择或输入一个或多个原语言" style="width:100%" @visible-change="syncSelectPopperTarget">
            <el-option v-for="language in uniqueLanguages" :key="language.label" :label="language.label" :value="language.label" />
          </el-select>
        </el-form-item>
        <el-form-item label="从文档复制粘贴目标语言">
          <div class="quick-language-directions__input">
            <PlainTextInput v-model="text" type="textarea" :rows="4" maxlength="20000" placeholder="粘贴目标语言，一行一项（自动去除格式）" @paste="paste" />
            <el-button class="quick-language-directions__clean" size="small" @click="clean">去除格式</el-button>
          </div>
        </el-form-item>
      </AppForm>
      <p class="quick-language-directions__hint">共用项目语种目录。连续相同文字达到双方长度的 2/3 即显示候选（含名称、简称及别名），不会自动选中；请逐个确认方向。</p>
      <el-alert v-if="single" :title="fixedSource ? '子订单只保留一个标注方向；确认其他目标语种时替换当前右侧目标框。' : '此字段只保留一个翻译方向；再次确认其他方向时，会替换当前方向。'" type="info" :closable="false" />
      <div class="quick-language-directions__actions"><el-button type="primary" :disabled="!sources.length || !text.trim()" @click="analyze">解析并匹配</el-button><el-button @click="reset">清空输入</el-button></div>
      <p v-if="rows.length" role="status">已解析 {{ rows.length }} 个目标语言，请逐项确认：</p>
      <article v-for="row in rows" :key="row.input" class="quick-language-directions__result">
        <strong>粘贴内容：{{ row.input }}</strong>
        <template v-if="row.candidates.length">
          <div v-for="candidate in row.candidates" :key="candidate.label" class="quick-language-directions__candidate">
            <span>候选：{{ candidate.label }}</span>
            <el-button v-for="source in sources" :key="source" size="small" :disabled="busy || deleted(candidate.label) || same(source,candidate.label) || added(source,candidate.label)" @click="confirm(source,candidate.label)">
              {{ deleted(candidate.label) ? '已删除：' : added(source,candidate.label) ? '已添加：' : same(source,candidate.label) ? '同语种不可添加：' : '确认添加：' }}{{ source }}→{{ candidate.label }}
            </el-button>
            <el-button size="small" type="danger" :disabled="busy || deleted(candidate.label)" :aria-label="`删除添加：${candidate.label}`" @click="pendingDeletion={input:row.input,label:candidate.label}">{{ deleted(candidate.label) ? '已从目录删除' : '删除添加' }}</el-button>
          </div>
        </template>
        <template v-else>
          <p class="quick-language-directions__hint">没有匹配到目录语种。确认后将以复制的原文作为目标语种；新语种会加入共用目录。</p>
          <el-button v-for="source in sources" :key="source" size="small" type="warning" :disabled="busy || deleted(row.input) || same(source,row.input) || added(source,row.input)" @click="confirm(source,row.input)">{{ deleted(row.input) ? '已删除：' : added(source,row.input) ? '已添加：' : '直接添加：' }}{{ source }}→{{ row.input }}</el-button>
          <el-button v-if="known(row.input) || deleted(row.input)" size="small" type="danger" :disabled="busy || deleted(row.input)" :aria-label="`删除添加：${row.input}`" @click="pendingDeletion={input:row.input,label:row.input}">{{ deleted(row.input) ? '已从目录删除' : '删除添加' }}</el-button>
        </template>
        <div v-if="pendingDeletion?.input===row.input" class="quick-language-directions__delete-confirm" role="alert">
          <p>确认将“{{ pendingDeletion.label }}”从笔译、口译、标注等项目共用的可选语种目录删除？当前表单中涉及它的所有方向也会移除。删除立即生效，取消项目不会撤销；历史项目记录保留。</p>
          <el-button size="small" :disabled="busy" @click="pendingDeletion=null">取消删除</el-button><el-button size="small" type="danger" :loading="busy" @click="remove">确认删除</el-button>
        </div>
      </article>
      <el-alert v-if="failure" :title="failure" type="error" :closable="false" />
      <div class="quick-language-directions__actions"><el-button @click="visible=false">关闭</el-button></div>
    </section>
  </el-popover>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
// 本字段只录入语种文本，不接入全局 ElInput 的截图／附件增强。
import { ElInput as PlainTextInput } from 'element-plus'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
import { cleanExcelLanguageText, matchPastedLanguages, normalizeDirectionLanguage } from '@/utils/quickLanguageDirections'
import { splitLanguagePairs } from '@/utils/languagePair'
const props = defineProps({ languages:{type:Array,default:()=>[]}, modelValue:{type:String,default:''}, fixedSource:{type:String,default:''}, disabled:Boolean, single:Boolean, resetKey:[Boolean,String,Number], addDirection:{type:Function,required:true}, removeLanguage:{type:Function,required:true} })
const visible=ref(false), sources=ref([]), text=ref(''), rows=ref([]), busy=ref(false), failure=ref('')
const panel=ref(null), selectPopperTarget=ref()
const deletedLabels=ref(new Set()), pendingDeletion=ref(null)
const deleted=label=>deletedLabels.value.has(normalizeDirectionLanguage(label))
const known=label=>props.languages.some(item=>same(item.label,label))
function syncSelectPopperTarget(){selectPopperTarget.value=panel.value?.closest('.el-popover')||undefined}
const uniqueLanguages=computed(()=>[...new Map(props.languages.map(item=>[normalizeDirectionLanguage(item.label),item])).values()])
const same=(a,b)=>normalizeDirectionLanguage(a)===normalizeDirectionLanguage(b)
const added=(source,target)=>splitLanguagePairs(props.modelValue).some(pair=>{const [a,b]=pair.split('→');return same(a,source)&&same(b,target)})
function plainText(value) {
  // 仅解析文本，不将 Excel HTML 注入页面。
  const doc=new DOMParser().parseFromString(value,'text/html')
  doc.querySelectorAll('script,style').forEach(node=>node.remove())
  const cells=[...doc.querySelectorAll('td,th')]
  return cells.length?cells.map(cell=>cell.textContent).join('\n'):doc.body.textContent||''
}
function paste(event) {
  const clipboard=event.clipboardData
  if(!clipboard)return
  const value=clipboard.getData('text/plain')||plainText(clipboard.getData('text/html'))
  event.preventDefault()
  if(!value)return
  const input=event.target, start=input.selectionStart??text.value.length, end=input.selectionEnd??start
  text.value=(text.value.slice(0,start)+cleanExcelLanguageText(value)+text.value.slice(end)).slice(0,20000)
}
function clean(){text.value=cleanExcelLanguageText(/<(?:table|tr|td|th)\b/i.test(text.value)?plainText(text.value):text.value)}
function analyze(){failure.value='';pendingDeletion.value=null;rows.value=matchPastedLanguages(text.value,uniqueLanguages.value)}
function reset(){sources.value=props.fixedSource?[props.fixedSource]:[];text.value='';rows.value=[];failure.value='';pendingDeletion.value=null}
let generation=0
async function confirm(source,target){
  if(busy.value||deleted(target)||added(source,target)||same(source,target))return
  const current=generation
  busy.value=true;failure.value=''
  try{await props.addDirection(source,target)}
  catch(error){if(current===generation)failure.value=error?.detail||error?.message||'添加方向失败，请重试'}
  finally{if(current===generation)busy.value=false}
}
async function remove(){
  if(busy.value||!pendingDeletion.value)return
  const {label}=pendingDeletion.value, current=generation
  busy.value=true;failure.value=''
  try{
    await props.removeLanguage(label)
    if(current!==generation)return
    deletedLabels.value=new Set([...deletedLabels.value,normalizeDirectionLanguage(label)])
    sources.value=sources.value.filter(source=>!same(source,label))
    pendingDeletion.value=null
  }catch(error){if(current===generation)failure.value=error?.detail||error?.message||'删除失败，请重试'}
  finally{if(current===generation)busy.value=false}
}
watch(text,()=>{rows.value=[];failure.value='';pendingDeletion.value=null})
watch(()=>props.resetKey,()=>{generation++;visible.value=false;busy.value=false;deletedLabels.value=new Set();reset()})
watch(()=>props.fixedSource,()=>{generation++;visible.value=false;busy.value=false;reset()},{immediate:true})
</script>

<style scoped>
.quick-language-directions{max-height:min(560px,calc(100vh - 160px));overflow-y:auto;overflow-x:hidden;overflow-wrap:anywhere;padding:2px}
.quick-language-directions__input{position:relative;width:100%}.quick-language-directions__input :deep(textarea){padding-bottom:38px}.quick-language-directions__clean{position:absolute;bottom:5px;right:8px}
.quick-language-directions__hint{font-size:12px;color:var(--el-text-color-secondary);line-height:1.7}.quick-language-directions__actions{display:flex;justify-content:flex-end;gap:8px;margin:10px 0}
.quick-language-directions__help{margin:6px 0;padding-left:20px;font-size:12px;line-height:1.8}
.quick-language-directions__delete-confirm{margin-top:8px;padding:10px;border:1px solid var(--el-color-danger-light-5);border-radius:6px;background:var(--el-color-danger-light-9)}
.quick-language-directions__result{border-top:1px solid var(--el-border-color);padding:10px 0}.quick-language-directions__candidate{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:8px}.quick-language-directions__result .el-button{margin:4px 4px 0 0;max-width:100%;height:auto;min-height:28px;white-space:normal}.quick-language-directions__candidate>span{flex-basis:100%}
</style>
