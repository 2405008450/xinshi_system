<template>
  <div class="upload-summary" role="status">
    <strong>已处理 {{queue.done+queue.failed.length}} 张</strong>（成功 {{queue.done}} 张，失败 {{queue.failed.length}} 张）
    <div v-if="queue.running" class="controls">
      <el-button size="small" :disabled="queue.controlling||queue.stopped||queue.deleting" @click="$emit('control',queue.paused?'resume':'pause')">{{queue.paused?'继续':'暂停'}}</el-button>
      <el-button size="small" :disabled="queue.controlling||queue.stopped||queue.deleting" @click="$emit('control','stop')">停止</el-button>
      <el-button v-if="queue.current" size="small" type="danger" plain :disabled="queue.controlling||queue.deleting||queue.stopped" @click="$emit('control','delete')">删除截图</el-button>
    </div>
    <div v-if="queue.message">{{queue.message}}</div>
    <div v-if="queue.stopped">本批已停止。已保存的截图可重新读取，尚未上传的文件已移出队列。</div>
    <template v-else-if="queue.running">
      <div v-if="queue.paused">{{queue.waiting?'已暂停，继续后从当前截图重新识别':'正在暂停，等待当前操作返回'}} · {{queue.current}}</div>
      <div v-else-if="queue.current">
        正在处理第 {{queue.done+queue.failed.length+1}} 张 · {{queue.current}} · {{stage||'等待处理结果'}}
        · 已用 {{durationText(queue.elapsed)}} · {{eta.remaining?'预计还需 '+durationText(eta.remaining):'已超过预计时间，仍在处理'}}
      </div>
      <div v-else>正在核对文件名和历史耗时…</div>
      <div>排队 {{queue.pending.length}} 张<template v-if="eta.mean">
        <template v-if="queue.pending.length"> · 排队文件预计 {{durationText(eta.waiting)}}</template>
        <template v-if="queue.current&&!eta.remaining"> · 总剩余时间暂无法估算</template>
        <template v-else-if="eta.total"> · 含当前剩余共约 {{durationText(eta.total)}}</template>
        <small>（{{queue.samples.length?'最近 '+queue.samples.length+' 张平均':'暂无历史，暂估'}}每张 {{durationText(eta.mean)}}）</small>
      </template></div>
    </template>
    <details v-if="queue.running&&queue.pending.length">
      <summary>查看排队截图（{{queue.pending.length}}）</summary>
      <div v-for="item in queue.pending" :key="item.name">
        {{item.name}} <el-button link type="danger" @click="dropPending(queue,item.name)">删除截图</el-button>
      </div>
    </details>
    <div v-if="queue.removed.length">已删除 {{queue.removed.length}} 张 · {{queue.removed.join('、')}}</div>
    <p v-if="queue.skipped.length">未接收 {{queue.skipped.length}} 张 · {{queue.skipped.join('、')}}</p>
    <p v-for="(error,i) in queue.failed" :key="i">{{error}}</p>
  </div>
</template>
<script setup>
import {computed} from 'vue'
defineEmits(['control'])
import {dropPending,durationText,queueTiming} from '@/utils/receiptUploadQueue'
const props=defineProps({queue:{type:Object,required:true},stage:String})
const eta=computed(()=>queueTiming(props.queue))
</script>
<style scoped>
.controls{display:flex;flex-wrap:wrap;margin:6px 0}
.upload-summary{margin:8px 0;padding:10px 14px;background:var(--el-fill-color-light);border-radius:6px;line-height:1.8;overflow-wrap:anywhere;max-height:230px;overflow:auto}
.upload-summary p{color:var(--el-color-danger);margin:0}
</style>
