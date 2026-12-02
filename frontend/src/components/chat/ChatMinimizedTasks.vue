<template>
 <div class="chat-minimized-tasks">
  <div class="task-items">
   <div v-for="task in shown" :key="task.id" class="task-pill">
    <button class="task-restore" :title="`${task.title}：小窗 → 最大化 → 会话条`" @click="restore(task.id)"><el-icon><ChatDotRound/></el-icon><span>{{task.title}}</span><b v-if="task.mentionUnread" class="task-unread">{{task.mentionUnread>99?'99+':task.mentionUnread}}</b></button>
    <button class="task-close" :aria-label="`关闭会话条 ${task.title}`" :title="`关闭 ${task.title}，保留聊天记录`" @click.stop="$emit('close',task.id)">×</button>
   </div>
  </div>
  <el-popover v-if="hidden.length" title="折叠会话" v-model:visible="foldedVisible" trigger="click" placement="top-end" :width="360" :z-index="zIndex+10" popper-class="chat-folded-tasks">
   <template #reference><button class="task-toggle">折叠会话（{{hidden.length}}）</button></template>
   <div class="folded-list"><div v-for="task in [...hidden].reverse()" :key="task.id"><button :title="task.title" @click="restore(task.id)">{{task.title}} <b v-if="task.mentionUnread" class="task-unread">{{task.mentionUnread>99?'99+':task.mentionUnread}}</b></button><button :aria-label="`关闭会话条 ${task.title}`" @click.stop="$emit('close',task.id)">×</button></div></div>
  </el-popover>
  <el-popover title="显示方式" trigger="click" placement="top-end" :width="240" :z-index="zIndex+10">
   <template #reference><button class="task-toggle" aria-label="最小化会话显示方式">显示方式</button></template>
   <div class="task-display-options"><el-radio-group :model-value="mode" @change="value=>$emit('display',value,keepCount)"><el-radio value="expanded">全部铺开</el-radio><el-radio value="collapsed">完全折叠</el-radio><el-radio value="partial">部分折叠（至少一半）</el-radio></el-radio-group><label>最多打开<el-select :model-value="keepCount" aria-label="最多打开会话条数" @change="value=>$emit('display',mode,value)"><el-option v-for="n in 10" :key="n" :value="n" :label="`${n} 条`"/></el-select></label><el-button type="danger" plain size="small" class="task-close-all" @click="$emit('close-all')">关闭全部</el-button></div>
  </el-popover>
 </div>
</template>
<script setup>
import {computed,ref} from 'vue'
import {ChatDotRound} from '@element-plus/icons-vue'
import {splitChatTasks} from '@/utils/chatMinimizedTasks'
const props=defineProps({tasks:{type:Array,default:()=>[]},mode:{type:String,default:'expanded'},keepCount:{type:Number,default:10},zIndex:{type:Number,default:2100}})
const emit=defineEmits(['restore','close','close-all','display']),foldedVisible=ref(false)
function restore(id){foldedVisible.value=false;emit('restore',id)}
const partition=computed(()=>splitChatTasks(props.tasks,props.mode))
const shown=computed(()=>partition.value.shown)
const hidden=computed(()=>partition.value.hidden)
</script>
<style scoped>
.task-unread{flex:none;display:inline-block;min-width:18px;padding:1px 5px;border-radius:10px;background:#dc2626;color:white;font-size:11px;text-align:center}
.chat-minimized-tasks{display:flex;align-items:center;gap:8px;max-width:calc(100vw - 32px);min-width:0;pointer-events:auto}.task-items{display:flex;flex:1;flex-direction:row-reverse;flex-wrap:wrap;gap:8px;min-width:0;max-height:35vh;overflow-y:auto;overflow-x:hidden}.task-pill{display:flex;flex:1 1 140px;align-items:center;max-width:300px;min-width:120px;background:#f0f7ff;border:1px solid #afd3f3;border-radius:24px;box-shadow:0 2px 6px #163c6610}.task-restore{display:flex;align-items:center;gap:8px;min-width:0;flex:1;padding:10px 12px;border:0;background:none;color:#255b87;text-align:left;cursor:pointer}.task-restore span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.task-close{flex:none;width:28px;height:28px;margin-right:4px;border:0;border-radius:50%;background:transparent;color:#526781;cursor:pointer;font-size:20px}.task-close:hover{background:#fee2e2;color:#b91c1c}.task-toggle{flex:none;padding:10px;border:1px solid #afd3f3;border-radius:18px;background:#f0f7ff;color:#255b87;cursor:pointer}.folded-list{max-height:min(360px,60vh);overflow:auto}.folded-list>div{display:flex;gap:6px;align-items:center;border-bottom:1px solid #e5edf5}.folded-list button{border:0;background:transparent;padding:10px 4px;cursor:pointer;color:#255b87;text-align:left}.folded-list button:first-child{flex:1;min-width:0;overflow-wrap:anywhere}.folded-list button:last-child{font-size:20px}.task-display-options .el-radio-group{display:flex;flex-direction:column;align-items:start}.task-display-options label{display:flex;align-items:center;gap:8px;margin-top:10px}.task-display-options .el-select{width:100px}
</style>
<style>.chat-folded-tasks{max-width:calc(100vw - 32px)}.task-close-all{margin-top:14px}</style>
