<template>
 <el-popover trigger="click" placement="left" :popper-options="{modifiers:[{name:'preventOverflow',options:{rootBoundary:'viewport',altAxis:true,tether:false,padding:16}}]}" :width="760" title="会议关联信息" popper-class="meeting-association-popover">
  <template #reference><el-button link type="primary" class="meeting-association-entry" aria-label="查看会议关联信息">{{summary}}</el-button></template>
  <p>以下内容来自登记会议时选择的关联对象或填写的开发任务名称。</p>
  <el-descriptions v-if="items.length" :column="2" border size="small"><el-descriptions-item v-for="item in items" :key="item.label" :label="item.label" :span="2">{{item.value}}</el-descriptions-item></el-descriptions>
  <el-empty v-else description="此会议未登记关联信息" :image-size="48"/>
 </el-popover>
</template>
<script setup>
import {computed} from 'vue'
import {meetingAssociationItems,meetingAssociationSummary} from '@/utils/meetingAssociation'
const props=defineProps({meeting:{type:Object,required:true}})
const items=computed(()=>meetingAssociationItems(props.meeting)),summary=computed(()=>meetingAssociationSummary(props.meeting))
</script>
<style scoped>.meeting-association-entry{height:auto;white-space:normal;text-align:left;line-height:1.6;justify-content:flex-start}.meeting-association-entry :deep(span){overflow-wrap:anywhere;white-space:normal}</style>
<style>.meeting-association-popover{max-width:calc(100vw - 32px);max-height:min(560px,calc(100vh - 120px));overflow-y:auto;overflow-wrap:anywhere;box-sizing:border-box}.meeting-association-popover .el-descriptions__content{white-space:pre-wrap;overflow-wrap:anywhere}</style>
