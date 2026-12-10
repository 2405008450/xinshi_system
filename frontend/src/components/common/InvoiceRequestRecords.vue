<template>
  <WindowPopover trigger="click" placement="left" :width="420" :title="'发票需求记录（'+records.length+'）'" popper-class="invoice-request-records-popover">
    <template #reference><el-button link>发票需求记录（{{records.length}}）</el-button></template>
    <el-table :data="records" max-height="360" size="small" empty-text="暂无发送记录">
      <el-table-column type="index" label="序号" width="56"/>
      <el-table-column prop="sender" label="发送人" min-width="100"/>
      <el-table-column label="发送时间（北京时间）" min-width="190"><template #default="{row}">{{formatBusinessDateTime(row.created_at)}}</template></el-table-column>
    </el-table>
  </WindowPopover>
</template>
<script setup>
import WindowPopover from './WindowPopover.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
defineProps({records:{type:Array,default:()=>[]}})
</script>
<style>.invoice-request-records-popover{max-width:calc(100vw - 32px)}</style>
