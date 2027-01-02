<template>
  <el-config-provider :z-index="100010">
  <DraggableFormDialog ref="dialog" :model-value="true" title="开发笔记" width="min(1440px, calc(100vw - 32px))" top="4vh" append-to-body :close-on-click-modal="false" :before-close="close" @update:model-value="value=>{if(!value)close()}">
    <CollapsibleHint><p class="development-notes-hint">仅赵震锋、黄运坚可查看。赵震锋可在两人的区域创建、编辑和删除笔记，黄运坚可编辑自己的区域。保存历史记录实际保存人、版本与时间。</p></CollapsibleHint>
    <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert>
    <nav v-if="owners.length===2" class="note-layout" aria-label="笔记区域显示">
      <el-radio-group v-model="solo" size="small">
        <el-radio-button value="">两人</el-radio-button>
        <el-radio-button v-for="owner in owners" :key="owner.id" :value="owner.id">{{owner.name}}</el-radio-button>
      </el-radio-group>
      <el-button link @click="resetLayout">默认宽</el-button>
    </nav>
    <div ref="columns" v-loading="loading" class="development-notes-columns" :class="{'single':solo || owners.length!==2}"
      :style="{'--left':width+'fr','--right':(100-width)+'fr'}">
      <template v-for="(owner,index) in owners" :key="owner.id">
      <div v-if="index===1&&!solo" role="separator" class="note-divider" tabindex="0" aria-orientation="vertical"
        aria-label="调整两侧笔记宽度" aria-valuemin="20" aria-valuemax="80" :aria-valuenow="width"
        title="拖动调整宽度，双击恢复默认宽度" @dblclick="resetLayout"
        @pointerdown.stop.prevent="startResize" @pointermove="resize"
        @keydown.left.prevent="setWidth(width-2)" @keydown.right.prevent="setWidth(width+2)" @keydown.home.prevent="resetLayout" />
      <section v-show="!solo || solo===owner.id" :aria-label="owner.name+'的开发笔记'">
        <header><strong>{{owner.name}}</strong><el-tag size="small" :type="owner.can_edit?'primary':'info'">{{owner.is_self?'我的区域':owner.can_edit?'可编辑':'只读区域'}}</el-tag>
          <el-button v-if="owners.length===2" link :aria-label="solo?'恢复双栏':'收起'+owner.name+'的区域'" @click="solo=solo?'':owners[1-index].id">{{solo?'恢复双栏':'收起'}}</el-button>
          <el-button v-if="owner.can_edit" type="primary" plain size="small" :disabled="busyIds.size>0||adding" @click="add(owner)">增加编辑框</el-button></header>
        <el-empty v-if="!owner.blocks.length" description="暂无笔记" :image-size="60" />
        <DevelopmentNoteEditor v-for="note in owner.blocks" :key="note.id" :note="note" :editable="owner.can_edit" @deleted="id=>owner.blocks=owner.blocks.filter(item=>item.id!==id)" @saved="value=>Object.assign(note,value)" @busy="value=>setBusy(note.id,value)" />
      </section>
      </template>
    </div>
    <template #footer><span class="development-notes-hint">保存时间统一为香港时间（UTC+8）；关闭后保留未保存草稿。</span><el-button :disabled="busyIds.size>0||adding" @click="close()">关闭</el-button></template>
  </DraggableFormDialog>
  </el-config-provider>
</template>
<script setup>
import { createUuid } from '@/utils/uuid'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '@/api'
import DevelopmentNoteEditor from './DevelopmentNoteEditor.vue'
const emit=defineEmits(['close'])
const dialog=ref()
defineExpose({restore:()=>dialog.value?.restore()})
const owners=ref([]),loading=ref(false),adding=ref(false),error=ref(''),busyIds=ref(new Set())
const columns=ref(),width=ref(50),solo=ref('')
function resetLayout(){solo.value='';width.value=50}
function setWidth(value){width.value=Math.max(20,Math.min(80,Math.round(value)))}
function startResize(event){
  if(event.button===0)event.currentTarget.setPointerCapture(event.pointerId)
}
function resize(event){
  if(!event.currentTarget.hasPointerCapture(event.pointerId))return
  const bounds=columns.value.getBoundingClientRect()
  const divider=event.currentTarget.offsetWidth
  if(bounds.width>divider)setWidth(100*(event.clientX-bounds.left-divider/2)/(bounds.width-divider))
}
const addRequests=new Map()
let controller
function setBusy(id,value){const set=new Set(busyIds.value);if(value)set.add(id);else set.delete(id);busyIds.value=set}
async function load(){controller?.abort();controller=new AbortController();loading.value=true;error.value='';try{owners.value=(await api.get('/development-notes',{signal:controller.signal})).owners}catch(e){if(e.code!=='ERR_CANCELED')error.value=e.detail||'开发笔记加载失败'}finally{loading.value=false}}
async function add(owner){
  if(adding.value || !owner.can_edit)return
  adding.value=true
  error.value=''
  try{
    if(!addRequests.has(owner.id))addRequests.set(owner.id,createUuid())
    const note=await api.post('/development-notes/blocks',{request_id:addRequests.get(owner.id),owner_id:owner.id})
    if(!owner.blocks.some(item=>item.id===note.id))owner.blocks.push(note)
    addRequests.delete(owner.id)
  }catch(e){error.value=e.detail||'增加编辑框失败'}
  finally{adding.value=false}
}
function close(done){if(busyIds.value.size||adding.value){ElMessage.warning('正在保存或上传，请稍候');return}if(typeof done==='function')done();emit('close')}
onMounted(load)
onBeforeUnmount(()=>controller?.abort())
</script>
<style scoped>
.development-notes-hint{font-size:12px;color:#64748b;line-height:1.8}.development-notes-columns{display:grid;grid-template-columns:minmax(0,var(--left)) 14px minmax(0,var(--right));row-gap:12px;align-items:start}.development-notes-columns>section{min-width:0;padding:12px;background:#f5f8fc;border-radius:10px}.development-notes-columns>section>header{display:flex;align-items:center;gap:8px;flex-wrap:wrap;position:sticky;top:0;background:#f5f8fc;z-index:1;padding:6px 0}.development-notes-columns>section>header>.el-button{margin-left:auto}
.note-layout{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin-bottom:10px}
.note-divider{align-self:stretch;position:relative;touch-action:none;cursor:col-resize;user-select:none;min-height:64px}
.note-divider:before{content:"";position:absolute;inset:0 5px;border-radius:3px;background:#dce4ed}
.note-divider:hover:before,.note-divider:focus-visible:before,.note-divider:active:before{background:#5385c0}
.development-notes-columns.single{grid-template-columns:minmax(0,1fr)}
@media(max-width:760px){.development-notes-columns{grid-template-columns:minmax(0,1fr)}.note-divider{display:none}}

</style>
