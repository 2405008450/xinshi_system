<template>
 <div class="chat-minimized-tasks">
  <div class="task-items" :class="{'task-items--partial':mode==='partial'}">
   <div v-for="group in groups" :key="group[0].id" class="task-stack" :class="{'task-stack--overlap':mode==='partial'&&group.length>1}" :style="{'--stack-count':group.length}">
    <div v-for="(task,position) in group" :key="task.id" class="task-slot" :style="{'--stack-index':position}">
     <div class="task-pill">
      <button class="task-restore" :title="`${task.title}：小窗 → 最大化 → 会话条`" :aria-label="`还原会话 ${task.title}`" @click="restore(task.id)"><el-icon><ChatDotRound/></el-icon><span>{{task.title}}</span><b v-if="task.mentionUnread" class="task-unread" title="定位未读提及" @click.stop="foldedVisible=false;emit('locate',task)">{{task.mentionUnread>99?'99+':task.mentionUnread}}</b></button>
      <button class="task-close" :aria-label="`关闭会话条 ${task.title}`" :title="`关闭 ${task.title}，保留聊天记录`" @click.stop="$emit('close',task.id)">×</button>
     </div>
    </div>
   </div>
  </div>
  <el-popover v-if="hidden.length" title="折叠会话" v-model:visible="foldedVisible" trigger="click" placement="top-end" :width="360" :z-index="zIndex+10" popper-class="chat-folded-tasks">
   <template #reference><button class="task-toggle">折叠会话（{{hidden.length}}）</button></template>
   <div class="folded-list"><div v-for="task in [...hidden].reverse()" :key="task.id"><button :title="task.title" @click="restore(task.id)">{{task.title}} <b v-if="task.mentionUnread" class="task-unread" title="定位未读提及" @click.stop="foldedVisible=false;emit('locate',task)">{{task.mentionUnread>99?'99+':task.mentionUnread}}</b></button><button :aria-label="`关闭会话条 ${task.title}`" @click.stop="$emit('close',task.id)">×</button></div></div>
  </el-popover>
  <el-popover title="显示方式" trigger="click" placement="top-end" :width="240" :z-index="zIndex+10">
   <template #reference><button class="task-toggle" aria-label="最小化会话显示方式">显示方式</button></template>
   <div class="task-display-options"><div class="task-appearance"><strong>会话条出现时机</strong><el-radio-group :model-value="appearance" aria-label="会话条出现时机" @change="value=>$emit('appearance',value)"><el-radio value="manual">点击最小化后出现（默认）</el-radio><el-radio value="open">打开聊天时出现</el-radio></el-radio-group></div><el-radio-group :model-value="mode" @change="value=>$emit('display',value,keepCount)"><el-radio value="expanded">全部铺开</el-radio><el-radio value="collapsed">完全折叠</el-radio><el-radio value="partial">部分折叠（三条重叠）</el-radio></el-radio-group><label>最多打开<el-select :popper-style="{zIndex:zIndex+20}" :model-value="keepCount" aria-label="最多打开会话条数" @change="value=>$emit('display',mode,value)"><el-option v-for="n in 10" :key="n" :value="n" :label="`${n} 条`"/></el-select></label><el-button type="danger" plain size="small" class="task-close-all" @click="$emit('close-all')">关闭全部</el-button></div>
  </el-popover>
 </div>
</template>
<script setup>
import {computed,ref} from 'vue'
import {ChatDotRound} from '@element-plus/icons-vue'
import {splitChatTasks} from '@/utils/chatMinimizedTasks'
const props=defineProps({tasks:{type:Array,default:()=>[]},mode:{type:String,default:'expanded'},keepCount:{type:Number,default:10},appearance:{type:String,default:'manual'},zIndex:{type:Number,default:2100}})
const emit=defineEmits(['restore','locate','close','close-all','display','appearance']),foldedVisible=ref(false)
function restore(id){foldedVisible.value=false;emit('restore',id)}
const partition=computed(()=>splitChatTasks(props.tasks,props.mode))
const shown=computed(()=>partition.value.shown)
const groups=computed(()=>{const rows=[...shown.value].reverse();if(props.mode!=='partial')return rows.map(task=>[task]);return Array.from({length:Math.ceil(rows.length/3)},(_,index)=>rows.slice(index*3,index*3+3))})
const hidden=computed(()=>partition.value.hidden)
</script>
<style scoped>
.chat-minimized-tasks{--task-width:168px;--task-height:28px;display:flex;align-items:center;gap:6px;max-width:calc(100vw - 32px);min-width:0;pointer-events:auto}
.task-items{display:flex;flex:1;justify-content:flex-end;flex-wrap:wrap;gap:6px;min-width:0;overflow:visible;padding:4px}
.task-stack{display:flex;flex:none;width:var(--task-width);height:var(--task-height);position:relative}
.task-slot{width:var(--task-width);height:var(--task-height);position:relative}
.task-pill{box-sizing:border-box;display:flex;align-items:center;width:var(--task-width);height:var(--task-height);background:#f0f7ff;border:1px solid #afd3f3;border-radius:18px;box-shadow:0 2px 4px #163c6610}
.task-restore{display:flex;align-items:center;gap:5px;min-width:0;flex:1;padding:4px 7px;border:0;background:none;color:#255b87;text-align:left;cursor:pointer;font-size:12px}
.task-restore .el-icon{flex:none;font-size:12px}.task-restore span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.task-close{flex:none;width:20px;height:20px;margin-right:3px;border:0;border-radius:50%;background:transparent;color:#526781;cursor:pointer;font-size:16px;padding:0}
.task-close:hover{background:#fee2e2;color:#b91c1c}
.task-toggle{flex:none;padding:6px 7px;border:1px solid #afd3f3;border-radius:14px;background:#f0f7ff;color:#255b87;cursor:pointer;font-size:12px;min-height:28px}
.task-stack--overlap{width:calc(var(--task-width) / 3 * var(--stack-count))}
.task-stack--overlap .task-slot{width:calc(var(--task-width) / 3);z-index:var(--stack-index)}
.task-stack--overlap .task-pill{position:absolute;inset:0 auto auto 0;clip-path:inset(0 calc(var(--task-width) * 2 / 3) 0 0)}
.task-stack--overlap .task-slot:hover,.task-stack--overlap .task-slot:has(:focus-visible){z-index:20}
.task-stack--overlap .task-slot:hover .task-pill,.task-stack--overlap .task-slot:has(:focus-visible) .task-pill{clip-path:none;box-shadow:0 2px 8px #163c6630}
.task-stack--overlap .task-slot:last-child:hover .task-pill,.task-stack--overlap .task-slot:last-child:has(:focus-visible) .task-pill{left:auto;right:0}
.task-unread{flex:none;display:inline-block;min-width:14px;padding:0 3px;border-radius:8px;background:#dc2626;color:white;font-size:10px;text-align:center}
.folded-list{max-height:min(360px,60vh);overflow:auto}.folded-list>div{display:flex;gap:6px;align-items:center;border-bottom:1px solid #e5edf5}.folded-list button{border:0;background:transparent;padding:10px 4px;cursor:pointer;color:#255b87;text-align:left}.folded-list button:first-child{flex:1;min-width:0;overflow-wrap:anywhere}.folded-list button:last-child{font-size:20px}.task-appearance{padding-bottom:10px;margin-bottom:8px;border-bottom:1px solid #dce6ef}.task-appearance strong{font-size:12px;font-weight:500;color:#526781}.task-display-options .el-radio-group{display:flex;flex-direction:column;align-items:start}.task-display-options label{display:flex;align-items:center;gap:8px;margin-top:10px}.task-display-options .el-select{width:100px}
</style>
<style>.chat-folded-tasks{max-width:calc(100vw - 32px)}.task-close-all{margin-top:14px}</style>
